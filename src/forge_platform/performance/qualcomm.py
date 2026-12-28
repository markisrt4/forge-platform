"""! @brief Qualcomm thermal-zone exceptions kept separate from generic collection."""

import re

from .models import ThermalReading


def classify(zone: str, name: str | None, raw: int) -> ThermalReading:
    """! @brief Classify raw thermal readings.
    @param zone Kernel thermal zone identifier.
    @param name Descriptive name, or kernel sensor name for classification.
    @param raw Raw sensor value.
    @return Classified thermal reading.
    """
    label = (name or "").lower().replace("_", "-")
    if raw == -273000:
        return ThermalReading(zone, name, raw, "sentinel")
    if re.search(r"(?:^|-)bcl(?:[0-9]*)(?:-|$)", label):
        return ThermalReading(zone, name, raw, "bcl")
    if re.search(r"(?:hw|hardware)-?trip", label):
        return ThermalReading(zone, name, raw, "hardware_trip")
    return ThermalReading(zone, name, raw, "temperature")
