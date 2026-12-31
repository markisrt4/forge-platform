"""! @brief External workload identity and correctness contracts."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .._kernel import _read, cpu_list
from ..cpu.layout import observer_affinity
from .benchmark import BenchmarkConfig, BenchmarkReport, benchmark
from .conditions import BenchmarkContext, capture_context
from .linux import LinuxPerformanceBackend
from .placement import placement_rejection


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
    requested_cpu: int | None = None
    confirm_cpu: Callable[[], int | None] | None = None

    def __post_init__(self) -> None:
        """! @brief Validate adapter identity and execution form.
        @param self Current adapter.
        """
        if not all(value.strip() for value in (self.workload, self.variant, self.unit)):
            raise ValueError("Workload, variant and unit must be nonempty")
        if self.requested_cpu is not None and (
            self.requested_cpu < 0 or not callable(self.confirm_cpu)
        ):
            raise ValueError("Requested CPU requires workload placement confirmation")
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
    requested_cpu: int | None = None
    confirmed_cpu: int | None = None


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
    blocked = placement_rejection(
        adapter.requested_cpu,
        cpu_list(_read(Path("/sys/devices/system/cpu/online"))),
        observer_affinity(),
    )
    measurement = None
    execution_failed = False
    confirmed_cpu = None
    if parity and blocked is None:
        try:
            measurement = benchmark(
                adapter.action, adapter.config, name=adapter.variant, backend=provider
            )
            if adapter.confirm_cpu is not None:
                confirmed_cpu = adapter.confirm_cpu()
        except OSError:
            execution_failed = True
    after = capture_context(provider)
    reason = None
    if not parity:
        reason = "numerical_mismatch"
    elif blocked is not None:
        reason = blocked
    elif execution_failed or (
        measurement is not None and any(trial.returncode for trial in measurement.trials)
    ):
        reason = "execution_failed"
    elif adapter.requested_cpu is not None and confirmed_cpu != adapter.requested_cpu:
        reason = "placement_unconfirmed"
    elif before.affinity is None or after.affinity is None:
        reason = "affinity_unavailable"
    elif before.affinity != after.affinity:
        reason = "affinity_changed"
    elif measurement is None or measurement.units_per_second is None:
        reason = "measurement_unavailable"
    return AdapterResult(
        adapter.workload,
        adapter.variant,
        adapter.unit,
        parity,
        before,
        after,
        measurement,
        reason,
        adapter.requested_cpu,
        confirmed_cpu,
    )
