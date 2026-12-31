"""Regression coverage for external comparative workloads."""

from dataclasses import replace
from unittest.mock import Mock, patch

import pytest

from forge_platform.performance.adapters import AdapterResult, WorkloadAdapter, measure_adapter
from forge_platform.performance.benchmark import BenchmarkConfig
from forge_platform.performance.comparative import compare_workloads
from forge_platform.performance.conditions import capture_context


def adapter(variant: str, parity: bool = True) -> WorkloadAdapter:
    return WorkloadAdapter("scan", variant, "items", BenchmarkConfig(), Mock(), lambda: parity)


def backend() -> Mock:
    provider = Mock()
    sample = provider.snapshot.return_value
    sample.cpu.affinity = (0,)
    sample.topology = None
    sample.monotonic_ns = 1
    return provider


def test_parity_rejection() -> None:
    workload = adapter("scalar", False)
    result = measure_adapter(workload, backend=backend())
    assert result.reason == "numerical_mismatch"
    assert result.measurement is None
    assert result.parity is False


def test_interleaved_comparison() -> None:
    with (
        patch("forge_platform.performance.adapters.placement_rejection", return_value=None),
        patch("forge_platform.performance.adapters.benchmark") as measure,
    ):
        measure.return_value.trials = ()
        measure.return_value.units_per_second = 10
        report = compare_workloads(
            (adapter("scalar"), adapter("simd")), repetitions=2, backend=backend()
        )
    assert report.complete
    assert [row.variant for row in report.results] == ["scalar", "simd", "simd", "scalar"]


def test_numerical_failure_not_repeated() -> None:
    with (
        patch("forge_platform.performance.adapters.placement_rejection", return_value=None),
        patch("forge_platform.performance.adapters.benchmark") as measure,
    ):
        measure.return_value.trials = ()
        measure.return_value.units_per_second = 10
        report = compare_workloads(
            (adapter("scalar"), adapter("simd", False)), repetitions=2, backend=backend()
        )
    assert not report.complete
    assert [row.reason for row in report.results].count("numerical_mismatch") == 1


def test_duplicate_variant_rejected() -> None:
    with pytest.raises(ValueError, match="Duplicate variant"):
        compare_workloads((adapter("scalar"), adapter("scalar")))


def test_requested_cpu_requires_confirmation() -> None:
    with pytest.raises(ValueError, match="placement confirmation"):
        WorkloadAdapter(
            "scan", "scalar", "items", BenchmarkConfig(), Mock(), lambda: True, requested_cpu=0
        )


@pytest.mark.parametrize("budget,complete", [(0, False), (1, True)])
def test_transient_recovery(budget: int, complete: bool) -> None:
    provider = backend()
    context = capture_context(provider)
    scalar = AdapterResult("scan", "scalar", "items", True, context, context, None, None)
    simd = replace(scalar, variant="simd")
    rejected = replace(simd, reason="affinity_changed")
    with patch(
        "forge_platform.performance.comparative.measure_adapter",
        side_effect=[scalar, rejected, simd],
    ):
        report = compare_workloads(
            (adapter("scalar"), adapter("simd")),
            repetitions=1,
            max_retries=budget,
            backend=provider,
        )
    assert report.complete is complete
    assert report.retries_used == budget
    assert report.results[1] == rejected
    assert len(report.results) == 2 + budget


def test_persistent_affinity_change() -> None:
    provider = backend()
    context = capture_context(provider)
    scalar = AdapterResult("scan", "scalar", "items", True, context, context, None, None)
    changed = replace(context, affinity=(1,))
    simd = replace(scalar, variant="simd", before=changed, after=changed)
    with patch(
        "forge_platform.performance.comparative.measure_adapter",
        side_effect=[scalar, simd, simd],
    ):
        report = compare_workloads(
            (adapter("scalar"), adapter("simd")),
            repetitions=1,
            max_retries=1,
            backend=provider,
        )
    assert not report.complete
    assert report.retries_used == 1
    assert [row.reason for row in report.results] == [None, "affinity_changed", "affinity_changed"]


def test_numerical_failure_does_not_consume_retry_budget() -> None:
    provider = backend()
    with patch("forge_platform.performance.adapters.placement_rejection", return_value=None):
        report = compare_workloads(
            (adapter("scalar", False),), repetitions=3, max_retries=5, backend=provider
        )
    assert not report.complete
    assert report.retries_used == 0
    assert len(report.results) == 1
    assert report.results[0].reason == "numerical_mismatch"


def test_negative_retry_budget() -> None:
    with pytest.raises(ValueError, match="Invalid retry budget"):
        compare_workloads((adapter("scalar"),), max_retries=-1)
