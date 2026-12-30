"""Qualification and acquisition regression tests."""

from dataclasses import replace
from unittest.mock import Mock, patch

import pytest

from forge_platform.location import FixPolicy, LocationFix, acquire_location, validate_fix

FIX = LocationFix(42.0, -83.0, 4.0, 1000, 288, "gps", True, True)


def test_valid_fix() -> None:
    validate_fix(FIX)


@pytest.mark.parametrize(
    "fix",
    [
        replace(FIX, permission_granted=None),
        replace(FIX, available=False),
        replace(FIX, provider="network"),
        replace(FIX, provider="simulated_drive"),
        replace(FIX, latitude_deg=float("nan")),
        replace(FIX, longitude_deg=181),
        replace(FIX, age_ms=-1),
        replace(FIX, age_ms=10001),
        replace(FIX, timestamp_ms=0),
        replace(FIX, horizontal_accuracy_m=None),
        replace(FIX, horizontal_accuracy_m=-1),
        replace(FIX, horizontal_accuracy_m=51),
        replace(FIX, horizontal_accuracy_m=float("inf")),
        replace(FIX, altitude_m=float("nan")),
    ],
)
def test_rejected_fix(fix: LocationFix) -> None:
    with pytest.raises(RuntimeError):
        validate_fix(fix)


def test_network_opt_in() -> None:
    validate_fix(
        replace(FIX, provider="network"),
        FixPolicy(allowed_providers=frozenset({"gps", "network"})),
    )


def test_acquisition_retry() -> None:
    provider = Mock()
    provider.read_fix.side_effect = [replace(FIX, age_ms=20000), FIX]
    assert acquire_location(provider, poll_interval_s=0.001) == FIX
    assert provider.read_fix.call_count == 2


def test_acquisition_timeout() -> None:
    provider = Mock()
    provider.read_fix.side_effect = RuntimeError("offline")
    with (
        patch(
            "forge_platform.location.acquisition.time.monotonic",
            side_effect=[0.0, 0.0, 1.0, 1.0],
        ),
        pytest.raises(RuntimeError, match="timed out"),
    ):
        acquire_location(provider, timeout_seconds=1.0)
