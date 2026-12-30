"""Profile selection must never silently fall back to software."""

import unittest

from support.graphics import EGL, VULKAN

from forge_platform.probes import parse_egl, parse_vulkan
from forge_platform.profiles import select_profile


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "egl": {"platforms": parse_egl(EGL)},
            "vulkan": {"status": "available", **parse_vulkan(VULKAN)},
        }

    def test_hardware(self):
        result = select_profile(self.report, "hardware", "opengl", "4.3")
        self.assertEqual(result["selected"]["renderer_class"], "hardware")
        self.assertEqual(result["environment"], {})

    def test_software_explicit(self):
        result = select_profile(self.report, "software")
        self.assertEqual(result["selected"]["renderer_class"], "software")

    def test_no_silent_fallback(self):
        self.report["egl"]["platforms"] = self.report["egl"]["platforms"][:2]
        self.assertIsNone(select_profile(self.report)["selected"])
        self.assertIsNotNone(select_profile(self.report, allow_software=True)["selected"])

    def test_version_requirement(self):
        self.assertIsNone(select_profile(self.report, minimum="4.7")["selected"])

    def test_vulkan_evidence(self):
        result = select_profile(self.report, "hardware", "vulkan", "1.4")
        self.assertEqual(result["selected"]["evidence"], "device_enumerated")
        self.assertIsNone(select_profile(self.report, "headless", "vulkan")["selected"])

    def test_diagnostic_no_selection(self):
        result = select_profile(self.report, "diagnostic")
        self.assertIsNone(result["selected"])
        self.assertEqual(len(result["candidates"]), 2)
