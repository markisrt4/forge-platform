# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Pushbutton event callback interface.
"""

from abc import ABC, abstractmethod


class PushButtonCallbackIf(ABC):
    """! @brief Receives physical pushbutton state-change events.
    """

    @abstractmethod
    def pressed(self) -> None:
        """! @brief Handle a transition to the pressed state.
        @param self Instance.
        """

    @abstractmethod
    def released(self) -> None:
        """! @brief Handle a transition to the released state.
        @param self Instance.
        """
