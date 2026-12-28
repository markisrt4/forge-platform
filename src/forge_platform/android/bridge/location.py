# SPDX-License-Identifier: MIT
"""Typed location snapshots from the Android companion REST protocol."""

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AndroidLocationSample:
    latitude_deg: float
    longitude_deg: float
    altitude_m: float | None
    speed_mps: float | None
    bearing_deg: float | None
    horizontal_accuracy_m: float | None
    timestamp_ms: int
    age_ms: int
    provider: str
    permission_granted: bool | None = None
    available: bool | None = None


def _number(payload: dict[str, object], name: str) -> float:
    value = payload.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeError(f"Invalid bridge field: {name}")
    try:
        result = float(value)
    except OverflowError as exc:
        raise RuntimeError(f"Invalid bridge field: {name}") from exc
    if not math.isfinite(result):
        raise RuntimeError(f"Invalid bridge field: {name}")
    return result


def _optional_number(payload: dict[str, object], name: str) -> float | None:
    return None if payload.get(name) is None else _number(payload, name)


def _integer(payload: dict[str, object], name: str) -> int:
    value = payload.get(name)
    if isinstance(value, bool) or not isinstance(value, int):
        raise RuntimeError(f"Invalid bridge field: {name}")
    return value


def _optional_bool(payload: dict[str, object], name: str) -> bool | None:
    value = payload.get(name)
    if value is None or isinstance(value, bool):
        return value
    raise RuntimeError(f"Invalid bridge field: {name}")


def decode_location(payload: dict[str, object]) -> AndroidLocationSample:
    """Decode the wire contract, leaving freshness and provider policy to callers."""
    if payload.get("ready") is not True:
        raise RuntimeError("Android sensor bridge location is not ready")
    latitude = _number(payload, "latitude")
    longitude = _number(payload, "longitude")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise RuntimeError("Android sensor bridge returned invalid coordinates")
    provider = payload.get("provider")
    return AndroidLocationSample(
        latitude_deg=latitude,
        longitude_deg=longitude,
        altitude_m=_optional_number(payload, "altitude_m"),
        speed_mps=_optional_number(payload, "speed_mps"),
        bearing_deg=_optional_number(payload, "bearing_deg"),
        horizontal_accuracy_m=_optional_number(payload, "horizontal_accuracy_m"),
        timestamp_ms=_integer(payload, "timestamp_ms"),
        age_ms=_integer(payload, "age_ms"),
        provider=provider if isinstance(provider, str) else "android",
        permission_granted=_optional_bool(payload, "permission_granted"),
        available=_optional_bool(payload, "available"),
    )
