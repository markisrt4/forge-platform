"""! @brief Android application operations independent of presentation."""

import re
import subprocess
from dataclasses import dataclass

from forge_platform.runner import run_command

from .adb import shell


@dataclass(frozen=True)
class AndroidApp:
    """! @brief Installed application identity."""

    name: str
    package: str


def valid_package(package: str) -> bool:
    """! @brief Accept dotted Android identifiers safe for the device shell."""
    return re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+", package) is not None


def installed(package: str, serial: str | None = None) -> bool:
    """! @brief Query the selected device without starting an activity."""
    if not valid_package(package):
        raise ValueError("Invalid Android package")
    output = shell(serial, "pm", "path", package, include_error=True)
    return any(line.startswith("package:") for line in output.splitlines())


def force_stop(package: str, serial: str | None = None) -> None:
    """! @brief Stop only the named package on the selected device."""
    if not valid_package(package):
        raise ValueError("Invalid Android package")
    shell(serial, "am", "force-stop", package)


def package_status(package: str) -> bool | None:
    """! @brief Return None for inconclusive results, including broken ADB connections."""
    if not valid_package(package):
        return None
    # Android can filter a local negative answer for the Termux UID.
    for local in (True, False):
        prefix = ["/system/bin/pm"] if local else ["adb", "shell", "pm"]
        try:
            result = run_command([*prefix, "path", package], timeout=2 if local else 5)
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode == 0 and any(
            line.startswith("package:") for line in result.stdout.splitlines()
        ):
            return True
        if (
            not local
            and result.returncode in (0, 1)
            and not (result.stdout + result.stderr).strip()
        ):
            return False
    return None
