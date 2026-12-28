"""! @brief Read-only host discovery."""

import os
import platform

from .contracts import SystemInfo


def detect_system() -> SystemInfo:
    """! @brief Infer host details including Termux from the current process.
    @return OS and session metadata with fallbacks for missing release files.
    """
    prefix = os.environ.get("PREFIX", "")
    termux = prefix.startswith("/data/data/com.termux/files/usr")
    try:
        release = platform.freedesktop_os_release()
    except OSError:
        release = {}
    return {
        "os": "android" if termux else platform.system().lower(),
        "distribution": "termux" if termux else release.get("ID", "unknown"),
        "architecture": platform.machine(),
        "kernel": os.uname().release if hasattr(os, "uname") else platform.release(),
        "os_version": platform.release()
        if termux
        else release.get("VERSION_ID", platform.release()),
        "session": os.environ.get("XDG_SESSION_TYPE", "unknown"),
    }
