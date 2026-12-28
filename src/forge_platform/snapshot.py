"""! @brief Explicit, short-lived capability snapshots; no implicit disk cache."""

import hashlib
import json
import math
import os
import time
from pathlib import Path

from .contracts import CapabilitySnapshot, Inventory, ProbeResult, VerificationReport
from .graphics import detect_graphics
from .probes import verify_graphics
from .validation import checked

MAX_BYTES = 4 * 1024 * 1024
DEFAULT_MAX_AGE = 300


def fingerprint(inventory: Inventory) -> str:
    """! @brief Bind inventory to graphics variables and tool metadata.
    @param inventory Current read-only discovery result.
    @return SHA-256 digest for cache invalidation without authentication.
    """
    # Hash environment values rather than publishing paths or credentials.
    prefixes = ("MESA_", "LIBGL_", "GALLIUM_", "EGL_", "VK_", "TU_", "DRI_", "ZINK_", "LD_")
    environment = {
        k: v
        for k, v in os.environ.items()
        if k.startswith(prefixes)
        or k in ("DISPLAY", "WAYLAND_DISPLAY", "PATH", "PREFIX", "XDG_RUNTIME_DIR")
    }
    tools: dict[str, list[int] | None] = {}
    for name, path in inventory["tools"].items():
        if path:
            try:
                stat = Path(path).stat()
                tools[name] = [stat.st_size, stat.st_mtime_ns, stat.st_ino]
            except OSError:
                tools[name] = None
    identity = {"inventory": inventory, "environment": environment, "tools": tools}
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def capture() -> CapabilitySnapshot:
    """! @brief Collect one verification report between inventory checks.
    @return Version-one evidence for caller-managed reuse.
    @exception ValueError The graphics environment changed during capture.
    @exception OSError Discovery or probe cleanup failed.
    """
    inventory = detect_graphics()
    before = fingerprint(inventory)
    report = verify_graphics()
    if before != fingerprint(detect_graphics()):
        raise ValueError("graphics environment changed during capture")
    return {
        "schema_version": 1,
        "kind": "forge-platform.graphics.snapshot",
        "captured_at": time.time(),
        "fingerprint": before,
        "inventory": inventory,
        "verification": report,
    }


def _check_report(report: VerificationReport) -> None:
    """! @brief Check that reported successes have corresponding evidence.
    @param report Structurally validated utility results.
    @exception ValueError Inconsistent platform, renderer or device evidence.
    """
    outcomes: tuple[tuple[str, ProbeResult], ...] = (
        ("egl", report["egl"]),
        ("glx", report["glx"]),
        ("vulkan", report["vulkan"]),
    )
    for name, result in outcomes:
        status = result["status"]
        code = result.get("exit_code")
        if status == "partial" and name != "egl":
            raise ValueError(f"verification.{name}.status: partial requires EGL platforms")
        if status == "available" and code != 0:
            raise ValueError(f"verification.{name}.exit_code: expected zero for available probe")
        if status in ("partial", "failed") and code == 0:
            raise ValueError(f"verification.{name}.exit_code: inconsistent with {status}")
        if status in ("failed", "unavailable") and code is None and not result.get("reason"):
            raise ValueError(f"verification.{name}.reason: missing diagnostic")
    egl = report["egl"]
    initialized = False
    for index, platform in enumerate(egl["platforms"]):
        path = f"verification.egl.platforms[{index}]"
        if platform["status"] == "partial":
            raise ValueError(f"{path}.status: partial applies to the utility only")
        if platform["status"] == "available":
            initialized = True
            if not platform.get("egl_version"):
                raise ValueError(f"{path}.egl_version: missing initialized EGL version")
        for profile, context in platform["contexts"].items():
            if ("renderer" in context) != ("renderer_class" in context):
                raise ValueError(f"{path}.contexts.{profile}: incomplete renderer identity")
    if initialized != (egl["status"] in ("available", "partial")):
        raise ValueError("verification.egl.status: inconsistent with initialized platforms")
    glx = report["glx"]
    if glx["status"] == "available" and not glx.get("OpenGL renderer string"):
        raise ValueError("verification.glx: missing OpenGL renderer string")
    if ("OpenGL renderer string" in glx) != ("renderer_class" in glx):
        raise ValueError("verification.glx: incomplete renderer identity")
    vulkan = report["vulkan"]
    if vulkan["status"] == "available" and not vulkan["devices"]:
        raise ValueError("verification.vulkan.devices: expected an enumerated device")
    for index, device in enumerate(vulkan["devices"]):
        if device["index"] < 0:
            raise ValueError(f"verification.vulkan.devices[{index}].index: negative device index")


def load(path: Path, max_age: float = DEFAULT_MAX_AGE) -> CapabilitySnapshot:
    """! @brief Validate a bounded local snapshot without running graphics utilities.
    @param path Caller-owned JSON snapshot.
    @param max_age Maximum age in seconds, inclusive.
    @return Validated version-one snapshot for the current environment.
    @exception OSError Snapshot or inventory could not be read.
    @exception ValueError Invalid schema, data, freshness or environment identity.
    """
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"snapshot exceeds size limit of {MAX_BYTES} bytes")
    try:
        decoded: object = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"invalid snapshot JSON: {error}") from error
    snapshot = checked(decoded, CapabilitySnapshot, "snapshot")
    captured = snapshot["captured_at"]
    now = time.time()
    if not 0 <= max_age < math.inf or not 0 <= captured <= now:
        raise ValueError("invalid snapshot captured_at timestamp or max_age")
    if now - captured > max_age:
        raise ValueError("snapshot expired, capture fresh graphics evidence")
    inventory = snapshot["inventory"]
    for section, required, present in (
        ("tools", {"glxinfo", "eglinfo", "vulkaninfo"}, set(inventory["tools"])),
        ("display", {"DISPLAY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE"}, set(inventory["display"])),
        ("apis", {"opengl", "gles", "egl", "glx", "vulkan"}, set(inventory["apis"])),
    ):
        missing = required - present
        if missing:
            raise ValueError(f"inventory.{section}: missing {sorted(missing)}")
    _check_report(snapshot["verification"])
    current = detect_graphics()
    if inventory != current or snapshot["fingerprint"] != fingerprint(current):
        raise ValueError("snapshot environment mismatch, recapture on the current host")
    return snapshot
