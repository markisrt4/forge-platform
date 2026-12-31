"""! @brief Exercise companion framing without a device."""

import json
from io import BytesIO
from unittest.mock import patch

import pytest

from forge_platform.android.bridge import AndroidSensorBridgeClient


def test_stream_matches_snapshot_and_closes_on_bad_frame() -> None:
    vector = dict(x=1, y=2, z=3)
    frame = dict(
        ready=True,
        acceleration_mps2=vector,
        linear_acceleration_mps2=vector,
        angular_velocity_rad_s=vector,
        magnetic_field_uT=vector,
        pressure_hpa=1000,
        ambient_light_lux=42,
    )
    for key in (
        "accelerometer",
        "linear_acceleration",
        "gyroscope",
        "magnetometer",
        "pressure",
        "ambient_light",
    ):
        frame[key + "_timestamp_ns"] = 123
    encoded = json.dumps(frame).encode()
    stream = BytesIO(b"\n" + encoded + b"\n[]\n")
    with patch(
        "forge_platform.android.bridge.client.urlopen", side_effect=[BytesIO(encoded), stream]
    ):
        client = AndroidSensorBridgeClient()
        sample = client.read_imu()
        assert sample.magnetic_field_ut.z == 3
        frames = client.stream_imu()
        assert next(frames) == sample
        with pytest.raises(RuntimeError):
            next(frames)
    assert stream.closed
