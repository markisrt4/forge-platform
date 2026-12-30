# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Pushbutton state definitions.
"""

from enum import Enum, auto


class PushButtonState(Enum):
    """! @brief Physical state of a pushbutton.
    """

    RELEASED = auto()
    PRESSED = auto()
