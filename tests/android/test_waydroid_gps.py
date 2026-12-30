"""! @brief Guard remote location ownership without a device."""

from unittest.mock import patch

import pytest

from forge_platform.android.waydroid_gps import WaydroidGps


def test_no_mutation_on_foreign_guest() -> None:
    with patch("forge_platform.runner.run_probe", return_value=({"exit_code": 0}, "Phone")) as run:
        with pytest.raises(RuntimeError, match="not Waydroid"):
            WaydroidGps(lambda: "device", "test").send_location(0, 0, 5)
        run.assert_called_once_with(
            "adb", ["-s", "device", "shell", "getprop ro.product.model; dumpsys location"], 2
        )


def test_tag_must_be_inside_gps_section() -> None:
    dump = (
        "Waydroid\nLocation Providers:\n  gps provider [mock]:\n"
        "  network provider:\n    extra attribution tags=[test]\n"
    )
    with patch("forge_platform.android.waydroid_gps.shell", return_value=dump) as shell:
        WaydroidGps(lambda: "device", "test").clear_owned_provider("device")
        assert shell.call_count == 1
