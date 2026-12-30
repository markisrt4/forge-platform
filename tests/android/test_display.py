"""! @brief Preserve virtual display geometry and session overrides."""

from pathlib import Path

import pytest

from forge_platform.android.display import session_environment
from forge_platform.android.scrcpy import viewer_command


def test_viewer_frame() -> None:
    command, frame = viewer_command("org.example", "My app", "software", 800, 600)
    assert frame == (1280, 960)
    assert "--new-display=1280x960/240" in command
    assert "--window-title=My app" in command
    with pytest.raises(ValueError):
        viewer_command("org.example", "App", "invalid", 800, 600)


def test_session_audio_path() -> None:
    runtime = Path("/run/user/123")
    assert session_environment({}, runtime, "wl")["PULSE_RUNTIME_PATH"] == str(runtime / "pulse")
    env = {"PULSE_RUNTIME_PATH": "/custom"}
    assert session_environment(env, runtime, "wl")["PULSE_RUNTIME_PATH"] == "/custom"
    assert "WAYLAND_DISPLAY" not in env


def test_virtual_display_only() -> None:
    from forge_platform.android.scrcpy import display_id, open_on_display

    assert display_id(b"New display: 800x600 (id=9)") == 9
    with pytest.raises(ValueError):
        open_on_display("org.example", "geo:0,0", 0)
