"""Location CLI and Android adapter regression coverage."""

import json
from unittest.mock import patch

import pytest

from forge_platform.android.bridge.location import AndroidLocationSample
from forge_platform.android.bridge.provider import AndroidLocationProvider
from forge_platform.cli import main
from forge_platform.location import LocationFix

FIX = LocationFix(42.0, -83.0, 4.0, 1000, 288, "gps", True, True, 200.0, "ellipsoid")


@pytest.mark.parametrize("include", [False, True])
def test_cli_privacy(include: bool, capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["forge-platform", "location", "acquire", "--json"]
    if include:
        argv.append("--include-coordinates")
    with (
        patch("sys.argv", argv),
        patch("forge_platform.location.cli.acquire_location", return_value=FIX),
    ):
        assert main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "qualified"
    for key in ("latitude_deg", "longitude_deg", "altitude_m"):
        assert (key in report) == include


def test_cli_unavailable(capsys: pytest.CaptureFixture[str]) -> None:
    with (
        patch("sys.argv", ["forge-platform", "location", "acquire", "--json"]),
        patch("forge_platform.location.cli.acquire_location", side_effect=RuntimeError("offline")),
    ):
        assert main() == 3
    assert json.loads(capsys.readouterr().out)["status"] == "unavailable"


def test_android_adapter() -> None:
    sample = AndroidLocationSample(
        42.0, -83.0, 200.0, None, None, 4.0, 1000, 288, "gps", True, True
    )
    with patch("forge_platform.android.bridge.provider.AndroidSensorBridgeClient") as client:
        client.return_value.read_location.return_value = sample
        assert AndroidLocationProvider().read_fix(0.5) == FIX
        client.assert_called_once_with("http://127.0.0.1:8766", 0.5)
