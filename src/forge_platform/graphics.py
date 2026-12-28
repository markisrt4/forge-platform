"""! @brief Read-only graphics inventory; no context or acceleration claims."""

import os
import re
import shutil
from pathlib import Path

from .contracts import GraphicsDevice, Inventory
from .system import detect_system


def detect_graphics(drm: Path = Path("/sys/class/drm"), dev: Path = Path("/dev")) -> Inventory:
    """! @brief Inspect DRM and KGSL nodes without opening a graphics context.
    @param drm Sysfs directory containing card entries.
    @param dev Device root for node access checks.
    @return Inventory with unverified acceleration and APIs.
    """
    devices: list[GraphicsDevice] = []
    for entry in sorted(drm.glob("card*")):
        if not re.fullmatch(r"card[0-9]+", entry.name):
            continue
        device = entry / "device"

        def read(name: str, device: Path = device) -> str | None:
            """! @brief Read an optional sysfs attribute.
            @param name Attribute filename.
            @param device Current card device directory.
            @return Trimmed value or None on an I/O error.
            """
            try:
                return (device / name).read_text().strip()
            except OSError:
                return None

        driver = device / "driver"
        node = dev / "dri" / entry.name
        devices.append(
            {
                "node": str(node),
                "vendor_id": read("vendor"),
                "device_id": read("device"),
                "kernel_driver": driver.resolve().name if driver.is_symlink() else None,
                "read_write_access": os.access(node, os.R_OK | os.W_OK),
            }
        )
    kgsl = dev / "kgsl-3d0"
    if kgsl.exists():
        devices.append(
            {
                "node": str(kgsl),
                "vendor_id": None,
                "device_id": None,
                "kernel_driver": None,
                "read_write_access": os.access(kgsl, os.R_OK | os.W_OK),
            }
        )
    return {
        "schema_version": 1,
        "system": detect_system(),
        "devices": devices,
        "display": {
            key: os.environ.get(key) for key in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE")
        },
        "tools": {name: shutil.which(name) for name in ("glxinfo", "eglinfo", "vulkaninfo")},
        "acceleration": {"status": "unverified"},
        "apis": {
            name: {"status": "unverified"} for name in ("opengl", "gles", "egl", "glx", "vulkan")
        },
        "qualification": "not_tested",
    }
