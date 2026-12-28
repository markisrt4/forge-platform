"""! @brief Select measured candidates without changing the process environment."""

import re
import time
from collections.abc import Sequence

from .contracts import Candidate, ProfileSelection, RenderingStatus, VerificationReport
from .graphics import detect_graphics
from .qualification import Qualification, validated_evidence
from .snapshot import fingerprint

PROFILES = ("auto", "hardware", "headless", "software", "virtual", "diagnostic")
APIS = ("opengl", "gles", "vulkan")


def version_tuple(value: str) -> tuple[int, ...]:
    """! @brief Find the first dotted numeric version.
    @param value Driver or requirement string.
    @return Numeric components or an empty tuple for absent versions.
    """
    match = re.search(r"\d+(?:\.\d+)+", value)
    return tuple(map(int, match.group().split("."))) if match else ()


def candidates(report: VerificationReport) -> list[Candidate]:
    """! @brief Extract versioned contexts and enumerated devices.
    @param report Verification evidence to reuse.
    @return Candidates with explicit evidence kinds, without qualification.
    """
    records: list[Candidate] = []
    for platform in report["egl"]["platforms"] if "egl" in report else []:
        if platform["status"] != "available":
            continue
        for profile, context in platform["contexts"].items():
            if not context.get("renderer") or not version_tuple(context.get("version", "")):
                continue
            records.append(
                {
                    "api": "gles" if profile == "ES" else "opengl",
                    "version": context["version"],
                    "renderer": context["renderer"],
                    "renderer_class": context.get("renderer_class", "unknown"),
                    "backend": "egl",
                    "platform": platform["platform"],
                    "device": platform.get("device"),
                    "context_profile": profile,
                    "headless": platform["platform"]
                    in ("Surfaceless platform", "Platform Device platform"),
                    "evidence": "context_observed",
                }
            )
    if "glx" in report and report["glx"]["status"] == "available":
        glx = report["glx"]
        for glx_profile, version in (
            ("core", glx.get("OpenGL core profile version string", "")),
            ("compatibility", glx.get("OpenGL version string", "")),
            ("ES", glx.get("OpenGL ES profile version string", "")),
        ):
            if version_tuple(version) and glx.get("OpenGL renderer string"):
                records.append(
                    {
                        "api": "gles" if glx_profile == "ES" else "opengl",
                        "version": version,
                        "renderer": glx["OpenGL renderer string"],
                        "renderer_class": glx.get("renderer_class", "unknown"),
                        "backend": "glx",
                        "platform": "X11",
                        "device": None,
                        "context_profile": glx_profile,
                        "headless": False,
                        "evidence": "context_observed",
                    }
                )
    if "vulkan" in report and report["vulkan"]["status"] == "available":
        for device in report["vulkan"].get("devices", []):
            if not version_tuple(device.get("apiVersion", "")):
                continue
            records.append(
                {
                    "api": "vulkan",
                    "version": device["apiVersion"],
                    "renderer": device.get("deviceName", "unknown"),
                    "renderer_class": device.get("renderer_class", "unknown"),
                    "backend": "vulkan",
                    "platform": None,
                    "device": device["index"],
                    "context_profile": None,
                    "headless": None,
                    "evidence": "device_enumerated",
                }
            )
    return records


def _associate(records: list[Candidate], qualifications: Sequence[Qualification]) -> None:
    """! @brief Attach the newest unambiguous outcome to each matching EGL path.
    @param records Newly extracted candidates, modified only within this selection.
    @param qualifications Explicit native results to check without running probes.
    @exception ValueError Invalid, expired, incompatible or ambiguous evidence.
    """
    current = fingerprint(detect_graphics())
    now = time.time()
    for record in records:
        record["qualification"] = "not_tested"
    newest: dict[tuple[str, str, int | None], float] = {}
    for result in qualifications:
        native = validated_evidence(result, current, now)
        device = result["device"]
        platform = "Surfaceless platform" if device is None else "Platform Device platform"
        profile = "ES" if native["api"] == "gles" else "core"
        paths = [
            c
            for c in records
            if c["backend"] == "egl"
            and c["api"] == native["api"]
            and c["context_profile"] == profile
            and c["platform"] == platform
            and c["renderer"] == native["renderer"]
            and c["renderer_class"] == result["renderer_class"]
            and version_tuple(c["version"])[:2] == (native["major"], native["minor"])
        ]
        # Indices alone cannot disambiguate two identical renderers across processes.
        label = None if device is None else f"Device #{device}"
        if len(paths) != 1 or paths[0]["device"] != label:
            raise ValueError("qualification does not identify a unique matching EGL path")
        candidate = paths[0]
        stamp = result["captured_at"]
        key = (native["api"], platform, device)
        previous = newest.get(key)
        failed = native["status"] == "failed"
        if previous is None or stamp > previous or (stamp == previous and failed):
            newest[key] = stamp
            candidate["qualification"] = "failed" if failed else "qualified"


def select_profile(
    report: VerificationReport,
    profile: str = "auto",
    api: str = "opengl",
    minimum: str = "0.0",
    allow_software: bool = False,
    *,
    qualifications: Sequence[Qualification] = (),
) -> ProfileSelection:
    """! @brief Rank observations without running verification or qualification probes.
    @param report Previously collected verification evidence.
    @param profile Policy name, with diagnostic listing only.
    @param api Requested client API.
    @param minimum Lowest acceptable dotted version.
    @param allow_software Permit software fallback where policy allows.
    @param qualifications Explicit, current EGL rendering records, never probed implicitly.
    @return Matching candidates and optional selection.
    @exception ValueError Invalid selection arguments or incompatible rendering evidence.
    """
    if profile not in PROFILES or api not in APIS or not re.fullmatch(r"\d+(?:\.\d+)+", minimum):
        raise ValueError("invalid profile, API or minimum version")
    required = version_tuple(minimum)
    matches = []
    records = candidates(report)
    if qualifications:
        _associate(records, qualifications)
    failed = False
    for candidate in records:
        kind = candidate["renderer_class"]
        version = version_tuple(candidate["version"])
        width = max(len(required), len(version))
        if candidate["api"] != api or version + (0,) * (width - len(version)) < required + (0,) * (
            width - len(required)
        ):
            continue
        if profile in ("hardware", "software", "virtual") and kind != profile:
            continue
        if profile == "headless" and candidate["headless"] is not True:
            continue
        if profile not in ("software", "diagnostic") and kind == "software" and not allow_software:
            continue
        if profile != "diagnostic" and kind == "unknown":
            continue
        if candidate.get("qualification") == "failed" and profile != "diagnostic":
            failed = True
            continue
        matches.append(candidate)
    rank = {"hardware": 3, "virtual": 2, "software": 1, "unknown": 0}
    matches.sort(
        key=lambda c: (
            rank[c["renderer_class"]],
            c.get("qualification") == "qualified",
            version_tuple(c["version"]),
            c["context_profile"] == "core",
        ),
        reverse=True,
    )
    selected = matches[0] if matches and profile != "diagnostic" else None
    outcome: RenderingStatus = "not_tested"
    if selected:
        outcome = selected.get("qualification", "not_tested")
    elif failed:
        outcome = "failed"
    return {
        "schema_version": 1,
        "profile": profile,
        "api": api,
        "minimum": minimum,
        "status": "available" if matches else "unavailable",
        "selected": selected,
        "candidates": matches,
        "environment": {},
        "qualification": outcome,
        "reason": "candidate_only_no_environment_applied" if matches else "no_matching_evidence",
    }
