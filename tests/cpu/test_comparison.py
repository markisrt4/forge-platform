"""Deterministic worker transcripts and measurement orchestration."""

import json
import signal
import sys
from collections.abc import Callable, Generator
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
    assert config.repetitions == 1 and config.categories == ("thermal",)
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


@pytest.fixture(autouse=True)
def synthetic_masks() -> Generator[None, None, None]:
    with (
        patch("forge_platform.cpu.comparison._read", return_value="0-3"),
        patch("forge_platform.cpu.comparison.observer_affinity", return_value=(0, 2)),
    ):
        yield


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


def test_methodology(capsys: pytest.CaptureFixture[str]) -> None:
    def child(
        command: str, args: list[str], timeout: float, *, json_output: bool
    ) -> tuple[ProbeResult, str]:
        assert args[-1] == "0"
        words = args[1:-1] if command == sys.executable else args[:-1]
        threads = " threads=4" if words[2] == "openblas" else ""
        ns = int(words[3]) * (2 if words[2] == "scalar" else 1)
        return {
            "status": "available"
        }, f"forge-bench-v1 {' '.join(words)} pass {ns}{threads} cpu=0\n"

    with (
        patch("forge_platform.cpu.comparison.verify", return_value=ARM),
        patch("forge_platform.cpu.comparison._context", return_value=CONTEXT),
        patch("forge_platform.performance.benchmark", side_effect=measure),
        patch.dict("os.environ", {"OPENBLAS_NUM_THREADS": "8"}),
        patch("os.sched_setaffinity") as setter,
        patch(RUN, side_effect=child),
    ):
        report = cpu.benchmark(
            sizes=(8, 16),
            matrix_sizes=(16, 24),
            cpu=0,
            interleaved=True,
            passes=2,
            repetitions=2,
            numpy=True,
            openblas=True,
            memcpy=True,
        )
        setter.assert_not_called()
    assert report.status == "available" and report.size == 8 and report.matrix_size == 16
    assert dict(report.thread_environment)["OPENBLAS_NUM_THREADS"] == "8"
    assert all(r.child_cpu == 0 and r.parity for r in report.results)
    assert report.results[0].trial_order == (0, 9)
    assert report.results[1].trial_order == (1, 5)
    cases = {(r.workload, r.size, r.variant): r for r in report.results}
    assert cases["memory", 16, "memcpy"].median_per_second == 16e9
    assert cases["memory", 16, "memcpy"].working_set_bytes == 128
    assert cases["real", 8, "auto"].median_flops_per_second == 4e9
    assert cases["complex", 16, "auto"].median_flops_per_second == 6e9
    assert cases["matrix", 24, "openblas"].openblas_threads == (4, 4)
    assert cases["matrix", 24, "openblas"].speedup_vs_scalar == 2
    with (
        patch.object(
            sys,
            "argv",
            "forge-platform cpu benchmark --cpu 0 --sizes 8 16 --matrix-sizes 16 24 --interleaved --memcpy --openblas".split(),
        ),
        patch.object(cpu, "benchmark", return_value=report) as run,
    ):
        assert cli.main() == 0
        assert run.call_args.kwargs["sizes"] == (8, 16) and run.call_args.kwargs["cpu"] == 0
    summary = capsys.readouterr().out
    assert "threads=4" in summary and "memcpy" in summary and "elapsed_ns" not in summary


@pytest.mark.parametrize(
    ("code", "suffix", "reason"),
    [
        (7, "", "affinity_unavailable"),
        (0, "", "malformed_output"),
        (0, " cpu=2", "malformed_output"),
    ],
)
def test_require_child_confirmation(code: int, suffix: str, reason: str) -> None:
    args = "aarch64 m memcpy 8 1 1".split()
    with patch(
        RUN,
        return_value=(
            {"status": "failed" if code else "available", "exit_code": code},
            f"forge-bench-v1 {' '.join(args)} pass 15{suffix}\n",
        ),
    ):
        assert _trial("helper", args, 2, cpu=0) == (None, reason)


def test_bounded_cooldown() -> None:
    from forge_platform.cpu.comparison import _Cooldown

    with (
        patch("forge_platform.performance.LinuxPerformanceBackend") as provider,
        patch(
            "forge_platform.performance.conditions.time.monotonic",
            side_effect=[0, 0, 0.25, 0.25, 1, 1, 1, 2, 2, 3, 3],
        ),
        patch("forge_platform.performance.conditions.time.sleep") as sleep,
    ):
        backend = provider.return_value
        thermal = backend.snapshot.return_value.thermal
        thermal.maximum_celsius = 80
        budget = _Cooldown(60, 0.25)
        assert budget.wait(backend) == "cooldown_exhausted"
        assert budget.remaining == 0 and budget.wait(backend) == "cooldown_exhausted"
        thermal.maximum_celsius = None
        assert budget.wait(backend) == "temperature_unavailable"
        thermal.maximum_celsius = 59
        assert budget.wait(backend) is None
        sleep.assert_called_once_with(0.25)


def test_method_limits() -> None:
    for points in ((), (8, 8), (9,), tuple(range(8, 145, 8))):
        with pytest.raises(ValueError):
            cpu.benchmark(sizes=points)
    with pytest.raises(ValueError):
        cpu.benchmark(cpu=-1)
    with pytest.raises(ValueError):
        cpu.benchmark(matrix_sizes=(264,))
    with pytest.raises(ValueError):
        cpu.benchmark(cooldown_seconds=float("inf"))


def test_openblas_thread_consistency() -> None:
    from forge_platform.cpu.comparison import _finish, _plan

    row = replace(
        _plan(ARM, "matrix", "openblas", 8),
        elapsed_ns=(100, 110),
        openblas_threads=(2, 4),
    )
    mixed = _finish(row, 1, 2)
    assert mixed.reason == "openblas_threads_changed" and mixed.median_per_second is None
    unknown = _finish(replace(row, openblas_threads=(None, None)), 1, 2)
    assert unknown.status == "available" and unknown.openblas_threads == (None, None)


def test_affinity_loss_and_recovery(capsys: pytest.CaptureFixture[str]) -> None:
    # Nine variants, three attempts each. The first row completes before hotplug.
    def child(
        command: str, args: list[str], timeout: float, *, json_output: bool
    ) -> tuple[ProbeResult, str]:
        assert args[-1] == "2"
        if args[2] == "neon" and args[1] == "r":
            return {"status": "failed", "exit_code": 7}, ""
        return {"status": "available"}, f"forge-bench-v1 {' '.join(args[:-1])} pass 50 cpu=2\n"

    with (
        patch("forge_platform.cpu.comparison.verify", return_value=ARM),
        patch("forge_platform.cpu.comparison._context", return_value=CONTEXT),
        patch("forge_platform.performance.benchmark", side_effect=measure),
        patch(
            "forge_platform.cpu.comparison._read", side_effect=["0-3"] * 4 + ["0-1"] + ["0-3"] * 22
        ) as online,
        patch(
            "forge_platform.cpu.comparison.observer_affinity",
            side_effect=[(2,)] * 9 + [(0,), None] + [(2,)] * 16,
        ) as masks,
        patch(RUN, side_effect=child) as launch,
    ):
        report = cpu.benchmark(cpu=2, repetitions=3)
    assert online.call_count == masks.call_count == 27 and launch.call_count == 24
    assert report.status == "partial"
    scalar, auto, neon, fma = report.results[:4]
    assert scalar.status == "available" and scalar.median_per_second
    assert auto.elapsed_ns == (50, 50) and auto.trial_order == (3, 5)
    assert auto.parity and auto.status == "partial" and auto.median_per_second is None
    assert auto.affinity_failures == (cpu.AffinityFailure(4, "cpu_offline", (0, 1), (2,), False),)
    assert neon.status == "unavailable" and len(neon.affinity_failures) == 3
    assert all(
        f.child_started and f.reason == "affinity_unavailable" for f in neon.affinity_failures
    )
    assert [f.reason for f in fma.affinity_failures] == ["cpu_not_allowed", "affinity_unavailable"]
    assert fma.elapsed_ns == (50,) and report.results[-1].status == "available"
    cli._benchmark_summary(report)
    assert "cpu_offline (2/3 completed)" in capsys.readouterr().out


def test_placement_unknown_and_disjoint_masks() -> None:
    from forge_platform.cpu.comparison import _placement

    assert _placement(0, None, (0,)) is None
    assert _placement(None, None, None) is None
    assert _placement(None, (0,), (1,)) == "no_online_allowed_cpu"
    assert _placement(1, (0,), None) == "cpu_offline"
