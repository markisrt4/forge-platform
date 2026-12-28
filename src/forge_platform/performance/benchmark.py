"""! @brief Descriptive workload measurements. The caller chooses the work and its policy."""

import math
import os
import platform
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event
from typing import Literal

from .linux import LinuxPerformanceBackend
from .models import ALL_CATEGORIES, SCHEMA_VERSION, Category, PerformanceSnapshot
from .periodic import SamplingConfig, SamplingReport, _Recorder, _run


@dataclass(frozen=True)
class BenchmarkConfig:
    """! @brief Configure workload repetitions, warmups and sampling.
    """
    warmups: int = 0
    repetitions: int = 1
    units_per_run: float = 1.0
    interval_seconds: float = 0.1
    categories: tuple[Category, ...] = ("process", "tree")

    def __post_init__(self) -> None:
        """! @brief Validate configuration values.
        @param self Current configuration or measurement provider instance.
        """
        if self.warmups < 0 or self.repetitions < 1:
            raise ValueError("Expected nonnegative warmups and positive repetitions")
        if not math.isfinite(self.units_per_run) or self.units_per_run <= 0:
            raise ValueError("Work units must be finite and positive")
        if set(self.categories).difference(ALL_CATEGORIES):
            raise ValueError("Unknown performance category")
        SamplingConfig(self.interval_seconds)


@dataclass(frozen=True)
class Environment:
    """! @brief Describe the platform and runtime used for benchmarking.
    """
    system: str
    release: str
    machine: str
    python: str
    implementation: str
    logical_cpus: int | None
    effective_cpus: float | None
    memory_limit_bytes: int | None
    clock_resolution_seconds: float


@dataclass(frozen=True)
class Trial:
    """! @brief Report one workload execution and sampled resources.
    """
    elapsed_seconds: float
    units_per_second: float | None
    returncode: int | None
    resources: SamplingReport


@dataclass(frozen=True)
class BenchmarkReport:
    """! @brief Aggregate workload trials and environment metadata.
    """
    schema_version: int
    kind: Literal["callable", "subprocess"]
    name: str
    config: BenchmarkConfig
    environment: Environment
    trials: tuple[Trial, ...]
    elapsed_seconds: float
    units_per_second: float | None


def _environment(backend: LinuxPerformanceBackend) -> Environment:
    snapshot = backend.snapshot(categories=("cpu", "topology", "cgroup"))
    return Environment(
        platform.system(),
        platform.release(),
        platform.machine(),
        platform.python_version(),
        sys.implementation.name,
        os.cpu_count(),
        snapshot.cpu.effective_cpus,
        snapshot.cgroup.memory_limit_bytes if snapshot.cgroup else None,
        time.get_clock_info("monotonic").resolution,
    )


def _rate(units: float, seconds: float) -> float | None:
    if seconds <= 0:
        return None
    value = units / seconds
    return value if math.isfinite(value) else None


def benchmark(
    workload: Callable[[], object] | Sequence[str],
    config: BenchmarkConfig = BenchmarkConfig(),
    *,
    name: str | None = None,
    backend: LinuxPerformanceBackend | None = None,
    clock: Callable[[], int] = time.monotonic_ns,
) -> BenchmarkReport:
    """! @brief Run a callable in this process or explicit argv without a shell.
    @param workload Callable or explicit subprocess argument vector.
    @param config Sampling or benchmark configuration.
    @param name Descriptive name, or kernel sensor name for classification.
    @param backend Optional resource measurement provider.
    @param clock Monotonic clock returning nanoseconds.
    @return Benchmark report with trials and aggregate throughput.
    """
    provider = backend or LinuxPerformanceBackend()
    action: Callable[[], object] | None = None
    argv: tuple[str, ...] = ()
    if callable(workload):
        action = workload
        qualified_name = getattr(action, "__qualname__", None)
        label = name or (
            qualified_name
            if isinstance(qualified_name, str) and qualified_name
            else type(action).__name__
        )
    else:
        if isinstance(workload, str) or not workload:
            raise ValueError("Supply a nonempty argument vector")
        argv = tuple(workload)
        label = name or argv[0]
    environment = _environment(provider)
    for _ in range(config.warmups):
        if action is not None:
            action()
        else:
            subprocess.run(argv, stdout=subprocess.DEVNULL, check=True)

    trials: list[Trial] = []
    sampling = SamplingConfig(config.interval_seconds, None, 0)
    with ThreadPoolExecutor(max_workers=1) as worker:
        for _ in range(config.repetitions):
            stop = Event()
            child: subprocess.Popen[bytes] | None = None
            code: int | None = None
            start = clock() if action is None else 0
            if action is None:
                child = subprocess.Popen(argv, stdout=subprocess.DEVNULL)
            pid = child.pid if child else os.getpid()

            def capture(target_pid: int = pid) -> PerformanceSnapshot:
                return provider.snapshot(target_pid, categories=config.categories)

            recorder = _Recorder(0)
            try:
                if action is not None:
                    recorder.add(capture())
                future = worker.submit(
                    _run, recorder, capture, sampling, stop, time.monotonic_ns, None
                )
                if action is not None:
                    start = clock()
                    action()
                elif child is not None:
                    code = child.wait()
                seconds = (clock() - start) / 1_000_000_000
            finally:
                stop.set()
                if child is not None:
                    child.wait()
            future.result()
            if action is not None:
                final = capture()
                if recorder.previous and final.monotonic_ns > recorder.previous.monotonic_ns:
                    recorder.add(final)
            resources = recorder.report(False)
            rate = _rate(config.units_per_run, seconds) if not code else None
            trials.append(Trial(seconds, rate, code, resources))
    total = sum(run.elapsed_seconds for run in trials)
    throughput = (
        None
        if any(run.returncode for run in trials)
        else _rate(config.units_per_run * len(trials), total)
    )
    return BenchmarkReport(
        SCHEMA_VERSION,
        "callable" if action is not None else "subprocess",
        label,
        config,
        environment,
        tuple(trials),
        total,
        throughput,
    )
