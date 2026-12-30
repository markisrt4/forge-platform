# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Public rotary encoder interfaces and lazy drivers."""

from importlib import import_module
from typing import Any

from forge_platform.hardware.rotary_encoder.rotary_encoder_if import (
    ButtonCallback,
    RotaryEncoderIf,
    RotationCallback,
)

__all__ = [
    "ButtonCallback",
    "GpioRotaryEncoder",
    "GpioRotaryEncoderPins",
    "RotaryEncoderIf",
    "RotationCallback",
    "SeesawRotaryEncoder",
]


def __getattr__(name: str) -> Any:
    """! @brief Load hardware-specific drivers only when requested.
    @param name Requested attribute.
    @return Requested driver or configuration class.
    """

    modules = {
        "GpioRotaryEncoder": ("forge_platform.hardware.rotary_encoder.gpio_rotary_encoder"),
        "GpioRotaryEncoderPins": ("forge_platform.hardware.rotary_encoder.gpio_rotary_encoder"),
        "SeesawRotaryEncoder": ("forge_platform.hardware.rotary_encoder.seesaw_rotary_encoder"),
    }
    module_name = modules.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    value = getattr(import_module(module_name), name)
    globals()[name] = value
    return value
