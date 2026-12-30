"""! @brief Android display configuration without desktop toolkit dependencies."""

from collections.abc import Mapping
from pathlib import Path


def session_environment(
    environment: Mapping[str, str], runtime: Path, socket: str
) -> dict[str, str]:
    """! @brief Bind the compositor and audio sockets to the same user runtime."""
    return dict(
        environment,
        XDG_RUNTIME_DIR=str(runtime),
        WAYLAND_DISPLAY=socket,
        PULSE_RUNTIME_PATH=environment.get("PULSE_RUNTIME_PATH") or str(runtime / "pulse"),
        ADB_LOCAL_TRANSPORT_MAX_PORT="5555",
    )


def encoder_size(width: int, height: int) -> tuple[int, int]:
    """! @brief Preserve aspect ratio with even dimensions of at least 1280 by 720."""
    width, height = max(1, int(width)), max(1, int(height))
    scale = max(1280 / width, 720 / height)
    return max(2, round(width * scale / 2) * 2), max(2, round(height * scale / 2) * 2)
