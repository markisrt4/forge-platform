"""! @brief Deadline-based sampling with streaming summaries independent of retention."""

import math
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from threading import Event
from typing import TypeVar

from .capacity import resource_bounds
from .models import SCHEMA_VERSION, PerformanceSnapshot
from .sampling import difference

Number = TypeVar("Number", int, float)


def _peak(previous: Number | None, value: Number | None) -> Number | None:
    if previous is None:
        return value
    return previous if value is None else max(previous, value)


@dataclass(frozen=True)
class SamplingConfig:
    """! @brief Configure sampling deadlines and retained history.
    """
    interval_seconds: float = 1.0
    count: int | None = 2
    history_limit: int = 100

    def __post_init__(self) -> None:
        """! @brief Validate configuration values.
        @param self Current configuration or measurement provider instance.
        """
        if not math.isfinite(self.interval_seconds) or not 1e-9 <= self.interval_seconds <= 86400:
            raise ValueError("Interval must be between one nanosecond and one day")
        if self.count is not None and self.count < 1:
            raise ValueError("Count must be positive")
        if self.history_limit < 0:
            raise ValueError("History limit must be nonnegative")


@dataclass(frozen=True)
class Utilization:
    """! @brief Report time-weighted utilization and observed duration.
    """
    average_percent: float | None
    peak_percent: float | None
    observed_seconds: float


class _Weighted:
    def __init__(self) -> None:
        self.area = 0.0
        self.seconds = 0.0
        self.peak: float | None = None

    def add(self, value: float | None, seconds: float) -> None:
        if value is not None:
            self.area += value * seconds
            self.seconds += seconds
            self.peak = _peak(self.peak, value)

    def report(self) -> Utilization:
        return Utilization(
            self.area / self.seconds if self.seconds else None, self.peak, self.seconds
        )


@dataclass(frozen=True)
class ResourcePeaks:
    """! @brief Retain sampled extrema independently of history.
    """
    process_rss_bytes: int | None = None
    process_threads: int | None = None
    tree_summed_rss_bytes: int | None = None
    tree_threads: int | None = None
    temperature_celsius: float | None = None
    minimum_available_bytes: int | None = None
    tree_processes: int | None = None
    load_one: float | None = None
    memory_pressure_avg10: float | None = None


@dataclass(frozen=True)
class SamplingReport:
    """! @brief Summarize periodic observations and partial tree intervals.
    """
    schema_version: int
    count: int
    elapsed_seconds: float
    cancelled: bool
    peaks: ResourcePeaks
    host_cpu: Utilization
    process_cpu: Utilization
    tree_cpu: Utilization
    history: tuple[PerformanceSnapshot, ...]
    partial_tree_intervals: int


class _Recorder:
    def __init__(self, limit: int) -> None:
        self.history: deque[PerformanceSnapshot] = deque(maxlen=limit)
        self.previous: PerformanceSnapshot | None = None
        self.count = 0
        self.elapsed = 0.0
        self.partial = 0
        self.host = _Weighted()
        self.process = _Weighted()
        self.tree = _Weighted()
        self.peaks = ResourcePeaks()

    def add(self, sample: PerformanceSnapshot) -> None:
        if self.previous is not None:
            delta = difference(self.previous, sample)
            seconds = delta.elapsed_seconds
            self.elapsed += seconds
            self.host.add(delta.cpu_busy_percent, seconds)
            self.process.add(delta.process_cpu_percent, seconds)
            if delta.tree:
                self.tree.add(delta.tree.cpu_percent, seconds)
                self.partial += int(delta.tree.partial)
            elif sample.tree or self.previous.tree:
                self.partial += 1
        peaks = self.peaks
        tree = sample.tree
        bounds = resource_bounds(sample)
        available = (peaks.minimum_available_bytes, bounds.available_bytes)
        self.peaks = ResourcePeaks(
            _peak(peaks.process_rss_bytes, sample.process.rss_bytes),
            _peak(peaks.process_threads, sample.process.threads),
            _peak(peaks.tree_summed_rss_bytes, tree.summed_rss_bytes if tree else None),
            _peak(peaks.tree_threads, tree.threads if tree else None),
            _peak(peaks.temperature_celsius, sample.thermal.maximum_celsius),
            min((v for v in available if v is not None), default=None),
            _peak(peaks.tree_processes, len(tree.members) if tree else None),
            _peak(peaks.load_one, sample.load.one if sample.load else None),
            _peak(peaks.memory_pressure_avg10, bounds.memory_pressure_avg10),
        )
        self.previous = sample
        self.history.append(sample)
        self.count += 1

    def report(self, cancelled: bool) -> SamplingReport:
        return SamplingReport(
            SCHEMA_VERSION,
            self.count,
            self.elapsed,
            cancelled,
            self.peaks,
            self.host.report(),
            self.process.report(),
            self.tree.report(),
            tuple(self.history),
            self.partial,
        )


def sample_periodically(
    capture: Callable[[], PerformanceSnapshot],
    config: SamplingConfig = SamplingConfig(),
    *,
    cancel: Event | None = None,
    clock: Callable[[], int] = time.monotonic_ns,
    wait: Callable[[float], bool] | None = None,
) -> SamplingReport:
    """! @brief Capture immediately, then at absolute deadlines. A true wait result cancels.
    @param capture Callable returning a resource snapshot.
    @param config Sampling or benchmark configuration.
    @param cancel Optional cancellation event.
    @param clock Monotonic clock returning nanoseconds.
    @param wait Waiting callback returning true on cancellation.
    @return Sampling summary with extrema and retained observations.
    """
    return _run(_Recorder(config.history_limit), capture, config, cancel, clock, wait)


def _run(
    recorder: _Recorder,
    capture: Callable[[], PerformanceSnapshot],
    config: SamplingConfig,
    cancel: Event | None,
    clock: Callable[[], int],
    wait: Callable[[float], bool] | None,
) -> SamplingReport:
    if config.count is None and cancel is None and wait is None:
        raise ValueError("Unbounded sampling requires cancellation")
    stop = cancel or Event()
    pause = wait or stop.wait
    period = int(config.interval_seconds * 1_000_000_000)
    deadline = clock() + (period if recorder.count else 0)
    while config.count is None or recorder.count < config.count:
        if stop.is_set():
            return recorder.report(True)
        remaining = deadline - clock()
        if remaining > 0:
            if pause(remaining / 1_000_000_000):
                return recorder.report(True)
            continue
        recorder.add(capture())
        deadline += period
        late = clock() - deadline
        if late > 0:
            deadline += ((late + period - 1) // period) * period
    return recorder.report(False)
