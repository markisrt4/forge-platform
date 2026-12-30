"""Shared location contracts, with explicit units and altitude reference."""

from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True, slots=True)
class LocationFix:
    latitude_deg: float
    longitude_deg: float
    horizontal_accuracy_m: float | None
    timestamp_ms: int
    age_ms: int
    provider: str
    permission_granted: bool | None
    available: bool | None
    altitude_m: float | None = None
    altitude_reference: Literal["ellipsoid", "msl", "unknown"] = "unknown"
    speed_mps: float | None = None
    bearing_deg: float | None = None


class LocationProvider(Protocol):
    """Provider accepting the remaining acquisition timeout in seconds."""

    def read_fix(self, timeout_seconds: float) -> LocationFix: ...
