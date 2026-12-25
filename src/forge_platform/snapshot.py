"""Explicit, short-lived capability snapshots; no implicit disk cache."""

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from .contracts import Inventory
from .graphics import detect_graphics
from .probes import verify_graphics

MAX_BYTES = 4 * 1024 * 1024
DEFAULT_MAX_AGE = 300


def fingerprint(inventory: Inventory) -> str:
    # Hash environment values rather than publishing paths or credentials.
    prefixes = ("MESA_", "LIBGL_", "GALLIUM_", "EGL_", "VK_", "TU_", "DRI_", "ZINK_", "LD_")
    environment = {
        k: v
        for k, v in os.environ.items()
        if k.startswith(prefixes)
        or k in ("DISPLAY", "WAYLAND_DISPLAY", "PATH", "PREFIX", "XDG_RUNTIME_DIR")
    }
    tools: dict[str, list[int] | None] = {}
    for name, path in inventory.get("tools", {}).items():
        if path:
            try:
                stat = Path(path).stat()
                tools[name] = [stat.st_size, stat.st_mtime_ns, stat.st_ino]
            except OSError:
                tools[name] = None
    identity = {"inventory": inventory, "environment": environment, "tools": tools}
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def capture() -> dict[str, Any]:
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


def load(path: Path, max_age: float = DEFAULT_MAX_AGE) -> dict[str, Any]:
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("snapshot exceeds size limit")
    snapshot = json.loads(data)
    if (
        not isinstance(snapshot, dict)
        or snapshot.get("schema_version") != 1
        or snapshot.get("kind") != "forge-platform.graphics.snapshot"
    ):
        raise ValueError("unsupported snapshot contract")
    captured = snapshot.get("captured_at")
    if not isinstance(captured, (int, float)) or not 0 <= time.time() - captured <= max_age:
        raise ValueError("snapshot expired or invalid timestamp")
    if snapshot.get("fingerprint") != fingerprint(detect_graphics()):
        raise ValueError("snapshot environment mismatch")
    report = snapshot.get("verification")
    if (
        not isinstance(report, dict)
        or report.get("schema_version") != 1
        or not all(isinstance(report.get(k), dict) for k in ("egl", "glx", "vulkan"))
    ):
        raise ValueError("invalid verification report")
    return dict(snapshot)
