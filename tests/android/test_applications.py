"""! @brief Exercise device and session boundaries."""

from unittest.mock import patch

import pytest

from forge_platform.android.applications import force_stop
from forge_platform.android.intents import AndroidIntentLauncher
from forge_platform.android.waydroid import WaydroidLauncher, WaydroidLauncherError


def test_no_session_start_or_shell_injection() -> None:
    with (
        patch("shutil.which", return_value="waydroid"),
        patch(
            "forge_platform.runner.run_probe", return_value=({"exit_code": 0}, "Session: STOPPED")
        ) as run,
    ):
        with pytest.raises(WaydroidLauncherError):
            WaydroidLauncher().launch_app("com.example")
        with pytest.raises(ValueError):
            force_stop("com.example; id")
        assert run.call_count == 1


def test_intent_fallback() -> None:
    with patch("forge_platform.runner.run_probe") as run:
        run.side_effect = [({"exit_code": 1}, "missing"), ({"exit_code": 0}, "")]
        assert AndroidIntentLauncher("am").open_package_or_uri("org.example", "geo:0,0") == "uri"
        assert run.call_args.args[1][-1] == "geo:0,0"


def test_offline_is_not_absence() -> None:
    from forge_platform.android.applications import package_status

    with patch("forge_platform.runner.run_probe") as run:
        run.side_effect = [({"exit_code": 1}, ""), ({"exit_code": 1}, "unauthorized")]
        assert package_status("org.example") is None
        run.side_effect = [({"exit_code": 1}, "")] * 2
        assert package_status("org.example") is False
