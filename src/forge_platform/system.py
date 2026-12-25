"""Read-only host discovery."""
import os
import platform


def detect_system() -> dict[str, str]:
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
        "kernel": platform.release(),
        "session": os.environ.get("XDG_SESSION_TYPE", "unknown"),
    }
