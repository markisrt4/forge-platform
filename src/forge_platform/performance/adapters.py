"""! @brief External workload identity and correctness contracts."""

from collections.abc import Callable
from dataclasses import dataclass

from .benchmark import BenchmarkConfig, BenchmarkReport, benchmark
from .conditions import BenchmarkContext, capture_context
from .linux import LinuxPerformanceBackend


@dataclass(frozen=True)
class WorkloadAdapter:
    """! @brief Library-owned workload and parity check.

    Each adapter represents one prepared workload variant. The check runs
    outside the measured interval and must not alter subsequent workload
    semantics. The caller owns preparation and cleanup.
    """

    workload: str
    variant: str
    unit: str
    config: BenchmarkConfig
    action: Callable[[], object] | tuple[str, ...]
    check: Callable[[], bool]

    def __post_init__(self) -> None:
        """! @brief Validate adapter identity and execution form.
        @param self Current adapter.
        """
        if not all(value.strip() for value in (self.workload, self.variant, self.unit)):
            raise ValueError("Workload, variant and unit must be nonempty")
        if not callable(self.check):
            raise ValueError("A parity check is required")
        if not callable(self.action) and (
            not isinstance(self.action, tuple)
            or not self.action
            or not all(isinstance(arg, str) for arg in self.action)
            or not self.action[0]
        ):
            raise ValueError("Expected callable or nonempty argument vector")


@dataclass(frozen=True)
class AdapterResult:
    """! @brief Execution evidence, including rejected measurements."""

    workload: str
    variant: str
    unit: str
    parity: bool
    before: BenchmarkContext
    after: BenchmarkContext
    measurement: BenchmarkReport | None
    reason: str | None


def measure_adapter(
    adapter: WorkloadAdapter,
    *,
    backend: LinuxPerformanceBackend | None = None,
) -> AdapterResult:
    """! @brief Measure a prepared adapter using the existing benchmark engine.
    @param adapter Library-owned workload and parity check.
    @param backend Optional resource measurement provider.
    @return Measurement and boundary evidence, including rejection reason.
    """
    provider = backend or LinuxPerformanceBackend()
    parity = adapter.check() is True
    before = capture_context(provider)
    measurement = (
        benchmark(adapter.action, adapter.config, name=adapter.variant, backend=provider)
        if parity
        else None
    )
    after = capture_context(provider)
    reason = None
    if not parity:
        reason = "numerical_mismatch"
    elif measurement is not None and any(trial.returncode for trial in measurement.trials):
        reason = "execution_failed"
    elif before.affinity is None or after.affinity is None:
        reason = "affinity_unavailable"
    elif before.affinity != after.affinity:
        reason = "affinity_changed"
    elif measurement is None or measurement.units_per_second is None:
        reason = "measurement_unavailable"
    return AdapterResult(
        adapter.workload, adapter.variant, adapter.unit, parity, before, after, measurement, reason
    )
