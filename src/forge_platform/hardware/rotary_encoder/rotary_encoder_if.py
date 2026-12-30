# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Generic rotary encoder contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable

RotationCallback = Callable[[int], None]
ButtonCallback = Callable[[], None]


class RotaryEncoderIf(ABC):
    """! @brief Interface for receiving rotary encoder events.

    Positive rotation values indicate clockwise movement.
    Negative rotation values indicate counterclockwise movement.
    """

    @property
    @abstractmethod
    def is_running(self) -> bool:
        """! @brief Return monitoring status.
        @param self Instance.
        @return True when monitoring is active.
        """

    @abstractmethod
    def start(
        self,
        rotated: RotationCallback,
        button_pressed: ButtonCallback | None = None,
        button_released: ButtonCallback | None = None,
    ) -> None:
        """! @brief Start monitoring encoder events.
        @param self Instance.
        @param rotated Signed rotation callback.
        @param button_pressed Optional press callback.
        @param button_released Optional release callback.
        """

    @abstractmethod
    def stop(self) -> None:
        """! @brief Stop monitoring encoder events.
        @param self Instance.
        """

    def poll(self) -> None:
        """! @brief Dispatch accumulated rotation events, if applicable.
        @param self Instance.
        """
        return None
