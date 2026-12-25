"""Regression cases derived from Termux probe output."""

import unittest
from unittest.mock import patch

from forge_platform.probes import parse_egl, parse_vulkan, verify_graphics

EGL = """GBM platform:
eglinfo: eglInitialize failed
Surfaceless platform:
EGL API version: 1.5
OpenGL core profile renderer: llvmpipe (LLVM 21.1.8, 128 bits)
OpenGL core profile version: 4.6 (Core Profile) Mesa 26.3.1
Device platform:
Device #0:
Platform Device platform:
EGL API version: 1.5
OpenGL core profile renderer: zink Vulkan 1.4(Adreno (TM) 840 (MESA_TURNIP))
OpenGL core profile version: 4.6 (Core Profile) Mesa 26.3.1
OpenGL ES profile version: OpenGL ES 3.2 Mesa 26.3.1
"""
VULKAN = """Vulkan Instance Version: 1.4.370
GPU0:
 apiVersion = 1.4.363
 deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU
 deviceName = Adreno (TM) 840
 driverID = DRIVER_ID_MESA_TURNIP
GPU1:
 deviceType = PHYSICAL_DEVICE_TYPE_CPU
 deviceName = llvmpipe
"""


class ProbeTests(unittest.TestCase):
    def test_egl_multiple_paths(self):
        records = parse_egl(EGL)
        self.assertEqual(records[0]["status"], "failed")
        self.assertEqual(records[1]["contexts"]["core"]["renderer_class"], "software")
        self.assertEqual(records[-1]["contexts"]["core"]["renderer_class"], "hardware")

    def test_vulkan_devices(self):
        devices = parse_vulkan(VULKAN)["devices"]
        self.assertEqual([d["renderer_class"] for d in devices], ["hardware", "software"])

    def test_partial_success_and_no_display(self):
        with (
            patch(
                "forge_platform.probes.run_probe",
                side_effect=[
                    ({"status": "failed", "exit_code": 3}, EGL),
                    ({"status": "available", "exit_code": 0}, VULKAN),
                ],
            ),
            patch.dict("os.environ", {}, clear=True),
        ):
            report = verify_graphics()
        self.assertEqual(report["egl"]["status"], "partial")
        self.assertEqual(report["glx"]["reason"], "no_x11_display")
        self.assertEqual(report["qualification"], "not_tested")
