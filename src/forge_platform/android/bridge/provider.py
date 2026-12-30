"""Adapt the Android companion location contract to generic platform fixes."""

from forge_platform.location.contracts import LocationFix

from .client import AndroidSensorBridgeClient


class AndroidLocationProvider:
    """Read location through the existing companion HTTP client."""

    def __init__(self, base_url: str = "http://127.0.0.1:8766") -> None:
        self._base_url = base_url

    def read_fix(self, timeout_seconds: float) -> LocationFix:
        sample = AndroidSensorBridgeClient(
            self._base_url, min(2.0, timeout_seconds)
        ).read_location()
        return LocationFix(
            latitude_deg=sample.latitude_deg,
            longitude_deg=sample.longitude_deg,
            horizontal_accuracy_m=sample.horizontal_accuracy_m,
            timestamp_ms=sample.timestamp_ms,
            age_ms=sample.age_ms,
            speed_mps=sample.speed_mps,
            bearing_deg=sample.bearing_deg,
            provider=sample.provider,
            permission_granted=sample.permission_granted,
            available=sample.available,
            altitude_m=sample.altitude_m,
            altitude_reference="ellipsoid" if sample.altitude_m is not None else "unknown",
        )
