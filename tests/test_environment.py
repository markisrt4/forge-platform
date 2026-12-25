import os
import sys
import unittest
from unittest.mock import patch

from forge_platform.environment import plan_environment
from forge_platform.probes import run_probe


class EnvironmentTests(unittest.TestCase):
    def selection(self):
        return {
            "api": "opengl",
            "minimum": "4.3",
            "selected": {"backend": "egl", "renderer": "zink Adreno"},
        }

    def test_plan_does_not_mutate(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                plan_environment(self.selection())["settings"],
                {"MESA_LOADER_DRIVER_OVERRIDE": "zink"},
            )
            self.assertNotIn("MESA_LOADER_DRIVER_OVERRIDE", os.environ)

    def test_conflict(self):
        with patch.dict(os.environ, {"MESA_LOADER_DRIVER_OVERRIDE": "other"}):
            self.assertEqual(plan_environment(self.selection(), True)["status"], "conflict")

    def test_output_limit(self):
        report, output = run_probe(sys.executable, ["-c", "print('x'*2000000)"])
        self.assertEqual(report["reason"], "output_limit")
        self.assertEqual(output, "")

    def test_timeout(self):
        report, _ = run_probe(sys.executable, ["-c", "import time; time.sleep(5)"], timeout=0.1)
        self.assertEqual(report["reason"], "timeout")
