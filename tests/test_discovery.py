"""Deterministic inventory tests."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forge_platform.graphics import detect_graphics
from forge_platform.system import detect_system


class DiscoveryTests(unittest.TestCase):
    def test_missing_devices_are_not_acceleration_claims(self):
        with tempfile.TemporaryDirectory() as root:
            report = detect_graphics(Path(root) / "drm", Path(root) / "dev")
        self.assertEqual(report["devices"], [])
        self.assertEqual(report["acceleration"], {"status": "unverified"})
        self.assertEqual(report["qualification"], "not_tested")

    def test_multiple_cards_and_connector_exclusion(self):
        with tempfile.TemporaryDirectory() as root:
            drm = Path(root) / "drm"
            for name in ("card0", "card1", "card0-HDMI-A-1"):
                (drm / name / "device").mkdir(parents=True)
            (drm / "card0/device/vendor").write_text("0x8086")
            report = detect_graphics(drm, Path(root) / "dev")
        self.assertEqual(len(report["devices"]), 2)
        self.assertEqual(report["devices"][0]["vendor_id"], "0x8086")

    def test_termux_detection(self):
        with patch.dict("os.environ", {"PREFIX": "/data/data/com.termux/files/usr"}):
            self.assertEqual(detect_system()["distribution"], "termux")
