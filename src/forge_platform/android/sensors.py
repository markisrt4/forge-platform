# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Common inertial measurement unit data types."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Vector3:
    """Represent a three-dimensional vector."""

    x: float
    y: float
    z: float


@dataclass(frozen=True, slots=True)
class AndroidImuSample:
    """! @brief Companion snapshot with sensor timestamps in nanoseconds."""

    acceleration_mps2: Vector3
    linear_acceleration_mps2: Vector3
    angular_velocity_rad_s: Vector3
    magnetic_field_ut: Vector3
    pressure_hpa: float
    ambient_light_lux: float
    accelerometer_timestamp_ns: int
    linear_acceleration_timestamp_ns: int
    gyroscope_timestamp_ns: int
    magnetometer_timestamp_ns: int
    pressure_timestamp_ns: int
    ambient_light_timestamp_ns: int
    linear_acceleration_available: bool
    magnetometer_available: bool
    pressure_available: bool
    ambient_light_available: bool
