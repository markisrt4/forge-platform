"""Snapshot reuse and invalidation."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forge_platform.snapshot import capture, load


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.inventory = {"tools": {}, "system": {"os": "linux"}}
        self.report = {"schema_version": 1, "egl": {}, "glx": {}, "vulkan": {}}

    def test_reuse_and_expiration(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch("forge_platform.snapshot.detect_graphics", return_value=self.inventory),
            patch("forge_platform.snapshot.verify_graphics", return_value=self.report) as probe,
        ):
            path = Path(root) / "snapshot.json"
            snapshot = capture()
            path.write_text(json.dumps(snapshot))
            self.assertEqual(load(path), snapshot)
            self.assertEqual(probe.call_count, 1)
            snapshot["captured_at"] -= 301
            path.write_text(json.dumps(snapshot))
            with self.assertRaisesRegex(ValueError, "expired"):
                load(path)

    def test_environment_mismatch(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch("forge_platform.snapshot.detect_graphics", return_value=self.inventory),
            patch("forge_platform.snapshot.verify_graphics", return_value=self.report),
        ):
            path = Path(root) / "snapshot.json"
            path.write_text(json.dumps(capture()))
            with patch.dict("os.environ", {"MESA_LOADER_DRIVER_OVERRIDE": "zink"}):
                with self.assertRaisesRegex(ValueError, "mismatch"):
                    load(path)

    def test_unknown_schema(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "snapshot.json"
            path.write_text('{"schema_version": 99}')
            with self.assertRaisesRegex(ValueError, "unsupported"):
                load(path)
