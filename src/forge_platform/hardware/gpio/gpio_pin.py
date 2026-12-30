# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Physical GPIO pin descriptions.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GpioPin:
    """! @brief Describes one physical pin on a Raspberry Pi GPIO header.
    """

    physical_pin: int
    bcm: int | None
    name: str
    function: str

    @property
    def is_gpio(self) -> bool:
        """! @brief Return whether this value identifies a GPIO pin.
        @param self Instance.
        @return True if the pin maps to a BCM GPIO number.
        """
        return self.bcm is not None
