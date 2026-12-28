"""Provider-independent device location services."""

from .acquisition import acquire_location
from .contracts import LocationFix, LocationProvider
from .validation import FixPolicy, validate_fix

__all__ = ["FixPolicy", "LocationFix", "LocationProvider", "acquire_location", "validate_fix"]
