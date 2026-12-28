"""! @brief Bounded, read-only graphics utility probes."""

import os
import re
import selectors
import shutil
import signal
import subprocess
import time
from collections.abc import Callable

from .contracts import (
    EglRecord,
    EglResult,
    GlxFields,
    GlxResult,
    ProbeResult,
    RendererClass,
    VerificationReport,
    VulkanDevice,
    VulkanResult,
    VulkanSummary,
)
from .validation import checked


def classify(renderer: str) -> RendererClass:
    """! @brief Classify a renderer string heuristically.
    @param renderer Driver-reported name.
    @return Recognized renderer category or unknown.
    """
    value = renderer.lower()
    if any(x in value for x in ("llvmpipe", "softpipe", "swrast", "swiftshader")):
        return "software"
    if any(x in value for x in ("virgl", "svga", "vmware")):
        return "virtual"
    if any(x in value for x in ("adreno", "radeon", "intel", "nvidia", "mali", "v3d", "panfrost")):
        return "hardware"
    return "unknown"


def parse_egl(output: str) -> list[EglRecord]:
    """! @brief Group eglinfo observations by platform and profile.
    @param output Utility text including any partial output.
    @return Platform records including failed initialization attempts.
    """
    records: list[EglRecord] = []
    current: EglRecord | None = None
    device = None
    for line in output.splitlines():
        line = line.strip()
        if re.fullmatch(r"Device #\d+:", line):
            device = line[:-1]
        elif line.endswith(" platform:"):
            current = {
                "platform": line[:-1],
                "device": device if line.startswith("Platform Device") else None,
                "status": "unverified",
                "contexts": {},
            }
            records.append(current)
        elif current is not None:
            if "eglInitialize failed" in line:
                current["status"] = "failed"
            elif line.startswith("EGL API version:"):
                current["egl_version"] = line.split(":", 1)[1].strip()
                current["status"] = "available"
            else:
                match = re.match(
                    r"OpenGL (core|compatibility|ES) profile (vendor|renderer|version|shading language version):\s*(.*)",
                    line,
                )
                if match:
                    profile, field, value = match.groups()
                    contexts = current["contexts"]
                    if profile == "core":
                        context = contexts.setdefault("core", {})
                    elif profile == "ES":
                        context = contexts.setdefault("ES", {})
                    else:
                        context = contexts.setdefault("compatibility", {})
                    if field == "vendor":
                        context["vendor"] = value
                    elif field == "version":
                        context["version"] = value
                    elif field == "shading language version":
                        context["shading_language_version"] = value
                    elif field == "renderer":
                        context["renderer"] = value
                        context["renderer_class"] = classify(value)
    return records


def parse_vulkan(output: str) -> VulkanSummary:
    """! @brief Extract enumerated physical devices from vulkaninfo.
    @param output Summary text, possibly incomplete.
    @return Instance version and device records without rendering evidence.
    """
    devices: list[VulkanDevice] = []
    instance_version = None
    current: dict[str, object] | None = None
    records: list[dict[str, object]] = []
    allowed = VulkanDevice.__annotations__.keys() - {"index", "renderer_class"}
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("Vulkan Instance Version:"):
            instance_version = line.split(":", 1)[1].strip()
        elif re.fullmatch(r"GPU\d+:", line):
            current = {"index": int(line[3:-1])}
            records.append(current)
        elif current is not None and "=" in line:
            key, value = (x.strip() for x in line.split("=", 1))
            if key in allowed:
                current[key] = value
    for device in records:
        kind = str(device.get("deviceType", ""))
        device["renderer_class"] = (
            "software"
            if kind.endswith("_CPU")
            else "virtual"
            if kind.endswith("_VIRTUAL_GPU")
            else "hardware"
            if kind.endswith(("_INTEGRATED_GPU", "_DISCRETE_GPU"))
            else "unknown"
        )
        devices.append(checked(device, VulkanDevice, "vulkan.device"))
    return {"instance_version": instance_version, "devices": devices}


def parse_glx(output: str) -> GlxFields:
    """! @brief Extract GLX strings without renaming utility labels.
    @param output Brief glxinfo output.
    @return Observed fields and a renderer category when identifiable.
    """
    result: dict[str, str] = {}
    for line in output.splitlines():
        match = re.match(
            r"(OpenGL .*?(?:renderer string|version string|shading language version string)|direct rendering):\s*(.*)",
            line.strip(),
        )
        if match:
            key, value = match.groups()
            result[key] = value
    if "OpenGL renderer string" in result:
        result["renderer_class"] = classify(result["OpenGL renderer string"])
    return checked(result, GlxFields, "glx")


def run_probe(
    name: str,
    args: list[str],
    timeout: float = 20,
    environment: dict[str, str] | None = None,
    *,
    json_output: bool = False,
    observe: Callable[[int], None] | None = None,
) -> tuple[ProbeResult, str]:
    """! @brief Run a diagnostic with a deadline and one MiB output limit.
    @param name Executable resolved on the current PATH.
    @param args Arguments excluding the executable.
    @param timeout Maximum elapsed seconds.
    @param environment Optional complete child environment.
    @param json_output Keep driver stderr out of structured stdout.
    @param observe Optional PID observer before closing stdin on the first complete line.
    @return Outcome and captured output, empty on interruption or launch failure.
    @exception OSError Process cleanup failed.
    """
    executable = shutil.which(name)
    if not executable:
        return {"status": "unavailable", "reason": "tool_missing"}, ""
    limit = 1024 * 1024
    data = bytearray()
    deadline = time.monotonic() + timeout
    try:
        process = subprocess.Popen(
            [executable, *args],
            stdout=subprocess.PIPE,
            stdin=subprocess.PIPE if observe else None,
            stderr=subprocess.DEVNULL if json_output else subprocess.STDOUT,
            env=environment,
            start_new_session=True,
        )
    except OSError:
        return {"status": "failed", "reason": "execution_error"}, ""
    assert process.stdout is not None
    stream = process.stdout
    reason = None
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(stream, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    reason = "timeout"
                    break
                chunk = os.read(stream.fileno(), min(65536, limit + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > limit:
                    reason = "output_limit"
                    break
                if observe and process.stdin and not process.stdin.closed and b"\n" in chunk:
                    observe(process.pid)
                    process.stdin.close()
        if reason is None:
            process.wait(timeout=max(0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        reason = "timeout"
    except OSError:
        reason = "execution_error"
    finally:
        if reason is not None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        if process.stdin:
            process.stdin.close()
        stream.close()
    if reason:
        return {"status": "failed", "reason": reason}, ""
    return {
        "status": "available" if process.returncode == 0 else "failed",
        "exit_code": process.returncode,
    }, data.decode(errors="replace")


def verify_graphics() -> VerificationReport:
    """! @brief Observe EGL, Vulkan and display-dependent GLX independently.
    @return Version-one evidence including skipped or unsuccessful utilities.
    @exception OSError A diagnostic process could not be cleaned up.
    """
    outcome, output = run_probe("eglinfo", ["-B"])
    egl: EglResult = {**outcome, "platforms": parse_egl(output)}
    if any(p["status"] == "available" for p in egl["platforms"]):
        egl["status"] = "available" if egl.get("exit_code") == 0 else "partial"
    elif egl["status"] == "available":
        egl["status"] = "unverified"
    outcome, output = run_probe("vulkaninfo", ["--summary"])
    vulkan: VulkanResult = {**outcome, **parse_vulkan(output)}
    if vulkan["status"] == "available" and not vulkan["devices"]:
        vulkan["status"] = "unverified"
    glx: GlxResult
    if not os.environ.get("DISPLAY"):
        glx = {"status": "unavailable", "reason": "no_x11_display"}
    else:
        outcome, output = run_probe("glxinfo", ["-B"])
        glx = {**outcome, **parse_glx(output)}
        if glx["status"] == "available" and "OpenGL renderer string" not in glx:
            glx["status"] = "unverified"
    return {
        "schema_version": 1,
        "egl": egl,
        "vulkan": vulkan,
        "glx": glx,
        "qualification": "not_tested",
    }
