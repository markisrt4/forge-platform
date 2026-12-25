"""Bounded, read-only graphics utility probes."""

import os
import re
import selectors
import shutil
import signal
import subprocess
import time
from typing import Any

from .contracts import EglRecord


def classify(renderer: str) -> str:
    value = renderer.lower()
    if any(x in value for x in ("llvmpipe", "softpipe", "swrast", "swiftshader")):
        return "software"
    if any(x in value for x in ("virgl", "svga", "vmware")):
        return "virtual"
    if any(x in value for x in ("adreno", "radeon", "intel", "nvidia", "mali", "v3d", "panfrost")):
        return "hardware"
    return "unknown"


def parse_egl(output: str) -> list[EglRecord]:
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
                    context = current["contexts"].setdefault(profile, {})
                    context[field.replace(" ", "_")] = value
                    if field == "renderer":
                        context["renderer_class"] = classify(value)
    return records


def parse_vulkan(output: str) -> dict[str, Any]:
    devices: list[dict[str, Any]] = []
    result: dict[str, Any] = {"instance_version": None, "devices": devices}
    current: dict[str, Any] | None = None
    allowed = {
        "apiVersion",
        "driverVersion",
        "vendorID",
        "deviceID",
        "deviceType",
        "deviceName",
        "driverID",
        "driverName",
        "driverInfo",
        "conformanceVersion",
    }
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("Vulkan Instance Version:"):
            result["instance_version"] = line.split(":", 1)[1].strip()
        elif re.fullmatch(r"GPU\d+:", line):
            current = {"index": int(line[3:-1])}
            devices.append(current)
        elif current is not None and "=" in line:
            key, value = (x.strip() for x in line.split("=", 1))
            if key in allowed:
                current[key] = value
    for device in devices:
        kind = device.get("deviceType", "")
        device["renderer_class"] = (
            "software"
            if kind.endswith("_CPU")
            else "virtual"
            if kind.endswith("_VIRTUAL_GPU")
            else "hardware"
            if kind.endswith(("_INTEGRATED_GPU", "_DISCRETE_GPU"))
            else "unknown"
        )
    return result


def parse_glx(output: str) -> dict[str, str]:
    result = {}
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
    return result


def run_probe(
    name: str, args: list[str], timeout: float = 20, environment: dict[str, str] | None = None
) -> tuple[dict[str, Any], str]:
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
            stderr=subprocess.STDOUT,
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
        stream.close()
    if reason:
        return {"status": "failed", "reason": reason}, ""
    return {
        "status": "available" if process.returncode == 0 else "failed",
        "exit_code": process.returncode,
    }, data.decode(errors="replace")


def verify_graphics() -> dict[str, Any]:
    egl, output = run_probe("eglinfo", ["-B"])
    egl["platforms"] = parse_egl(output)
    if any(p["status"] == "available" for p in egl["platforms"]):
        egl["status"] = "available" if egl.get("exit_code") == 0 else "partial"
    elif egl["status"] == "available":
        egl["status"] = "unverified"
    vulkan, output = run_probe("vulkaninfo", ["--summary"])
    vulkan.update(parse_vulkan(output))
    if vulkan["status"] == "available" and not vulkan["devices"]:
        vulkan["status"] = "unverified"
    if not os.environ.get("DISPLAY"):
        glx = {"status": "unavailable", "reason": "no_x11_display"}
    else:
        glx, output = run_probe("glxinfo", ["-B"])
        glx.update(parse_glx(output))
        if glx["status"] == "available" and "OpenGL renderer string" not in glx:
            glx["status"] = "unverified"
    return {
        "schema_version": 1,
        "egl": egl,
        "vulkan": vulkan,
        "glx": glx,
        "qualification": "not_tested",
    }
