# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Low-level Termux:API sensor access."""

from __future__ import annotations

import shutil
from typing import Any

from ..sensors import Vector3
from .command import read_json


class TermuxSensorClient:
    """Read Android sensors exposed by the ``termux-sensor`` command."""

    def __init__(self, *, timeout_seconds: float = 5.0) -> None:
        if timeout_seconds <= 0.0:
            raise ValueError("timeout_seconds must be greater than zero")
        self._timeout_seconds = timeout_seconds

    @property
    def is_available(self) -> bool:
        return shutil.which("termux-sensor") is not None

    def list_sensors(self) -> tuple[str, ...]:
        payload = self._run(["termux-sensor", "-l"])
        sensors = payload.get("sensors")
        if not isinstance(sensors, list):
            raise RuntimeError("Unexpected termux-sensor inventory payload")
        return tuple(str(sensor) for sensor in sensors)

    def read_vector(self, sensor_name: str) -> Vector3:
        """Read one three-axis sample from one named sensor."""
        payload = self._run(["termux-sensor", "-s", sensor_name, "-n", "1"])
        matching_key = next(
            (key for key in payload if sensor_name.lower() in key.lower()),
            None,
        )
        if matching_key is None:
            raise RuntimeError(f"No Termux sensor result matched {sensor_name!r}")

        entry = payload[matching_key]
        if not isinstance(entry, dict):
            raise RuntimeError(f"Unexpected Termux sensor payload for {sensor_name!r}")
        values = entry.get("values")
        if not isinstance(values, list) or len(values) < 3:
            raise RuntimeError(f"Termux sensor {sensor_name!r} did not return a 3-axis sample")

        return Vector3(float(values[0]), float(values[1]), float(values[2]))

    def _run(self, command: list[str]) -> dict[str, Any]:
        if not self.is_available:
            raise RuntimeError(
                "termux-sensor is not available; install Termux:API and the termux-api package"
            )
        return read_json(command, self._timeout_seconds)
