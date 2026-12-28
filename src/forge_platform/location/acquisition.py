"""Retry location acquisition within a cooperative time budget."""

import math
import time

from .contracts import LocationFix, LocationProvider
from .validation import DEFAULT_FIX_POLICY, FixPolicy, validate_fix


def acquire_location(
    provider: LocationProvider,
    policy: FixPolicy = DEFAULT_FIX_POLICY,
    *,
    timeout_seconds: float = 5.0,
    poll_interval_s: float = 0.25,
) -> LocationFix:
    """Acquire a qualified fix; providers must honor their request budget."""
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("Acquisition timeout must be positive and finite")
    if not math.isfinite(poll_interval_s) or poll_interval_s <= 0:
        raise ValueError("Poll interval must be positive and finite")
    deadline = time.monotonic() + timeout_seconds
    last_error: RuntimeError | None = None
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            fix = provider.read_fix(remaining)
            validate_fix(fix, policy)
            if time.monotonic() <= deadline:
                return fix
            break
        except RuntimeError as exc:
            last_error = exc
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(poll_interval_s, remaining))
    raise RuntimeError("Location acquisition timed out") from last_error
