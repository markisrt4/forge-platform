# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Decode companion IMU frames independently of HTTP transport."""

from ..sensors import AndroidImuSample, Vector3
from .location import _integer, _number


def decode_imu(payload: dict[str, object]) -> AndroidImuSample:
    """! @brief Decode one ready snapshot or raise RuntimeError."""
    if payload.get("ready") is not True:
        raise RuntimeError("Android sensor bridge IMU is not ready")
    return AndroidImuSample(
        acceleration_mps2=_vector(payload, "acceleration_mps2"),
        linear_acceleration_mps2=_vector(payload, "linear_acceleration_mps2"),
        angular_velocity_rad_s=_vector(payload, "angular_velocity_rad_s"),
        magnetic_field_ut=_vector(payload, "magnetic_field_uT"),
        pressure_hpa=_number(payload, "pressure_hpa"),
        ambient_light_lux=_number(payload, "ambient_light_lux"),
        accelerometer_timestamp_ns=_integer(payload, "accelerometer_timestamp_ns"),
        linear_acceleration_timestamp_ns=_integer(payload, "linear_acceleration_timestamp_ns"),
        gyroscope_timestamp_ns=_integer(payload, "gyroscope_timestamp_ns"),
        magnetometer_timestamp_ns=_integer(payload, "magnetometer_timestamp_ns"),
        pressure_timestamp_ns=_integer(payload, "pressure_timestamp_ns"),
        ambient_light_timestamp_ns=_integer(payload, "ambient_light_timestamp_ns"),
        linear_acceleration_available=payload.get("linear_acceleration_available") is True,
        magnetometer_available=payload.get("magnetometer_available") is True,
        pressure_available=payload.get("pressure_available") is True,
        ambient_light_available=payload.get("ambient_light_available") is True,
    )


def _vector(payload: dict[str, object], name: str) -> Vector3:
    value = payload.get(name)
    if not isinstance(value, dict):
        raise RuntimeError(f"Android sensor bridge response is missing {name}")
    try:
        return Vector3(_number(value, "x"), _number(value, "y"), _number(value, "z"))
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(f"Android sensor bridge returned an invalid {name}") from exc
