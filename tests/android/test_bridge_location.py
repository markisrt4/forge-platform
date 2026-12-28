"""Regression coverage for the existing Android location wire contract."""

import io
import json
from unittest.mock import patch
from urllib.error import URLError

import pytest

from forge_platform.android.bridge import AndroidSensorBridgeClient
from forge_platform.android.bridge.location import decode_location


def payload() -> dict[str, object]:
    return {
        "ready": True,
        "latitude": 42.0,
        "longitude": -83.0,
        "timestamp_ms": 1000,
        "age_ms": 340,
        "provider": "gps",
        "horizontal_accuracy_m": 5.0,
        "permission_granted": True,
        "available": True,
    }


def test_location_snapshot() -> None:
    sample = decode_location(payload())
    assert sample.latitude_deg == 42.0
    assert sample.longitude_deg == -83.0
    assert sample.age_ms == 340
    assert sample.provider == "gps"
    assert sample.horizontal_accuracy_m == 5.0
    assert sample.altitude_m is None
    assert sample.permission_granted is True
    assert sample.available is True


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ready", False),
        ("latitude", 91),
        ("longitude", -181),
        ("latitude", True),
        ("longitude", float("nan")),
        ("horizontal_accuracy_m", float("inf")),
        ("timestamp_ms", True),
        ("age_ms", 0.5),
        ("available", "true"),
    ],
)
def test_invalid_snapshot(field: str, value: object) -> None:
    data = payload()
    data[field] = value
    with pytest.raises(RuntimeError):
        decode_location(data)


def test_transport_location() -> None:
    client = AndroidSensorBridgeClient("http://127.0.0.1:8766/", 1.5)
    with patch(
        "forge_platform.android.bridge.client.urlopen",
        return_value=io.BytesIO(json.dumps(payload()).encode()),
    ) as request:
        assert client.read_location().provider == "gps"
        request.assert_called_once_with("http://127.0.0.1:8766/location", timeout=1.5)


@pytest.mark.parametrize("body", [b"[]", b"invalid", b"\xff"])
def test_invalid_response(body: bytes) -> None:
    with patch(
        "forge_platform.android.bridge.client.urlopen", return_value=io.BytesIO(body)
    ), pytest.raises(RuntimeError):
        AndroidSensorBridgeClient().read_location()


def test_unavailable() -> None:
    with patch(
        "forge_platform.android.bridge.client.urlopen", side_effect=URLError("offline")
    ):
        client = AndroidSensorBridgeClient()
        assert not client.is_available
        with pytest.raises(RuntimeError):
            client.read_location()


def test_health() -> None:
    with patch(
        "forge_platform.android.bridge.client.urlopen",
        return_value=io.BytesIO(b'{"status":"ready"}'),
    ):
        assert AndroidSensorBridgeClient().is_available


def test_policy_is_separate() -> None:
    data = payload()
    data.update(provider="simulated_drive", age_ms=100000)
    assert decode_location(data).provider == "simulated_drive"
