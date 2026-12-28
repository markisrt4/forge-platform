"""Application-configurable location acceptance policy."""

import math
from dataclasses import dataclass

from .contracts import LocationFix


@dataclass(frozen=True, slots=True)
class FixPolicy:
    max_age_ms: int = 10000
    max_accuracy_m: float = 50.0
    allowed_providers: frozenset[str] = frozenset({"gps"})

    def __post_init__(self) -> None:
        if self.max_age_ms < 0:
            raise ValueError("Maximum fix age must be nonnegative")
        if not math.isfinite(self.max_accuracy_m) or self.max_accuracy_m <= 0:
            raise ValueError("Maximum accuracy must be positive and finite")
        if not self.allowed_providers:
            raise ValueError("At least one provider must be allowed")


DEFAULT_FIX_POLICY = FixPolicy()


def validate_fix(fix: LocationFix, policy: FixPolicy = DEFAULT_FIX_POLICY) -> None:
    """Raise RuntimeError with a coordinate-free rejection reason."""
    if fix.permission_granted is not True:
        raise RuntimeError("Location permission not confirmed")
    if fix.available is not True:
        raise RuntimeError("Location provider unavailable")
    if fix.provider not in policy.allowed_providers:
        raise RuntimeError("Location provider not allowed")
    if not -90 <= fix.latitude_deg <= 90 or not -180 <= fix.longitude_deg <= 180:
        raise RuntimeError("Invalid location coordinates")
    if fix.timestamp_ms <= 0 or fix.age_ms < 0:
        raise RuntimeError("Invalid location timing")
    if fix.age_ms > policy.max_age_ms:
        raise RuntimeError("Location fix stale")
    accuracy = fix.horizontal_accuracy_m
    if accuracy is None or not math.isfinite(accuracy) or accuracy < 0:
        raise RuntimeError("Location accuracy unavailable or invalid")
    if accuracy > policy.max_accuracy_m:
        raise RuntimeError("Location fix inaccurate")
    if fix.altitude_m is not None and not math.isfinite(fix.altitude_m):
        raise RuntimeError("Invalid location altitude")
