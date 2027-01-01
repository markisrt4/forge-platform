"""Health monitor presentation tests."""

from forge_platform.performance.health import _lines
from forge_platform.performance.linux import LinuxPerformanceBackend


def test_missing_thermal_and_memory(tmp_path):
    snapshot = LinuxPerformanceBackend(tmp_path, tmp_path).snapshot(
        categories=("cpu", "memory", "thermal")
    )
    rows = _lines(snapshot, None, None)
    assert "CPU busy: Unavailable" in rows
    assert "Memory used: Unavailable" in rows
    assert "Hottest thermal zone: Unavailable" in rows
    assert "Session peak: Unavailable" in rows
