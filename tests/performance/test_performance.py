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

    def test_capacity_and_nested_v2(self) -> None:
        self.write(self.proc / "self/cgroup", "0::/tenant/app")
        self.write(
            self.proc / "self/mountinfo",
            "1 2 0:4 /tenant /sys/fs/cgroup rw - cgroup2 cgroup rw",
        )
        base = self.sys / "fs/cgroup"
        self.write(base / "cpu.max", "150000 100000")
        self.write(base / "app/cpu.max", "40000 10000")
        self.write(base / "memory.max", "1000")
        self.write(base / "memory.current", "900")
        self.write(base / "app/memory.max", "max")
        self.write(base / "app/memory.current", "70")
        self.write(base / "app/memory.swap.max", "0")
        self.write(base / "app/cpuset.cpus.effective", "1-3")
        cpu = self.sys / "devices/system/cpu"
        self.write(cpu / "online", "0-2")
        self.write(cpu / "cpu1/topology/core_id", "0")
        self.write(cpu / "cpufreq/policy0/related_cpus", "0 1")
        self.write(cpu / "cpufreq/policy0/scaling_cur_freq", "800000")
        self.write(self.proc / "self/status", "Cpus_allowed_list:\t1-4")
        with (
            patch("os.sched_getaffinity", create=True, side_effect=PermissionError),
            patch("os.cpu_count", return_value=8),
        ):
            result = self.backend.snapshot()
        assert result.cgroup and result.topology
        self.assertEqual(result.cgroup.mode, "v2")
        self.assertEqual(result.cgroup.memory_limit_bytes, 1000)
        self.assertEqual(result.cgroup.memory_current_bytes, 70)
        self.assertEqual(result.cgroup.memory_headroom_bytes, 100)
        self.assertEqual(result.cgroup.swap_limit_bytes, 0)
        self.assertEqual(result.cpu.effective_cpus, 1.5)
        self.assertEqual(result.cpu.affinity, (1, 2, 3, 4))
        self.assertEqual(result.topology.cores[1].core_id, 0)
        self.assertEqual(result.topology.policies[0].cpus, (0, 1))
        self.assertEqual(result.topology.policies[0].current_khz, 800000)

    def test_legacy_and_hybrid(self) -> None:
        self.write(
            self.proc / "self/mountinfo",
            (
                "1 2 0:1 / /dev/cpuctl rw - cgroup none rw,cpu,cpuacct\n"
                "2 3 0:2 / /dev/memcg rw - cgroup none rw,memory\n"
                "3 4 0:3 / /sys/fs/cgroup rw - cgroup2 none rw\n"
            ),
        )
        legacy = "2:cpu,cpuacct:/a/b\n3:memory:/a\n"
        self.write(self.proc / "self/cgroup", legacy)
        self.write(self.root / "dev/cpuctl/a/cpu.cfs_quota_us", "5000")
        self.write(self.root / "dev/cpuctl/a/cpu.cfs_period_us", "10000")
        self.write(self.root / "dev/cpuctl/a/b/cpu.cfs_quota_us", "-1")
        self.write(self.root / "dev/memcg/a/memory.limit_in_bytes", "9223372036854771712")
        self.write(self.root / "dev/memcg/a/memory.memsw.limit_in_bytes", "4096")
        group = self.backend.snapshot().cgroup
        assert group
        self.assertEqual(group.mode, "v1")
        self.assertEqual(group.quota_cpus, 0.5)
        self.assertIsNone(group.memory_limit_bytes)
        self.assertIsNone(group.swap_limit_bytes)
        self.assertEqual(group.memsw_limit_bytes, 4096)
        self.write(self.proc / "self/cgroup", legacy + "0::/other")
        self.write(self.sys / "fs/cgroup/other/cpuset.cpus.effective", "2,4")
        hybrid = self.backend.snapshot().cgroup
        assert hybrid
        self.assertEqual(hybrid.mode, "hybrid")
        self.assertEqual(hybrid.cpuset, (2, 4))
        self.assertEqual(hybrid.quota_cpus, 0.5)

    def test_thermal_classification(self) -> None:
        zones = [
            ("cpu", -273000),
            ("bcl_vbat", 4000),
            ("gpu-hw-trip", 99000),
            ("ambient", 0),
            ("cpu", 40000),
        ]
        for i, (name, value) in enumerate(zones):
            zone = self.sys / f"class/thermal/thermal_zone{i}"
            self.write(zone / "type", name)
            self.write(zone / "temp", str(value))
        thermal = self.backend.thermal()
        self.assertEqual([(r.name, r.raw) for r in thermal.readings], zones)
        self.assertEqual([s.temperature_celsius for s in thermal.sensors], [0, 40])
        self.assertEqual(thermal.mean_celsius, 20)
        self.assertEqual(thermal.maximum_celsius, 40)

    def test_contention_and_selection(self) -> None:
        self.write(self.proc / "loadavg", "0 1.25 2 1/30 8")
        self.write(
            self.proc / "pressure/io",
            ("some avg10=0 avg60=1 avg300=2 total=9\nfull avg10=nan avg60=0 avg300=0 total=0\n"),
        )
        with patch.object(self.backend, "thermal", side_effect=AssertionError):
            sample = self.backend.snapshot(categories=("load", "psi"))
        assert sample.load
        self.assertEqual(sample.load.five, 1.25)
        self.assertEqual(len(sample.psi), 1)
        self.assertEqual(sample.psi[0].total_us, 9)
        self.assertIsNone(sample.cgroup)
        self.assertEqual(sample.cpu.reason, "Not sampled")

    def test_restricted_sources(self) -> None:
        with patch.object(Path, "read_text", side_effect=PermissionError):
            sample = self.backend.snapshot()
        self.assertIsNone(sample.load)
        self.assertEqual(sample.psi, ())
        assert sample.cgroup
        self.assertEqual(sample.cgroup.status, "unavailable")


if __name__ == "__main__":
    unittest.main()
