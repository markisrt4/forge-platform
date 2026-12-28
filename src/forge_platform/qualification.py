"""! @brief Isolated native EGL rendering qualification outside capability snapshots."""

import json
import math
import time
from pathlib import Path
from typing import Literal, TypedDict

from .contracts import RendererClass
from .graphics import detect_graphics
from .probes import classify, run_probe
from .snapshot import DEFAULT_MAX_AGE, MAX_BYTES, fingerprint
from .validation import checked

Client = Literal["opengl", "gles"]
Platform = Literal["surfaceless", "device"]
Outcome = Literal["qualified", "unavailable", "unsupported", "failed", "invalid"]
STAGES = (
    "library",
    "extensions",
    "selection",
    "initialize",
    "context",
    "identity",
    "vertex_shader",
    "fragment_shader",
    "link",
    "texture",
    "framebuffer",
    "draw",
    "readback",
    "pixel",
    "cleanup",
)


class NativeEvidence(TypedDict):
    """! @brief Native protocol with ordered successes and the first failure."""

    schema_version: Literal[1]
    api: Client
    platform: Platform
    device: int
    observed_device: int
    devices: list[str]
    device_identity: str
    client_extensions: str
    requested_version: str
    major: int
    minor: int
    version: str
    vendor: str
    renderer: str
    glsl: str
    passed: list[str]
    framebuffer: str
    pixel: list[int]
    initialization_ms: float
    rendering_ms: float
    status: Outcome
    failure_stage: str
    reason: str


class Measurement(TypedDict):
    """! @brief Child counters before exit and host thermal readings after execution."""

    cpu_seconds: float | None
    peak_rss_bytes: int | None
    thermal_celsius: dict[str, float]


class _Binding(TypedDict, total=False):
    """! @brief Freshness and environment binding absent from legacy results."""

    captured_at: float
    fingerprint: str


class Qualification(_Binding):
    """! @brief Versioned result including transport failures without native evidence."""

    schema_version: Literal[1]
    api: Client
    platform: Platform
    device: int | None
    status: Outcome
    failure_stage: str
    reason: str
    renderer_class: RendererClass
    evidence: NativeEvidence | None
    measurement: Measurement | None


def _validate_native(
    result: NativeEvidence, api: Client, platform: Platform, index: int
) -> NativeEvidence:
    """! @brief Check the returned request, stage order and rendering evidence.
    @param result Structurally checked native observation.
    @param api Requested GL family.
    @param platform Requested display route.
    @param index Current enumeration index or minus one for surfaceless.
    @return Validated native report.
    @exception ValueError Malformed or inconsistent result.
    """
    minimum = "3.0" if api == "gles" else "3.3"
    if (result["api"], result["platform"], result["device"], result["requested_version"]) != (
        api,
        platform,
        index,
        minimum,
    ):
        raise ValueError("native request mismatch")
    for duration in (result["initialization_ms"], result["rendering_ms"]):
        if not 0 <= duration < math.inf:
            raise ValueError("invalid native duration")
    passed = result["passed"]
    if tuple(passed) != STAGES[: len(passed)]:
        raise ValueError("unexpected stage order")
    if result["status"] != "qualified":
        if (
            len(passed) == len(STAGES)
            or result["failure_stage"] != STAGES[len(passed)]
            or not result["reason"]
        ):
            raise ValueError("missing failure evidence")
        return result
    if len(passed) != len(STAGES) or result["failure_stage"] or result["reason"]:
        raise ValueError("incomplete qualification")
    if result["observed_device"] != index or (
        index >= 0
        and (
            index >= len(result["devices"]) or result["devices"][index] != result["device_identity"]
        )
    ):
        raise ValueError("observed device mismatch")
    if (
        not all((result["vendor"], result["renderer"], result["version"], result["glsl"]))
        or result["version"].startswith("OpenGL ES") != (api == "gles")
        or (result["major"], result["minor"]) < (3, 0 if api == "gles" else 3)
    ):
        raise ValueError("missing or incompatible GL identity")
    pixel = result["pixel"]
    if (
        result["framebuffer"] != "0x8cd5"
        or len(pixel) != 4
        or any(
            not 0 <= value <= 255 or abs(value - expected) > 2
            for value, expected in zip(pixel, (64, 128, 191, 255), strict=True)
        )
    ):
        raise ValueError("invalid framebuffer or pixel evidence")
    return result


def qualify(
    api: Client = "opengl",
    platform: Platform = "surfaceless",
    device: int | None = None,
    timeout: float = 20,
    measure: bool = False,
    executable: str = "forge-egl-probe",
) -> Qualification:
    """! @brief Qualify one EGL path in a bounded child without changing the environment.
    @param api OpenGL 3.3 core or OpenGL ES 3.0.
    @param platform Surfaceless or explicit device display.
    @param device Index for this invocation, required only for the device platform.
    @param timeout Positive execution deadline in seconds, at most 300.
    @param measure Observe child CPU and peak RSS plus available host temperatures.
    @param executable Optional provisioned binary path or name on PATH.
    @return Distinct rendering, capability or probe transport outcome.
    @exception ValueError Invalid arguments or environment changed during qualification.
    @exception OSError Child process cleanup failed.
    """
    if api not in ("opengl", "gles") or platform not in ("device", "surfaceless"):
        raise ValueError("expected opengl or gles and device or surfaceless")
    if (platform == "device") != (device is not None) or (
        device is not None and (type(device) is not int or not 0 <= device < 256)
    ):
        raise ValueError("use --device 0..255 only and always with --platform device")
    if type(timeout) not in (float, int) or not 0 < timeout <= 300:
        raise ValueError("timeout must be in (0, 300] seconds")
    index = device if device is not None else -1
    args = [api, platform, str(index)]
    metrics: Measurement = {"cpu_seconds": None, "peak_rss_bytes": None, "thermal_celsius": {}}
    if measure:
        from .performance import LinuxPerformanceBackend

        backend = LinuxPerformanceBackend()
        args.append("--measure")

    def observe(pid: int) -> None:
        """! @brief Read the child's counters before releasing its exit handshake.
        @param pid Native probe process identifier.
        """
        process = backend.process(pid)
        metrics["cpu_seconds"] = process.cpu_seconds
        metrics["peak_rss_bytes"] = process.peak_rss_bytes

    before = fingerprint(detect_graphics())
    outcome, output = run_probe(
        executable, args, timeout, json_output=True, observe=observe if measure else None
    )
    captured_at = time.time()
    if before != fingerprint(detect_graphics()):
        raise ValueError("graphics environment changed during qualification")
    if measure:
        metrics["thermal_celsius"] = {
            sensor.zone: sensor.temperature_celsius for sensor in backend.thermal().sensors
        }
    report: Qualification = {
        "schema_version": 1,
        "captured_at": captured_at,
        "fingerprint": before,
        "api": api,
        "platform": platform,
        "device": device,
        "status": "unavailable" if outcome["status"] == "unavailable" else "failed",
        "failure_stage": "execution",
        "reason": outcome.get("reason", f"native exit code {outcome.get('exit_code')}"),
        "renderer_class": "unknown",
        "evidence": None,
        "measurement": metrics if measure else None,
    }
    if outcome["status"] == "available":
        try:
            native = checked(json.loads(output), NativeEvidence, "native")
            evidence = _validate_native(native, api, platform, index)
        except (ValueError, RecursionError) as error:
            report["failure_stage"] = "protocol"
            report["reason"] = f"malformed native output: {error}"
        else:
            report["evidence"] = evidence
            report["status"] = evidence["status"]
            report["failure_stage"] = evidence["failure_stage"]
            report["reason"] = evidence["reason"]
            report["renderer_class"] = classify(evidence["renderer"])
    return report


def load_qualification(path: Path) -> Qualification:
    """! @brief Decode a bounded qualification file for validation during selection.
    @param path Trusted local JSON from graphics qualify.
    @return Structurally checked record, with currency checked at use time.
    @exception ValueError Oversized or malformed record.
    @exception OSError File cannot be read.
    """
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("qualification exceeds size limit")
    try:
        return checked(json.loads(data), Qualification, "qualification")
    except RecursionError as error:
        raise ValueError("excessive qualification nesting") from error


def validated_evidence(record: Qualification, current: str, now: float) -> NativeEvidence:
    """! @brief Validate a reusable native result against the current host.
    @param record Previously captured qualification.
    @param current Current graphics fingerprint.
    @param now Current Unix timestamp.
    @return Native evidence for one identified rendering path.
    @exception ValueError Stale, unbound, inconsistent or unusable result.
    """
    checked(record, Qualification, "qualification")
    stamp = record.get("captured_at")
    if stamp is None or not now - DEFAULT_MAX_AGE <= stamp <= now:
        raise ValueError("qualification expired or invalid timestamp")
    if record.get("fingerprint") != current:
        raise ValueError("qualification environment mismatch")
    device = record["device"]
    index = -1 if device is None else device
    if (record["platform"] == "device") != (device is not None) or (
        device is not None and not 0 <= device < 256
    ):
        raise ValueError("invalid qualification device")
    native = record["evidence"]
    if not native or record["status"] not in ("qualified", "failed"):
        raise ValueError("qualification has no reusable rendering outcome")
    _validate_native(native, record["api"], record["platform"], index)
    if (
        native["status"] != record["status"]
        or native["failure_stage"] != record["failure_stage"]
        or native["reason"] != record["reason"]
        or native["observed_device"] != index
        or record["renderer_class"] != classify(native["renderer"])
        or "identity" not in native["passed"]
        or not native["renderer"]
        or (
            index >= 0
            and (
                index >= len(native["devices"])
                or native["devices"][index] != native["device_identity"]
            )
        )
    ):
        raise ValueError("inconsistent qualification or missing renderer identity")
    return native
