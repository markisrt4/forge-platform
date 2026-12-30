"""! @brief Build scrcpy viewer arguments independently of window ownership."""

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
