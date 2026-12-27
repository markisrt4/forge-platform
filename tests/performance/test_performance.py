"""Deterministic performance contract tests with synthetic procfs/sysfs trees."""

import os
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import patch

from forge_platform.performance import LinuxPerformanceBackend, difference


class PerformanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.proc = self.root / "proc"
        self.sys = self.root / "sys"
        self.backend = LinuxPerformanceBackend(self.proc, self.sys)

    def write(self, path: Path, value: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")

    def stat(self, *, user: int = 12, system: int = 3, start: int = 456) -> None:
        fields = ["S"] + ["0"] * 21
        fields[11] = str(user)
        fields[12] = str(system)
        fields[17] = "4"
        fields[19] = str(start)
        fields[21] = "8"
        self.write(self.proc / "42/stat", "42 (name with ) parens) " + " ".join(fields))

    def test_cpu_counters_exclude_guest(self) -> None:
        self.write(self.proc / "stat", "cpu 100 10 30 200 20 5 4 1 40 5\n")
        observed = self.backend.cpu()
        self.assertEqual(observed.total_ticks, 370)
        self.assertEqual(observed.idle_ticks, 220)

    def test_memory_and_zero_swap(self) -> None:
        self.write(
            self.proc / "meminfo",
            "MemTotal: 2048 kB\nMemAvailable: 512 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n",
        )
        observed = self.backend.memory()
        self.assertEqual(observed.status, "available")
        self.assertEqual(observed.available_bytes, 512 * 1024)
        self.assertEqual(observed.swap_total_bytes, 0)
        self.assertEqual(observed.swap_free_bytes, 0)

    def test_missing_and_malformed_counters(self) -> None:
        self.write(self.proc / "stat", "cpu broken 3 4 5\n")
        self.write(self.proc / "meminfo", "MemTotal: 12 kB\nMemAvailable: malformed kB\n")
        self.assertIsNone(self.backend.cpu().total_ticks)
        self.assertIsNone(self.backend.memory().available_bytes)
        self.assertEqual(self.backend.memory().status, "partial")
        self.assertEqual(self.backend.thermal().status, "unavailable")
        self.assertEqual(self.backend.process(42).status, "unavailable")

    def test_thermal_partial_and_millidegrees(self) -> None:
        root = self.sys / "class/thermal"
        self.write(root / "thermal_zone0/temp", "42750\n")
        self.write(root / "thermal_zone0/type", "cpu-thermal\n")
        self.write(root / "thermal_zone1/type", "not-readable\n")
        observed = self.backend.thermal()
        self.assertEqual(observed.status, "partial")
        self.assertEqual(observed.sensors[0].temperature_celsius, 42.75)
        self.assertEqual(observed.sensors[0].name, "cpu-thermal")

    @patch("forge_platform.performance.linux._sysconf", side_effect=[100, 4096])
    def test_process_stat_name_and_units(self, _sysconf: object) -> None:
        self.stat()
        self.write(self.proc / "42/status", "VmHWM: 80 kB\n")
        observed = self.backend.process(42)
        self.assertEqual(observed.status, "available")
        self.assertEqual(observed.cpu_seconds, 0.15)
        self.assertEqual(observed.rss_bytes, 32768)
        self.assertEqual(observed.peak_rss_bytes, 81920)
        self.assertEqual(observed.start_ticks, 456)
        self.assertEqual(observed.threads, 4)

    def test_snapshot_delta_and_pid_reuse(self) -> None:
        self.write(self.proc / "stat", "cpu 100 0 0 100\n")
        self.stat()
        before = self.backend.snapshot(42)
        after = replace(
            before,
            monotonic_ns=before.monotonic_ns + 1_000_000_000,
            cpu=replace(before.cpu, total_ticks=300, idle_ticks=125),
            process=replace(before.process, cpu_seconds=1.5, rss_bytes=200),
        )
        before = replace(before, process=replace(before.process, cpu_seconds=0.25, rss_bytes=100))
        delta = difference(before, after)
        self.assertEqual(delta.cpu_busy_percent, 75.0)
        self.assertEqual(delta.process_cpu_percent, 125.0)
        self.assertEqual(delta.process_rss_change_bytes, 100)
        reused = replace(after, process=replace(after.process, start_ticks=999))
        self.assertIsNone(difference(before, reused).process_cpu_percent)
        self.assertIsNone(difference(before, reused).process_rss_change_bytes)
        with self.assertRaises(ValueError):
            difference(before, before)

    def test_counter_reset_and_invalid_pid(self) -> None:
        self.write(self.proc / "stat", "cpu 100 0 0 100\n")
        before = self.backend.snapshot(42)
        after = replace(
            before,
            monotonic_ns=before.monotonic_ns + 1,
            cpu=replace(before.cpu, total_ticks=5, idle_ticks=1),
        )
        self.assertIsNone(difference(before, after).cpu_busy_percent)
        with self.assertRaises(ValueError):
            self.backend.process(0)

    def test_snapshot_contract_and_default_pid(self) -> None:
        snapshot = self.backend.snapshot()
        self.assertEqual(snapshot.process.pid, os.getpid())
        report = asdict(snapshot)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["backend"], "linux-procfs")
        self.assertGreaterEqual(report["collection_ns"], 0)


if __name__ == "__main__":
    unittest.main()
