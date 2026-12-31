"""! @brief Comparative orchestration using shared measurement primitives."""

import math
from dataclasses import dataclass, replace

from .adapters import AdapterResult, WorkloadAdapter, measure_adapter
from .conditions import Cooldown, capture_context
from .linux import LinuxPerformanceBackend
from .scheduling import schedule_trials


@dataclass(frozen=True)
class ComparativeReport:
    """! @brief Ordered evidence for one comparable workload group."""

    schema_version: int
    repetitions: int
    results: tuple[AdapterResult, ...]
    complete: bool


def compare_workloads(
    adapters: tuple[WorkloadAdapter, ...],
    *,
    repetitions: int = 5,
    interleaved: bool = True,
    cooldown_celsius: float | None = None,
    cooldown_seconds: float = 30,
    backend: LinuxPerformanceBackend | None = None,
) -> ComparativeReport:
    """! @brief Execute comparable variants without discarding rejected trials.
    @param adapters Prepared variants of the same workload.
    @param repetitions Number of scheduled trials per variant.
    @param interleaved Rotate variants between rounds.
    @param cooldown_celsius Optional maximum observed temperature.
    @param cooldown_seconds Shared wait budget.
    @param backend Optional resource measurement provider.
    @return Ordered trial evidence and completeness.
    """
    if not adapters or repetitions < 1:
        raise ValueError("Expected variants and positive repetitions")
    if not math.isfinite(cooldown_seconds) or cooldown_seconds < 0:
        raise ValueError("Invalid cooldown budget")
    if cooldown_celsius is not None and not math.isfinite(cooldown_celsius):
        raise ValueError("Invalid temperature threshold")
    first = adapters[0]
    if len({adapter.variant for adapter in adapters}) != len(adapters):
        raise ValueError("Duplicate variant")
    for adapter in adapters:
        if (
            adapter.workload != first.workload
            or adapter.unit != first.unit
            or adapter.config != first.config
            or adapter.requested_cpu != first.requested_cpu
            or callable(adapter.action) != callable(first.action)
        ):
            raise ValueError("Incompatible workload variants")
    provider = backend or LinuxPerformanceBackend()
    cooldown = Cooldown(cooldown_celsius, cooldown_seconds)
    results: list[AdapterResult] = []
    failed: set[int] = set()
    for index in schedule_trials(list(range(len(adapters))), repetitions, interleaved):
        if index in failed:
            continue
        adapter = adapters[index]
        reason = cooldown.wait(provider)
        if reason is not None:
            context = capture_context(provider)
            results.append(
                AdapterResult(
                    adapter.workload,
                    adapter.variant,
                    adapter.unit,
                    False,
                    context,
                    context,
                    None,
                    reason,
                    adapter.requested_cpu,
                )
            )
            continue
        result = measure_adapter(
            replace(adapter, config=replace(adapter.config, repetitions=1)),
            backend=provider,
        )
        results.append(result)
        if result.reason == "numerical_mismatch":
            failed.add(index)
    complete = len(results) == len(adapters) * repetitions and all(
        result.reason is None for result in results
    )
    return ComparativeReport(1, repetitions, tuple(results), complete)
