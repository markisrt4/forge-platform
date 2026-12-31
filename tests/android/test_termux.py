"""! @brief Exercise Termux wire data and timeouts."""

import subprocess
from unittest.mock import patch

import pytest

from forge_platform.android.termux.location import TermuxLocationClient
from forge_platform.android.termux.sensor import TermuxSensorClient


def test_termux_commands() -> None:
    with (
        patch("shutil.which", return_value="/bin/tool"),
        patch("forge_platform.android.termux.command.run_probe") as run,
    ):
        run.return_value = {"status": "available"}, '{"latitude":0,"elapsedMs":5}'
        fix = TermuxLocationClient().read()
        assert fix.latitude_deg == 0 and fix.elapsed_ms == 5 and fix.speed_mps is None
        run.return_value = {"status": "available"}, '{"Gyro":{"values":[1,2,3]}}'
        assert TermuxSensorClient().read_vector("gyro").y == 2
        run.return_value = {"status": "failed", "reason": "timeout"}, ""
        with pytest.raises(subprocess.TimeoutExpired):
            TermuxSensorClient().list_sensors()
