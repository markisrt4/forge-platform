# SPDX-License-Identifier: MIT
"""HTTP transport for the Android companion bridge."""

import json
import math
from collections.abc import Iterator
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from ..sensors import AndroidImuSample
from .imu import decode_imu
from .location import AndroidLocationSample, decode_location


class AndroidSensorBridgeClient:
    """Read hardware snapshots from the existing companion HTTP API."""

    def __init__(
        self, base_url: str = "http://127.0.0.1:8766", timeout_seconds: float = 2.0
    ) -> None:
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("Bridge timeout must be positive and finite")
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds

    @property
    def is_available(self) -> bool:
        """Return whether the companion reports sensor readiness."""
        try:
            return self._get_json("/health").get("status") == "ready"
        except RuntimeError:
            return False

    def read_location(self) -> AndroidLocationSample:
        """Read a location snapshot without applying application fix policy."""
        return decode_location(self._get_json("/location"))

    def read_imu(self) -> AndroidImuSample:
        """! @brief Read one diagnostic IMU snapshot."""
        return decode_imu(self._get_json("/imu"))

    def stream_imu(self) -> Iterator[AndroidImuSample]:
        """! @brief Yield IMU samples from the bridge's persistent NDJSON stream."""
        try:
            with urlopen(
                self._base_url + "/stream/imu",
                timeout=self._timeout_seconds,
            ) as response:
                for raw_line in response:
                    line = raw_line.strip()
                    if not line:
                        continue
                    try:
                        payload = json.loads(line)
                    except ValueError as exc:
                        raise RuntimeError(
                            f"Android sensor bridge returned invalid stream JSON: {exc}"
                        ) from exc
                    if not isinstance(payload, dict):
                        raise RuntimeError(
                            "Android sensor bridge stream returned a non-object JSON value"
                        )
                    yield decode_imu(payload)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Android sensor bridge stream failed: {exc}") from exc

    def _get_json(self, path: str) -> dict[str, object]:
        try:
            with urlopen(self._base_url + path, timeout=self._timeout_seconds) as response:
                payload = json.load(response)
        except (HTTPError, URLError, OSError, ValueError) as exc:
            raise RuntimeError("Android sensor bridge request failed") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Android sensor bridge returned a non-object JSON response")
        return payload
