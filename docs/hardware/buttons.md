# GPIO pushbuttons

The physical pushbutton interface exposes pressed and released states and callbacks independently of application action mappings. The Raspberry Pi implementation uses gpiozero with the existing ORC pin mapping, active-low default and 0.05 second debounce.

Install the optional `rpi-gpio` extra on the target when using the GPIO driver. The target must also provide a compatible gpiozero pin backend and permissions. The generic interfaces do not require gpiozero.

Run the hardware-independent regression test:

```sh
.venv-quality/bin/python -m pytest tests/hardware/buttons/
```

On a suitably configured Raspberry Pi, connect a normally open switch between physical pin 11 (BCM 17) and ground, with power disconnected while wiring. Verify the pin is available and not assigned to another peripheral. Then run:

```sh
PYTHONPATH=src .venv-quality/bin/python tools/hardware/gpio_push_button_cli.py --pin 11
```

The diagnostic reports the initial state and subsequent press and release events. Ctrl-C releases the GPIO resource. Application mappings and shutdown behavior remain in OpenRoadCode.
