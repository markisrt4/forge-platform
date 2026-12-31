"""Regression coverage for external comparative workloads."""

from unittest.mock import Mock, patch

import pytest

from forge_platform.performance.adapters import WorkloadAdapter, measure_adapter
from forge_platform.performance.benchmark import BenchmarkConfig
from forge_platform.performance.comparative import compare_workloads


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
