"""Deterministic worker transcripts and measurement orchestration."""

import json
import signal
import sys
from collections.abc import Callable
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from forge_platform import cli, cpu
from forge_platform.cpu.comparison import _trial
from forge_platform.performance import BenchmarkConfig
from forge_platform.performance.models import ThermalSnapshot
from forge_platform.runner import ProbeResult

RUN = "forge_platform.cpu.comparison.run_probe"
ARM = cpu.Verification(
    "aarch64",
    "available",
    None,
    3,
    0,
    None,
    tuple(
        cpu.ExecutionFeature(name, True, "AT_HWCAP", executable=True)
        for name in ("fp", "neon", "fma")
    ),
    "process_abi",
)
CONTEXT = cpu.BenchmarkContext(
    10,
    (2,),
    (cpu.FrequencyPolicy("policy2", (2,), 1000, 500, 1500, None),),
    ThermalSnapshot("available", (), maximum_celsius=40.0),
)


def measure(
    action: Callable[[], None], config: BenchmarkConfig, **kwargs: object
) -> SimpleNamespace:
    assert config.repetitions == 2 and config.categories == ("thermal",)
    for _ in range(config.repetitions):
        action()
    return SimpleNamespace(
        elapsed_seconds=4.0,
        trials=[
            SimpleNamespace(
                resources=SimpleNamespace(peaks=SimpleNamespace(temperature_celsius=42.0))
            )
        ],
    )


def test_compare() -> None:
    def child(
        command: str, args: list[str], timeout: float, *, json_output: bool
    ) -> tuple[ProbeResult, str]:
        if command == sys.executable:
            args = args[1:]
            assert args[2] == "numpy"
        assert args[-3:] == ["16", "2", "3"] and json_output
        elapsed = 200 if args[2] == "scalar" else 100
        return {"status": "available", "exit_code": 0}, "forge-bench-v1 " + " ".join(
            args
        ) + f" pass {elapsed}\n"

    with (
        patch("forge_platform.cpu.comparison.verify", return_value=ARM),
        patch("forge_platform.cpu.comparison._context", return_value=CONTEXT),
        patch("forge_platform.performance.benchmark", side_effect=measure),
        patch(RUN, side_effect=child) as launch,
    ):
        result = cpu.benchmark(size=16, passes=2, repetitions=2, numpy=True)
    assert launch.call_count == 24 and result.status == "available"
    assert all(
        row.parity and row.before == CONTEXT and row.peak_celsius == 42 for row in result.results
    )
    by_case = {(row.workload, row.variant): row for row in result.results}
    assert by_case["complex", "neon"].median_per_second == 160000000
    assert by_case["memory", "auto"].median_per_second == 2560000000
    assert by_case["real", "fma"].speedup_vs_scalar == 2
    assert by_case["memory", "numpy"].relative_stddev == 0


@pytest.mark.parametrize(
    ("outcome", "frame", "reason"),
    [
        ({"status": "failed", "exit_code": 5}, "", "numerical_mismatch"),
        ({"status": "failed", "exit_code": -signal.SIGILL}, "", "illegal_instruction"),
        ({"status": "failed", "reason": "timeout"}, "", "timeout"),
        (
            {"status": "available"},
            "forge-bench-v1 aarch64 r auto 8 1 1 pass 12\n",
            "malformed_output",
        ),
        (
            {"status": "available"},
            "forge-bench-v1 aarch64 r scalar 8 1 1 pass 0\n",
            "malformed_output",
        ),
    ],
)
def test_frame(outcome: ProbeResult, frame: str, reason: str) -> None:
    with patch(RUN, return_value=(outcome, frame)):
        assert _trial("helper", ["aarch64", "r", "scalar", "8", "1", "1"], 1) == (None, reason)


def test_failure_skips_rates_and_unsafe_variants() -> None:
    with (
        patch("forge_platform.cpu.comparison.verify", return_value=replace(ARM, features=None)),
        patch("forge_platform.cpu.comparison._context", return_value=CONTEXT),
        patch("forge_platform.performance.benchmark", side_effect=measure),
        patch(RUN, return_value=({"status": "failed", "exit_code": 5}, "")) as run,
    ):
        result = cpu.benchmark(repetitions=2)
    assert result.status == "failed" and run.call_count == 6
    assert all(
        row.median_per_second is None and row.speedup_vs_scalar is None for row in result.results
    )
    assert result.results[0].parity is False
    assert result.results[2].reason == "missing_evidence"


def test_limits() -> None:
    invalid_calls: tuple[Callable[[], cpu.CpuBenchmark], ...] = (
        lambda: cpu.benchmark(size=9),
        lambda: cpu.benchmark(warmups=0),
        lambda: cpu.benchmark(repetitions=1),
        lambda: cpu.benchmark(passes=257),
        lambda: cpu.benchmark(timeout=0),
    )
    for invalid in invalid_calls:
        with pytest.raises(ValueError):
            invalid()


def test_cli(capsys: pytest.CaptureFixture[str]) -> None:
    report = cpu.CpuBenchmark("unavailable", "no_measurements", ARM, "helper", 16, 2, 1, 3, ())
    with (
        patch.object(
            sys,
            "argv",
            [
                "forge-platform",
                "cpu",
                "benchmark",
                "--json",
                "--numpy",
                "--size",
                "16",
                "--openblas",
                "--extended",
                "--matrix-size",
                "24",
            ],
        ),
        patch.object(cpu, "benchmark", return_value=report) as run,
    ):
        assert cli.main() == 3
        assert run.call_args.kwargs["openblas"] and run.call_args.kwargs["extended"]
        assert run.call_args.kwargs["matrix_size"] == 24
        assert run.call_args.kwargs["numpy"] and run.call_args.kwargs["size"] == 16
    assert (
        capsys.readouterr().out
        == json.dumps({"command": "benchmark", **asdict(report)}, sort_keys=True) + "\n"
    )


def test_extended_comparison() -> None:
    evidence = replace(
        ARM,
        hwcap2=1 << 23,
        features=(
            *(ARM.features or ()),
            cpu.ExecutionFeature("sme", True, "AT_HWCAP2", executable=True),
        ),
    )

    def child(
        command: str, args: list[str], timeout: float, *, json_output: bool
    ) -> tuple[ProbeResult, str]:
        suffix = ""
        if args[2] == "sme":
            assert args[1] == "t"
            suffix = " vl=32"
        assert args[2] not in ("sve", "sve2", "fcma")
        return {"status": "available"}, f"forge-bench-v1 {' '.join(args)} pass 1024{suffix}\n"

    with (
        patch("forge_platform.cpu.comparison.verify", return_value=evidence),
        patch("forge_platform.cpu.comparison._context", return_value=CONTEXT),
        patch("forge_platform.performance.benchmark", side_effect=measure),
        patch(RUN, side_effect=child),
    ):
        result = cpu.benchmark(extended=True, openblas=True, passes=1, repetitions=2, matrix_size=8)
    cases = {(r.workload, r.variant): r for r in result.results}
    assert cases["matrix", "sme"].reason == "unsupported"
    assert cases["matrix", "openblas"].median_per_second == 1e9
    assert cases["fixed", "auto"].speedup_vs_scalar == 1
    transition = cases["transition", "sme"]
    assert transition.vector_bytes == 32 and transition.median_ns_per_call == 1
    assert transition.parity is None and transition.speedup_vs_scalar is None
