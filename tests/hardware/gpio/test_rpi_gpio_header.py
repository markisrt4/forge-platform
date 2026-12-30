# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from dataclasses import FrozenInstanceError

import pytest

from forge_platform.hardware.gpio import GpioPin, RpiGpioHeader


def test_complete_header_mapping() -> None:
    expected = [
        None,
        None,
        2,
        None,
        3,
        None,
        4,
        14,
        None,
        15,
        17,
        18,
        27,
        None,
        22,
        23,
        None,
        24,
        10,
        None,
        9,
        25,
        11,
        8,
        None,
        7,
        0,
        1,
        5,
        None,
        6,
        12,
        13,
        None,
        19,
        16,
        26,
        20,
        None,
        21,
    ]
    pins = RpiGpioHeader.all_pins()
    assert [pin.physical_pin for pin in pins] == list(range(1, 41))
    assert [pin.bcm for pin in pins] == expected
    assert sorted(pin.bcm for pin in pins if pin.bcm is not None) == list(range(28))
    assert len(RpiGpioHeader.all_gpio_pins()) == 28
    for pin in pins:
        assert RpiGpioHeader.by_physical_pin(pin.physical_pin) == pin
        assert RpiGpioHeader.is_gpio_pin(pin.physical_pin) == (pin.bcm is not None)
        if pin.bcm is not None:
            assert RpiGpioHeader.by_bcm(pin.bcm) == pin
            assert RpiGpioHeader.bcm_from_physical_pin(pin.physical_pin) == pin.bcm
            assert RpiGpioHeader.physical_pin_from_bcm(pin.bcm) == pin.physical_pin
        else:
            with pytest.raises(ValueError, match="is not a GPIO pin"):
                RpiGpioHeader.bcm_from_physical_pin(pin.physical_pin)


@pytest.mark.parametrize("number", [-1, 0, 41])
def test_invalid_physical_pin(number: int) -> None:
    with pytest.raises(ValueError, match="Invalid physical pin"):
        RpiGpioHeader.by_physical_pin(number)


@pytest.mark.parametrize("number", [-1, 28])
def test_invalid_bcm(number: int) -> None:
    with pytest.raises(ValueError, match="Invalid BCM GPIO"):
        RpiGpioHeader.by_bcm(number)


def test_pin_model() -> None:
    pin = GpioPin(27, 0, "GPIO0", "ID_SD")
    assert pin.is_gpio
    assert RpiGpioHeader.by_physical_pin(27) == pin
    assert not GpioPin(1, None, "3V3", "Power").is_gpio
    with pytest.raises(FrozenInstanceError):
        setattr(pin, "bcm", 1)
