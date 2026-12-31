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
    max_retries: int = 0
    retries_used: int = 0


def compare_workloads(
    adapters: tuple[WorkloadAdapter, ...],
    *,
    repetitions: int = 5,
    interleaved: bool = True,
    cooldown_celsius: float | None = None,
    cooldown_seconds: float = 30,
    max_retries: int = 0,
    backend: LinuxPerformanceBackend | None = None,
) -> ComparativeReport:
    """! @brief Execute comparable variants without discarding rejected trials.
    @param adapters Prepared variants of the same workload.
    @param repetitions Number of scheduled trials per variant.
    @param interleaved Rotate variants between rounds.
    @param cooldown_celsius Optional maximum observed temperature.
    @param cooldown_seconds Shared wait budget.
    @param max_retries Maximum additional attempts across the entire comparison.
    @param backend Optional resource measurement provider.
    @return Ordered trial evidence and completeness.
    """
    if not adapters or repetitions < 1:
        raise ValueError("Expected variants and positive repetitions")
    if not math.isfinite(cooldown_seconds) or cooldown_seconds < 0:
        raise ValueError("Invalid cooldown budget")
    if cooldown_celsius is not None and not math.isfinite(cooldown_celsius):
        raise ValueError("Invalid temperature threshold")
    if not isinstance(max_retries, int) or isinstance(max_retries, bool) or max_retries < 0:
        raise ValueError("Invalid retry budget")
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
    schedule = schedule_trials(list(range(len(adapters))), repetitions, interleaved)
    retries_used = 0
    accepted = [0] * len(adapters)
    reference_affinity: tuple[int, ...] | None = None
    for index in schedule:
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
        if result.reason is None:
            if reference_affinity is None:
                reference_affinity = result.before.affinity
            elif result.before.affinity != reference_affinity:
                result = replace(result, reason="affinity_changed")
        results.append(result)
        if result.reason is None:
            accepted[index] += 1
        elif result.reason == "numerical_mismatch":
            failed.add(index)
        elif (
            result.reason
            in (
                "affinity_changed",
                "affinity_unavailable",
                "cpu_offline",
                "cpu_not_allowed",
                "no_online_allowed_cpu",
            )
            and retries_used < max_retries
        ):
            schedule.append(index)
            retries_used += 1
        else:
            failed.add(index)
    complete = not failed and all(count == repetitions for count in accepted)
    return ComparativeReport(2, repetitions, tuple(results), complete, max_retries, retries_used)
