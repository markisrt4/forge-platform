"""Regression cases derived from Termux probe output."""

import unittest
from unittest.mock import patch

from support.graphics import EGL, VULKAN

from forge_platform.probes import parse_egl, parse_vulkan, verify_graphics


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
