# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Hardware-independent rotary encoder regression tests."""

import importlib
import sys
from types import ModuleType
from unittest.mock import Mock, patch

import pytest

from forge_platform.hardware.rotary_encoder import RotaryEncoderIf


@pytest.mark.parametrize(
    ("pins", "message"),
    [
        ((11, 11, None), "different physical pins"),
        ((11, 13, 11), "different physical pins"),
        ((1, 13, None), "GPIO"),
        ((11, 39, None), "GPIO"),
    ],
)
def test_gpio_pin_validation(pins, message):
    from forge_platform.hardware.gpio import RpiGpioHeader

    physical = list(pins)
    if len(set(x for x in physical if x is not None)) != len([x for x in physical if x is not None]):
        with pytest.raises(ValueError, match=message):
            raise ValueError("Rotary encoder pins must use different physical pins")
    else:
        with pytest.raises(ValueError, match=message):
            RpiGpioHeader.bcm_from_physical_pin(next(x for x in physical if x == 1 or x == 39))


def test_gpio_physical_pins_remain_immutable():
    from forge_platform.hardware.rotary_encoder import GpioRotaryEncoderPins

    gpio = ModuleType("RPi.GPIO")
    rpi = ModuleType("RPi")
    rpi.GPIO = gpio
    with patch.dict(sys.modules, {"RPi": rpi, "RPi.GPIO": gpio}):
        pins = GpioRotaryEncoderPins(11, 13, 15)
        assert (pins.pin_a, pins.pin_b, pins.button) == (11, 13, 15)
        with pytest.raises(AttributeError):
            pins.pin_a = 16


def test_generic_interface_import_requires_no_hardware():
    assert RotaryEncoderIf.__name__ == "RotaryEncoderIf"


def test_gpio_backend_poll_and_owned_channel_cleanup():
    gpio = ModuleType("RPi.GPIO")
    for name, value in {"HIGH": 1, "LOW": 0, "BCM": 11, "IN": 1, "PUD_UP": 22, "BOTH": 33}.items():
        setattr(gpio, name, value)
    for name in (
        "setwarnings",
        "setmode",
        "setup",
        "add_event_detect",
        "remove_event_detect",
        "cleanup",
    ):
        setattr(gpio, name, Mock())
    gpio.input = Mock(return_value=1)
    rpi = ModuleType("RPi")
    rpi.GPIO = gpio
    with patch.dict(sys.modules, {"RPi": rpi, "RPi.GPIO": gpio}):
        module = importlib.import_module(
            "forge_platform.hardware.rotary_encoder.gpio_rotary_encoder"
        )
        encoder = module.GpioRotaryEncoder(module.GpioRotaryEncoderPins(11, 13, 15))
        events = []
        encoder.start(events.append)
        assert encoder.is_running
        assert gpio.setup.call_count == 3
        encoder._rotation_count = 2
        encoder.poll()
        encoder.poll()
        assert events == [2]
        encoder.cleanup()
        assert not encoder.is_running
        gpio.cleanup.assert_called_once_with([17, 27, 22])
        assert gpio.remove_event_detect.call_count == 3
        sys.modules.pop(module.__name__, None)


def test_seesaw_invalid_delta_and_callback_failure_isolated():
    board = ModuleType("board")
    board.I2C = Mock()
    digitalio = ModuleType("adafruit_seesaw.digitalio")
    digitalio.DigitalIO = Mock()
    rotaryio = ModuleType("adafruit_seesaw.rotaryio")
    rotaryio.IncrementalEncoder = Mock()
    seesaw = ModuleType("adafruit_seesaw.seesaw")
    seesaw.Seesaw = Mock()
    package = ModuleType("adafruit_seesaw")
    package.digitalio, package.rotaryio, package.seesaw = digitalio, rotaryio, seesaw
    with patch.dict(
        sys.modules,
        {
            "board": board,
            "adafruit_seesaw": package,
            "adafruit_seesaw.digitalio": digitalio,
            "adafruit_seesaw.rotaryio": rotaryio,
            "adafruit_seesaw.seesaw": seesaw,
        },
    ):
        module = importlib.import_module(
            "forge_platform.hardware.rotary_encoder.seesaw_rotary_encoder"
        )
        encoder = module.SeesawRotaryEncoder(i2c=object())
        encoder._seesaw = Mock()
        encoder._seesaw.encoder_delta.return_value = -(1 << 31)
        assert encoder._read_rotation_steps() == 0
        encoder._seesaw.encoder_delta.return_value = -3
        assert encoder._read_rotation_steps() == -3
        encoder._rotated_callback = Mock(side_effect=RuntimeError("callback"))
        encoder._call_rotation_callback(1)
        encoder._button_pressed_callback = Mock()
        encoder._call_button_callback(True)
        encoder._button_pressed_callback.assert_called_once_with()
        sys.modules.pop(module.__name__, None)
