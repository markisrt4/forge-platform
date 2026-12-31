"""! @brief Build scrcpy viewer arguments independently of window ownership."""

import re
import shlex

from .adb import shell
from .applications import valid_package
from .display import encoder_size


def viewer_command(
    package: str, title: str, renderer: str, width: int, height: int
) -> tuple[list[str], tuple[int, int]]:
    """! @brief Return viewer argv and the pixel frame used for input mapping."""
    if renderer not in ("opengl", "opengles2", "software"):
        raise ValueError("Renderer must be opengl, opengles2 or software")
    width, height = max(1, int(width)), max(1, int(height))
    frame = encoder_size(width, height)
    return [
        "scrcpy",
        f"--new-display={frame[0]}x{frame[1]}/240",
        f"--start-app={package}",
        "--no-audio",
        "--window-borderless",
        f"--window-title={title}",
        f"--render-driver={renderer}",
        f"--window-width={width}",
        f"--window-height={height}",
        "--window-x=0",
        "--window-y=0",
    ], frame


def display_id(log: bytes) -> int | None:
    """! @brief Read the virtual display identifier from this viewer's log segment."""
    match = re.search(rb"New display:[^\r\n]*\(id=(\d+)\)", log)
    return int(match[1]) if match else None


def open_on_display(package: str, uri: str, display: int) -> None:
    """! @brief Deliver a quoted VIEW intent exclusively to a virtual display."""
    if display <= 0 or not valid_package(package):
        raise ValueError("Expected a virtual display and Android package")
    command = shlex.join(
        [
            "am",
            "start",
            "--display",
            str(display),
            "-a",
            "android.intent.action.VIEW",
            "-d",
            uri,
            "-p",
            package,
        ]
    )
    if "unable to resolve" in shell(None, command):
        raise RuntimeError("Android could not resolve the destination")
