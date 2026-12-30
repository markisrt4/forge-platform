# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Raspberry Pi GPIO pushbutton implementation.
"""

from __future__ import annotations

from threading import Lock

from gpiozero import Button

from forge_platform.hardware.buttons.push_button_callback_if import PushButtonCallbackIf
from forge_platform.hardware.buttons.push_button_if import PushButtonIf
from forge_platform.hardware.buttons.push_button_state import PushButtonState
from forge_platform.hardware.gpio.gpio_pin import GpioPin


class RpiGpioPushButton(PushButtonIf):
    """! @brief Pushbutton connected to a Raspberry Pi GPIO input.


    The supplied GpioPin describes both the physical header position and
    corresponding BCM GPIO number.

    In the typical active-low configuration, one switch terminal is
    connected to the GPIO pin and the other terminal is connected to
    ground. The Raspberry Pi's internal pull-up resistor is then used.
    """

    def __init__(
        self,
        gpio_pin: GpioPin,
        callback: PushButtonCallbackIf | None = None,
        *,
        active_low: bool = True,
        debounce_seconds: float = 0.05,
    ) -> None:
        """! @brief Initialize the GPIO pushbutton.
        @param self Instance.
        @param gpio_pin Raspberry Pi GPIO header pin description.
        @param callback Optional receiver for pressed and released events.
        @param active_low True when pressing connects GPIO to ground.
        @param debounce_seconds Time during which repeated transitions are ignored.
        @throws ValueError If the pin is not GPIO-capable or debounce is negative.
        """
        if not gpio_pin.is_gpio:
            raise ValueError(
                f"Physical pin {gpio_pin.physical_pin} ({gpio_pin.name}) is not a GPIO pin"
            )

        if debounce_seconds < 0:
            raise ValueError("debounce_seconds must be non-negative")

        self._gpio_pin = gpio_pin
        self._callback = callback
        self._active_low = active_low
        self._debounce_seconds = debounce_seconds

        self._button: Button | None = None
        self._lock = Lock()

    @property
    def gpio_pin(self) -> GpioPin:
        """! @brief Return the GPIO pin used by this pushbutton.
        @param self Instance.
        @return GPIO pin description.
        """
        return self._gpio_pin

    def start(self) -> None:
        """! @brief Configure the GPIO input and begin monitoring button events.
        @param self Instance.
        """
        with self._lock:
            if self._button is not None:
                return

            bcm_pin = self._gpio_pin.bcm

            if bcm_pin is None:
                # Protected by constructor validation, but keeps type checking
                # and future modifications honest.
                raise RuntimeError(f"Pin {self._gpio_pin.physical_pin} has no BCM mapping")

            self._button = Button(
                pin=bcm_pin,
                pull_up=self._active_low,
                bounce_time=self._debounce_seconds,
            )

            self._button.when_pressed = self._handle_pressed
            self._button.when_released = self._handle_released

    def stop(self) -> None:
        """! @brief Stop monitoring and release the GPIO resource.
        @param self Instance.
        """
        with self._lock:
            button = self._button
            self._button = None

        if button is None:
            return

        button.when_pressed = None
        button.when_released = None
        button.close()

    def get_state(self) -> PushButtonState:
        """! @brief Return the current physical state of the pushbutton.
        @param self Instance.
        @return Current pressed or released state.
        @throws RuntimeError If monitoring has not been started.
        """
        with self._lock:
            button = self._button

        if button is None:
            raise RuntimeError("Pushbutton has not been started")

        if button.is_pressed:
            return PushButtonState.PRESSED

        return PushButtonState.RELEASED

    def set_callback(
        self,
        callback: PushButtonCallbackIf | None,
    ) -> None:
        """! @brief Set or clear the callback receiver.
        @param self Instance.
        @param callback Optional event receiver.
        """
        with self._lock:
            self._callback = callback

    def _handle_pressed(self) -> None:
        """! @brief Forward a pressed event to the configured callback.
        @param self Instance.
        """
        with self._lock:
            callback = self._callback

        if callback is not None:
            callback.pressed()

    def _handle_released(self) -> None:
        """! @brief Forward a released event to the configured callback.
        @param self Instance.
        """
        with self._lock:
            callback = self._callback

        if callback is not None:
            callback.released()

    def __enter__(self) -> RpiGpioPushButton:
        """! @brief Start monitoring when entering a context.
        @param self Instance.
        @return This pushbutton.
        """
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        """! @brief Stop monitoring when leaving a context.
        @param self Instance.
        @param _ Context exit arguments.
        """
        self.stop()
