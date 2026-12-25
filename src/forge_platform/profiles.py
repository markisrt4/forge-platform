"""Select measured candidates without changing the process environment."""

import re
from typing import Any

from .contracts import Candidate, ProfileSelection

PROFILES = ("auto", "hardware", "headless", "software", "virtual", "diagnostic")
APIS = ("opengl", "gles", "vulkan")


def version_tuple(value: str) -> tuple[int, ...]:
    match = re.search(r"\d+(?:\.\d+)+", value)
    return tuple(map(int, match.group().split("."))) if match else ()


def candidates(report: dict[str, Any]) -> list[Candidate]:
    records: list[Candidate] = []
    for platform in report.get("egl", {}).get("platforms", []):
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
    glx = report.get("glx", {})
    if glx.get("status") == "available":
        for profile, key in (
            ("core", "OpenGL core profile version string"),
            ("compatibility", "OpenGL version string"),
            ("ES", "OpenGL ES profile version string"),
        ):
            if version_tuple(glx.get(key, "")) and glx.get("OpenGL renderer string"):
                records.append(
                    {
                        "api": "gles" if profile == "ES" else "opengl",
                        "version": glx[key],
                        "renderer": glx["OpenGL renderer string"],
                        "renderer_class": glx.get("renderer_class", "unknown"),
                        "backend": "glx",
                        "platform": "X11",
                        "device": None,
                        "context_profile": profile,
                        "headless": False,
                        "evidence": "context_observed",
                    }
                )
    if report.get("vulkan", {}).get("status") == "available":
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


def select_profile(
    report: dict[str, Any],
    profile: str = "auto",
    api: str = "opengl",
    minimum: str = "0.0",
    allow_software: bool = False,
) -> ProfileSelection:
    if profile not in PROFILES or api not in APIS or not re.fullmatch(r"\d+(?:\.\d+)+", minimum):
        raise ValueError("invalid profile, API or minimum version")
    required = version_tuple(minimum)
    matches = []
    for candidate in candidates(report):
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
        matches.append(candidate)
    rank = {"hardware": 3, "virtual": 2, "software": 1, "unknown": 0}
    matches.sort(
        key=lambda c: (
            rank[c["renderer_class"]],
            version_tuple(c["version"]),
            c["context_profile"] == "core",
        ),
        reverse=True,
    )
    return {
        "schema_version": 1,
        "profile": profile,
        "api": api,
        "minimum": minimum,
        "status": "available" if matches else "unavailable",
        "selected": matches[0] if matches and profile != "diagnostic" else None,
        "candidates": matches,
        "environment": {},
        "qualification": "not_tested",
        "reason": "candidate_only_no_environment_applied" if matches else "no_matching_evidence",
    }
