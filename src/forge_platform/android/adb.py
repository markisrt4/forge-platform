"""! @brief Android Debug Bridge device targeting and shell commands."""

import re
import subprocess

from forge_platform.runner import run_command


def validate_serial(serial: str) -> str:
    """! @brief Reject empty, option-like or malformed device identifiers."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:_-]*", serial):
        raise ValueError("Invalid Android ADB device")
    return serial


def shell(
    serial: str | None, *arguments: str, timeout: float = 5, include_error: bool = False
) -> str:
    """! @brief Execute trusted remote shell words on an explicit or ADB-selected device.
    @warning Android joins shell words. Validate dynamic inputs before calling.
    """
    target = [] if serial is None else ["-s", validate_serial(serial)]
    try:
        result = run_command(["adb", *target, "shell", *arguments], timeout=timeout)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("Android connection failed") from error
    output = result.stdout + result.stderr
    if result.returncode or any(
        key in output for key in ("Exception", "Error:", "Unknown command")
    ):
        detail = f": {output.strip()[:300]}" if include_error else ""
        raise RuntimeError(f"Android rejected the request{detail}")
    return result.stdout
