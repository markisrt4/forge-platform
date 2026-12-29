"""! @brief Bounded comparative trials. Child kernel timing excludes process startup."""

import math
import re
import signal
import statistics
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from ..runner import run_probe
from ._gates import gate, requirements
from .models import FrequencyPolicy
from .verification import Verification, VerificationStatus, verify

if TYPE_CHECKING:
    from ..performance import LinuxPerformanceBackend
    from ..performance.models import ThermalSnapshot


@dataclass(frozen=True)
class BenchmarkContext:
    """! @brief Observer state at a case boundary, without affinity changes."""

    monotonic_ns: int
    affinity: tuple[int, ...] | None
    policies: tuple[FrequencyPolicy, ...]
    thermal: "ThermalSnapshot"


@dataclass(frozen=True)
class Comparison:
    """! @brief Validated kernel samples and separately measured wall time."""

    workload: str
    variant: str
    unit: str
    status: VerificationStatus
    reason: str | None
    parity: bool | None = None
    elapsed_ns: tuple[int, ...] = ()
    median_per_second: float | None = None
    relative_stddev: float | None = None
    speedup_vs_scalar: float | None = None
    wall_seconds: float | None = None
    peak_celsius: float | None = None
    before: BenchmarkContext | None = None
    after: BenchmarkContext | None = None
    vector_bytes: int | None = None
    median_ns_per_call: float | None = None


@dataclass(frozen=True)
class CpuBenchmark:
    """! @brief Comparative observations scoped to separately launched children."""

    status: VerificationStatus
    reason: str | None
    evidence: Verification
    helper: str
    size: int
    passes: int
    warmups: int
    repetitions: int
    results: tuple[Comparison, ...]
    scope: str = "helper_local"
    protocol: str = "forge-bench-v1"
    schema_version: int = 1
    matrix_size: int | None = None


def _context(backend: "LinuxPerformanceBackend") -> BenchmarkContext:
    sample = backend.snapshot(categories=("cpu", "thermal", "topology"))
    return BenchmarkContext(
        sample.monotonic_ns,
        sample.cpu.affinity,
        sample.topology.policies if sample.topology else (),
        sample.thermal,
    )


def _trial(
    helper: str, args: list[str], timeout: float, lengths: list[int] | None = None
) -> tuple[int | None, str | None]:
    numpy = args[2] == "numpy"
    command = sys.executable if numpy else helper
    argv = [str(Path(__file__).with_name("_numpy_benchmark.py")), *args] if numpy else args
    try:
        result, output = run_probe(command, argv, timeout, json_output=True)
    except OSError:
        return None, "execution_error"
    code = result.get("exit_code")
    if result["status"] != "available":
        if code == 6 and not numpy:
            return None, "uncompiled"
        if code == 3 and args[2] == "openblas":
            return None, "openblas_unavailable"
        if code == 3:
            return None, "numpy_missing" if numpy else "child_rejected"
        if code == 5:
            return None, "numerical_mismatch"
        if code == -signal.SIGILL:
            return None, "illegal_instruction"
        return None, result.get("reason", "execution_error")
    prefix = "forge-bench-v1 " + " ".join(args) + " pass "
    scalable = args[2] in ("sve", "sve2", "sme")
    suffix = r" vl=([1-9][0-9]{1,2})" if scalable else ""
    match = re.fullmatch(re.escape(prefix) + r"([1-9][0-9]{0,17})" + suffix + r"\n", output)
    if not match or int(match[1]) > timeout * 1e9:
        return None, "malformed_output"
    if scalable:
        vl = int(match[2])
        if vl % 16 or vl > 256:
            return None, "malformed_output"
        if lengths is not None:
            if lengths and lengths[0] != vl:
                return None, "vector_length_changed"
            lengths.append(vl)
    return int(match[1]), None


def _case(
    backend: "LinuxPerformanceBackend",
    evidence: Verification,
    helper: str,
    workload: str,
    variant: str,
    size: int,
    passes: int,
    warmups: int,
    repetitions: int,
    timeout: float,
) -> Comparison:
    # Lazy imports keep performance sampling independent of CPU diagnostics.
    from ..performance import BenchmarkConfig
    from ..performance import benchmark as measure

    arch = evidence.architecture or ""
    unit, units = {
        "real": ("elements/s", size),
        "fixed": ("elements/s", size),
        "matrix": ("FLOP/s", 2 * size**3),
        "transition": ("calls/s", size),
        "complex": ("complex/s", size // 2),
        "memory": ("bytes/s", 8 * size),
    }[workload]
    row = Comparison(workload, variant, unit, "unavailable", None)
    if variant in ("neon", "avx2", "fma"):
        reason = gate(evidence, requirements(arch, variant))
        if reason:
            return replace(row, reason=reason)
    if variant in ("fcma", "sve", "sve2", "sme"):
        required = {
            "fcma": ("neon", "fp", "fcma"),
            "sve": ("fp", "sve"),
            "sve2": ("fp", "sve", "sve2"),
            "sme": ("sme",) if workload == "transition" else ("fp", "sme"),
        }[variant]
        reason = gate(evidence, required)
        if reason:
            return replace(row, reason=reason)
        if variant == "sme" and workload == "matrix" and not (evidence.hwcap2 or 0) & (1 << 29):
            return replace(
                row, reason="missing_evidence" if evidence.hwcap2 is None else "unsupported"
            )
    lengths: list[int] = []
    args = [
        arch,
        "g" if workload == "matrix" else workload[0],
        variant,
        str(size),
        str(passes),
        str(warmups),
    ]
    samples: list[int] = []
    failure: str | None = None

    def action() -> None:
        nonlocal failure
        if failure is None:
            elapsed, failure = _trial(helper, args, timeout, lengths)
            if elapsed is not None:
                samples.append(elapsed)

    before = _context(backend)
    report = measure(
        action,
        BenchmarkConfig(
            repetitions=repetitions, units_per_run=units * passes, categories=("thermal",)
        ),
        name=f"{workload}/{variant}",
        backend=backend,
    )
    after = _context(backend)
    if failure or len(samples) != repetitions:
        skip = failure in (
            "tool_missing",
            "numpy_missing",
            "openblas_unavailable",
            "uncompiled",
            "child_rejected",
        )
        return replace(
            row,
            status="unavailable" if skip else "failed",
            reason=failure or "incomplete_samples",
            parity=False if failure == "numerical_mismatch" else None,
            before=before,
            after=after,
        )
    rates = [units * passes * 1e9 / value for value in samples]
    peaks = [trial.resources.peaks.temperature_celsius for trial in report.trials]
    return replace(
        row,
        status="available",
        parity=None if workload == "transition" else True,
        vector_bytes=lengths[0] if lengths else None,
        median_ns_per_call=statistics.median(samples) / (size * passes)
        if workload == "transition"
        else None,
        elapsed_ns=tuple(samples),
        median_per_second=statistics.median(rates),
        relative_stddev=statistics.stdev(rates) / statistics.mean(rates),
        wall_seconds=report.elapsed_seconds,
        peak_celsius=max((v for v in peaks if v is not None), default=None),
        before=before,
        after=after,
    )


def benchmark(
    *,
    helper: str = "forge-cpu-benchmark",
    probe: str = "forge-cpu-probe",
    size: int = 262144,
    passes: int = 32,
    warmups: int = 3,
    repetitions: int = 5,
    numpy: bool = False,
    extended: bool = False,
    openblas: bool = False,
    matrix_size: int = 64,
    timeout: float = 10,
) -> CpuBenchmark:
    """! @brief Compare checked FP32 arithmetic and copy throughput.
    @param helper Trusted native benchmark executable.
    @param probe Trusted x86 register helper for verification.
    @param size Number of float words, a multiple of eight.
    @param passes Timed passes in each isolated trial.
    @param warmups Untimed passes in each child.
    @param repetitions Number of independent measured trials.
    @param extended Include Q15, matrix and optional AArch64 implementations.
    @param openblas Add an isolated OpenBLAS matrix comparison.
    @param matrix_size Square matrix order, 8..256 in steps of eight.
    @param numpy Include optional isolated NumPy comparisons.
    @param timeout Deadline per subprocess in seconds.
    @return Per-case parity, rates, variation and observation context.
    @exception ValueError Invalid size, counts or timeout.
    """
    from ..performance import LinuxPerformanceBackend

    if (
        any(
            type(value) is not int or not low <= value <= high
            for value, low, high in (
                (size, 8, 8388608),
                (matrix_size, 8, 256),
                (passes, 1, 256),
                (warmups, 1, 16),
                (repetitions, 2, 30),
            )
        )
        or size % 8
        or matrix_size % 8
    ):
        raise ValueError(
            "Expected matrix size 8..256 and size 8..8388608 divisible by 8, passes 1..256, warmups 1..16 and repetitions 2..30"
        )
    if not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError("Benchmark timeout must be positive and at most 60 seconds")
    evidence = verify(probe=probe, timeout=timeout)
    arch = evidence.architecture
    if arch not in ("x86_64", "aarch64", "arm"):
        return CpuBenchmark(
            "unavailable",
            "unsupported_architecture",
            evidence,
            helper,
            size,
            passes,
            warmups,
            repetitions,
            (),
        )
    vector = "avx2" if arch == "x86_64" else "neon"
    backend = LinuxPerformanceBackend()
    rows = []
    arm = extended and arch == "aarch64"
    extra = ["numpy"] if numpy else []
    cases = [
        ("real", ["scalar", "auto", vector, "fma"] + (["sve"] if arm else []) + extra, size),
        ("complex", ["scalar", "auto", vector] + (["fcma"] if arm else []) + extra, size),
        ("memory", ["scalar", "auto"] + extra, size),
    ]
    if extended:
        cases.append(("fixed", ["scalar", "auto"] + (["sve2"] if arm else []), size))
    if extended or openblas:
        cases.append(
            (
                "matrix",
                ["scalar", "auto"] + (["sme"] if arm else []) + (["openblas"] if openblas else []),
                matrix_size,
            )
        )
    if arm:
        cases.append(("transition", ["scalar", "sme"], 1024))
    for workload, variants, count in cases:
        baseline = None
        for variant in variants:
            row = _case(
                backend,
                evidence,
                helper,
                workload,
                variant,
                count,
                passes,
                warmups,
                repetitions,
                timeout,
            )
            if variant == "scalar":
                baseline = row.median_per_second
            if workload != "transition" and baseline and row.median_per_second:
                row = replace(row, speedup_vs_scalar=row.median_per_second / baseline)
            rows.append(row)
    states = {row.status for row in rows}
    status: VerificationStatus = "available"
    reason = None
    if "failed" in states:
        status, reason = "failed", "trial_failed"
    elif "available" not in states:
        status, reason = "unavailable", "no_measurements"
    elif "unavailable" in states:
        status, reason = "partial", "incomplete_comparison"
    return CpuBenchmark(
        status,
        reason,
        evidence,
        helper,
        size,
        passes,
        warmups,
        repetitions,
        tuple(rows),
        matrix_size=matrix_size if extended or openblas else None,
    )
