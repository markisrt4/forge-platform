# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Target one explicitly configured Waydroid ADB device; no runtime sudo."""

import math
import re
from collections.abc import Callable

from .adb import shell, validate_serial

_GPS_HEADER = re.compile(r"(?m)^( +)gps provider( \[mock\])?:[ \t]*$")


class WaydroidGps:
    """! @brief Manage only tagged test providers on verified Waydroid guests."""

    def __init__(self, serial_source: Callable[[], str | None], tag: str) -> None:
        if not re.fullmatch(r"[a-zA-Z0-9_]+", tag) or tag == "other":
            raise ValueError("Invalid attribution tag")
        self._tag = tag
        self._serial_source = serial_source
        self._owned_serial: str | None = None

    def _mock_owner(self, serial: str) -> str | None:
        # Keep identity and dump in one ADB transport. The flag is only a
        # capability marker; no location readings from the dump are retained.
        output = shell(serial, "getprop ro.product.model; dumpsys location", timeout=2)
        model, _, dump = output.partition("\n")
        if "waydroid" not in model.casefold():
            raise RuntimeError("The configured Android device is not Waydroid")
        header = _GPS_HEADER.search(dump)
        if "Location Providers:" not in dump:
            raise RuntimeError("Cannot verify Waydroid GPS provider ownership")
        if header is None:
            return None
        if header[2] is None:
            return None
        # The Android location service dumps provider fields below its header.
        for line in dump[header.end() :].lstrip("\n").splitlines():
            if line.strip() and not line.startswith(header[1] + " "):
                break
            if line.strip() == f"extra attribution tags=[{self._tag}]":
                return self._tag
        return "other"

    def _command(self, serial: str, *arguments: str) -> None:
        shell(serial, "cmd", "location", "providers", *arguments, timeout=2)

    def send_location(self, latitude_deg: float, longitude_deg: float, accuracy_m: float) -> None:
        """! @brief Publish WGS84 degrees and accuracy in metres."""
        serial = self._serial_source()
        if serial is not None:
            validate_serial(serial)
        if not (-90 <= latitude_deg <= 90 and -180 <= longitude_deg <= 180):
            raise ValueError("Invalid coordinates")
        if not math.isfinite(accuracy_m) or accuracy_m < 0:
            raise ValueError("Invalid accuracy")
        if self._owned_serial is not None and self._owned_serial != serial:
            # A retired transport may be permanently offline. Never write to
            # the old endpoint without verifying the ownership marker.
            try:
                self.clear_location()
            except RuntimeError:
                self._owned_serial = None
        if serial is None:
            raise RuntimeError("Waydroid location sharing is not configured")
        owner = self._mock_owner(serial)
        if owner == "other":
            raise RuntimeError("Another application owns the Waydroid mock GPS provider")
        if owner is None:
            self._owned_serial = serial
            self._command(
                serial,
                "add-test-provider",
                "gps",
                "--requiresSatellite",
                "--accuracy",
                "1",
                "--extraAttributionTags",
                self._tag,
            )
            try:
                self._command(serial, "set-test-provider-enabled", "gps", "true")
            except RuntimeError:
                try:
                    self.clear_location()
                except RuntimeError:
                    pass
                raise
        self._owned_serial = serial
        self._command(
            serial,
            "set-test-provider-location",
            "gps",
            "--location",
            f"{latitude_deg:.8f},{longitude_deg:.8f}",
            "--accuracy",
            str(float(accuracy_m)),
        )

    def clear_location(self) -> None:
        if (serial := self._owned_serial) is not None:
            self.clear_owned_provider(serial)
            self._owned_serial = None

    def clear_owned_provider(self, serial: str) -> None:
        """! @brief Retire a tagged provider after an unclean exit."""
        if self._mock_owner(serial) == self._tag:
            self._command(serial, "remove-test-provider", "gps")
