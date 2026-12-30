# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Pushbutton hardware interface.
"""

from abc import ABC, abstractmethod

from forge_platform.hardware.buttons.push_button_callback_if import PushButtonCallbackIf
from forge_platform.hardware.buttons.push_button_state import PushButtonState


class PushButtonIf(ABC):
    """! @brief Interface for a physical pushbutton.
    """

    @abstractmethod
    def start(self) -> None:
        """! @brief Begin monitoring the pushbutton.
        @param self Instance.
        """

    @abstractmethod
    def stop(self) -> None:
        """! @brief Stop monitoring the pushbutton.
        @param self Instance.
        """

    @abstractmethod
    def get_state(self) -> PushButtonState:
        """! @brief Return the current pushbutton state.
        @param self Instance.
        @return Current pressed or released state.
        """

    @abstractmethod
    def set_callback(
        self,
        callback: PushButtonCallbackIf | None,
    ) -> None:
        """! @brief Set or clear the callback object.
        @param self Instance.
        @param callback Event receiver, or None to disable notifications.
        """
