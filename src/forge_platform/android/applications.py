"""! @brief Android application operations independent of presentation."""

import re
from dataclasses import dataclass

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
