"""Synthetic procfs, virtual time and isolated workload regressions."""

import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from threading import Event
from unittest.mock import patch

from forge_platform.performance import (
    BenchmarkConfig,
    LinuxPerformanceBackend,
    PerformanceSnapshot,
    SamplingConfig,
    benchmark,
    difference,
    sample_periodically,
)
from forge_platform.performance.__main__ import main


class WorkloadTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.now = 0
        self.backend = LinuxPerformanceBackend(self.root, self.root, clock=lambda: self.now)

    def member(self, pid: int, parent: int, start: int, ticks: int, read: int) -> None:
        path = self.root / str(pid)
        path.mkdir(exist_ok=True)
        fields = ["S"] + ["0"] * 21
        fields[1], fields[11], fields[19] = str(parent), str(ticks), str(start)
        fields[17], fields[21] = "2", "3"
        (path / "stat").write_text(f"{pid} (a ) b) " + " ".join(fields))
        (path / "status").write_text("VmHWM: 16 kB")
        (path / "io").write_text(f"read_bytes: {read}\nwrite_bytes: 0")

    def tree(self) -> PerformanceSnapshot:
        self.now += 1_000_000_000
        return self.backend.snapshot(10, categories=("tree",))

    def test_bounds_survive_zero_history(self) -> None:
        from forge_platform.performance import resource_bounds
        from forge_platform.performance.models import CgroupSnapshot, CpuCore, CpuTopology

        sample = self.tree()
        cores = tuple(CpuCore(i, 0, i // 2, None, None) for i in range(4))
        sample = replace(
            sample,
            topology=CpuTopology(None, None, (0, 1, 2, 3), cores, ()),
            cpu=replace(sample.cpu, affinity=(1, 2)),
            cgroup=CgroupSnapshot("partial", cpuset=(2, 3), memory_headroom_bytes=100),
            memory=replace(sample.memory, available_bytes=500),
        )
        self.assertEqual(resource_bounds(sample).physical_cores, 1)
        report = sample_periodically(lambda: sample, SamplingConfig(count=1, history_limit=0))
        self.assertEqual(report.history, ())
        self.assertEqual(report.peaks.minimum_available_bytes, 100)

    def test_snapshot_reuses_tree_root(self) -> None:
        self.member(10, 1, 1, 50, 50)
        self.member(11, 10, 2, 10, 10)
        with patch.object(self.backend, "process", wraps=self.backend.process) as read:
            sample = self.backend.snapshot(10, categories=("process", "tree"))
        assert sample.tree
        self.assertIs(sample.process, sample.tree.members[0].process)
        self.assertEqual(read.call_count, 2)

    def test_tree_churn_and_reset(self) -> None:
        self.member(10, 1, 1, 50, 50)
        self.member(11, 10, 2, 10, 10)
        self.member(12, 11, 3, 20, 20)
        self.member(13, 1, 4, 100, 100)
        before = self.tree()
        assert before.tree
        self.assertEqual(before.tree.threads, 6)
        self.assertEqual(before.tree.summed_peak_rss_bytes, 3 * 16384)
        self.assertEqual(before.tree.read_bytes, 80)
        self.member(11, 10, 5, 500, 500)
        (self.root / "12/stat").unlink()
        self.member(10, 1, 1, 50, 60)
        after = self.tree()
        delta = difference(before, after).tree
        assert delta
        self.assertEqual((delta.matched, delta.disappeared, delta.appeared), (1, 2, 1))
        self.assertEqual(delta.read_bytes, 10)
        self.assertEqual(delta.cpu_percent, 0)
        self.assertTrue(delta.partial)
        self.member(10, 1, 1, 1, 1)
        self.member(11, 10, 5, 1, 1)
        reset = difference(after, self.tree()).tree
        assert reset
        self.assertIsNone(reset.cpu_percent)
        self.assertIsNone(reset.read_bytes)
        self.member(10, 1, 9, 1000, 1000)
        self.assertIsNone(difference(after, self.tree()).tree)

    def test_missing_io_and_invisible_root(self) -> None:
        self.assertEqual(self.backend.process_tree(10).status, "unavailable")
        self.member(10, 1, 1, 0, 0)
        (self.root / "10/io").unlink()
        tree = self.backend.process_tree(10)
        self.assertEqual(tree.status, "partial")
        self.assertIsNone(tree.read_bytes)
        self.assertEqual(tree.cpu_seconds, 0)

    def test_deadlines_weighting_and_eviction(self) -> None:
        base = self.backend.snapshot(categories=())
        times: list[int] = []

        def capture() -> PerformanceSnapshot:
            times.append(self.now)
            index = len(times) - 1
            sample = replace(
                base,
                monotonic_ns=self.now,
                process=replace(
                    base.process,
                    start_ticks=1,
                    rss_bytes=100 - index,
                    cpu_seconds=(0.0, 1.0, 1.0, None)[index],
                ),
            )
            self.now += 1_500_000_000 if index == 1 else 100_000_000
            return sample

        def wait(seconds: float) -> bool:
            self.now += round(seconds * 1_000_000_000)
            return False

        report = sample_periodically(
            capture, SamplingConfig(1, 4, 1), clock=lambda: self.now, wait=wait
        )
        self.assertEqual(times, [0, 10**9, 3 * 10**9, 4 * 10**9])
        self.assertEqual(len(report.history), 1)
        self.assertEqual(report.peaks.process_rss_bytes, 100)
        self.assertEqual(report.process_cpu.observed_seconds, 3)
        self.assertEqual(report.process_cpu.average_percent, 100 / 3)
        self.assertIsNone(report.host_cpu.average_percent)

    def test_cancel_and_empty_history(self) -> None:
        stop = Event()
        stop.set()
        report = sample_periodically(self.tree, SamplingConfig(1, None, 0), cancel=stop)
        self.assertTrue(report.cancelled)
        self.assertEqual(report.count, 0)
        report = sample_periodically(self.tree, SamplingConfig(1, None, 0), wait=lambda _: True)
        self.assertTrue(report.cancelled)
        self.assertEqual(report.count, 1)
        self.assertEqual(report.history, ())

    def test_callable_warmups_and_rates(self) -> None:
        calls: list[int] = []
        ticks = iter([0, 10**9, 10**9, 4 * 10**9])
        report = benchmark(
            lambda: calls.append(1),
            BenchmarkConfig(1, 2, 10, 60, ()),
            backend=self.backend,
            clock=lambda: next(ticks),
        )
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(report.trials), 2)
        self.assertEqual(report.units_per_second, 5)
        self.assertIsNone(report.trials[0].resources.peaks.process_rss_bytes)

    def test_subprocess_failure_and_json(self) -> None:
        with (
            patch("subprocess.Popen") as spawn,
            patch("sys.argv", ["performance", "benchmark", "--json", "--", "tool", "-v"]),
            patch("sys.stdout", new_callable=io.StringIO) as output,
            patch(
                "forge_platform.performance.__main__.LinuxPerformanceBackend",
                return_value=self.backend,
            ),
        ):
            spawn.return_value.pid = 10
            spawn.return_value.wait.return_value = 7
            self.assertEqual(main(), 1)
            payload = json.loads(output.getvalue())
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(payload["benchmark"]["trials"][0]["returncode"], 7)
            self.assertIsNone(payload["benchmark"]["units_per_second"])
            self.assertEqual(spawn.call_args.args[0], ("tool", "-v"))

    def test_invalid_configuration(self) -> None:
        with self.assertRaises(ValueError):
            SamplingConfig(float("nan"))
        with self.assertRaises(ValueError):
            BenchmarkConfig(repetitions=0)
        with self.assertRaises(ValueError):
            benchmark("echo hello")
