"""! @brief Bounded comparative trials. Child kernel timing excludes process startup."""

import math
import os
import re
import signal
import statistics
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from .._kernel import _read, cpu_list
from ..runner import run_probe
from ._gates import gate, requirements
from .layout import observer_affinity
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
class AffinityFailure:
    """! @brief Placement rejection and pre-launch masks for one scheduled trial."""

    order: int
    reason: str
    online: tuple[int, ...] | None
    effective: tuple[int, ...] | None
    child_started: bool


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
    size: int = 0
    units_per_pass: int = 0
    median_flops_per_second: float | None = None
    working_set_bytes: int | None = None
    child_cpu: int | None = None
    trial_order: tuple[int, ...] = ()
    openblas_threads: tuple[int | None, ...] = ()
    affinity_failures: tuple[AffinityFailure, ...] = ()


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
    sizes: tuple[int, ...] = ()
    matrix_sizes: tuple[int, ...] = ()
    requested_cpu: int | None = None
    interleaved: bool = False
    cooldown_celsius: float | None = None
    cooldown_seconds: float = 0
    cooldown_used_seconds: float = 0
    thread_environment: tuple[tuple[str, str], ...] = ()


def _context(backend: "LinuxPerformanceBackend") -> BenchmarkContext:
    sample = backend.snapshot(categories=("cpu", "thermal", "topology"))
    return BenchmarkContext(
        sample.monotonic_ns,
        sample.cpu.affinity,
        sample.topology.policies if sample.topology else (),
        sample.thermal,
    )


def _trial(
    helper: str,
    args: list[str],
    timeout: float,
    lengths: list[int] | None = None,
    cpu: int | None = None,
    threads: list[int | None] | None = None,
) -> tuple[int | None, str | None]:
    numpy = args[2] == "numpy"
    command = sys.executable if numpy else helper
    argv = [str(Path(__file__).with_name("_numpy_benchmark.py")), *args] if numpy else args
    if cpu is not None:
        argv = [*argv, str(cpu)]
    try:
        result, output = run_probe(command, argv, timeout, json_output=True)
    except OSError:
        return None, "execution_error"
    code = result.get("exit_code")
    if result["status"] != "available":
        if code == 7:
            return None, "affinity_unavailable"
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
    if args[2] == "openblas":
        suffix += r"(?: threads=([1-9][0-9]{0,6}))?"
    if cpu is not None:
        suffix += f" cpu={cpu}"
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
    if args[2] == "openblas" and threads is not None:
        threads.append(int(match[2]) if match[2] else None)
    return int(match[1]), None


def _plan(evidence: Verification, workload: str, variant: str, size: int) -> Comparison:
    arch = evidence.architecture or ""
    unit, units = {
        "real": ("elements/s", size),
        "fixed": ("elements/s", size),
        "matrix": ("FLOP/s", 2 * size**3),
        "transition": ("calls/s", size),
        "complex": ("complex/s", size // 2),
        "memory": ("bytes/s", 8 * size),
    }[workload]
    footprint = {
        "memory": 8 * size,
        "fixed": 6 * size,
        "matrix": 12 * size**2,
        "transition": None,
    }.get(workload, 12 * size)
    row = Comparison(
        workload,
        variant,
        unit,
        "unavailable",
        None,
        size=size,
        units_per_pass=units,
        working_set_bytes=footprint,
    )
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
    return row


@dataclass
class _Cooldown:
    """! @brief One shared monotonic wait budget across all cases and sizes."""

    threshold: float | None
    remaining: float

    def wait(self, backend: "LinuxPerformanceBackend") -> str | None:
        """! @brief Poll the observed maximum without changing thermal policy.
        @param backend Read-only performance sampler.
        @return A skip reason or None when the trial may proceed.
        """
        if self.threshold is None:
            return None
        start = time.monotonic()
        deadline = start + self.remaining
        try:
            while True:
                value = backend.snapshot(categories=("thermal",)).thermal.maximum_celsius
                if value is None or not math.isfinite(value):
                    return "temperature_unavailable"
                if value <= self.threshold:
                    return None
                left = deadline - time.monotonic()
                if left <= 0:
                    return "cooldown_exhausted"
                time.sleep(min(0.5, left))
        finally:
            self.remaining = max(0.0, self.remaining - (time.monotonic() - start))


def _placement(
    cpu: int | None, online: tuple[int, ...] | None, effective: tuple[int, ...] | None
) -> str | None:
    """! @brief Check live eligibility after cooldown, immediately before dispatch.
    @param cpu Optional requested logical processor.
    @param online Current sysfs online mask.
    @param effective Allowed CPUs of the launching thread.
    @return Rejection reason or None to proceed to child checks.
    """
    if cpu is not None:
        if online is not None and cpu not in online:
            return "cpu_offline"
        if effective is None:
            return "affinity_unavailable"
        if cpu not in effective:
            return "cpu_not_allowed"
    elif effective is not None and online is not None and set(effective).isdisjoint(online):
        return "no_online_allowed_cpu"
    return None


def _sample(
    row: Comparison,
    backend: "LinuxPerformanceBackend",
    arch: str,
    helper: str,
    passes: int,
    warmups: int,
    timeout: float,
    cpu: int | None,
    cooldown: _Cooldown,
    order: int,
) -> Comparison:
    from ..performance import BenchmarkConfig
    from ..performance import benchmark as measure

    reason = cooldown.wait(backend)
    if reason:
        return replace(row, reason=reason)
    args = [
        arch,
        "g" if row.workload == "matrix" else row.workload[0],
        row.variant,
        str(row.size),
        str(passes),
        str(warmups),
    ]
    lengths = [] if row.vector_bytes is None else [row.vector_bytes]
    threads: list[int | None] = []
    elapsed: int | None = None
    failure: str | None = None

    rejection: AffinityFailure | None = None

    def action() -> None:
        nonlocal elapsed, failure, rejection
        online = cpu_list(_read(Path("/sys/devices/system/cpu/online")))
        effective = observer_affinity()
        blocked = _placement(cpu, online, effective)
        if blocked:
            rejection = AffinityFailure(order, blocked, online, effective, False)
            return
        elapsed, failure = _trial(helper, args, timeout, lengths, cpu, threads)
        if failure == "affinity_unavailable":
            rejection = AffinityFailure(order, failure, online, effective, True)

    before = row.before or _context(backend)
    report = measure(
        action,
        BenchmarkConfig(
            repetitions=1, units_per_run=row.units_per_pass * passes, categories=("thermal",)
        ),
        name=f"{row.workload}/{row.variant}",
        backend=backend,
    )
    if rejection is not None:
        row = replace(row, affinity_failures=(*row.affinity_failures, rejection))
        if not rejection.child_started:
            return row
    peaks = [
        row.peak_celsius,
        *(trial.resources.peaks.temperature_celsius for trial in report.trials),
    ]
    row = replace(
        row,
        before=before,
        after=_context(backend),
        wall_seconds=(row.wall_seconds or 0) + report.elapsed_seconds,
        peak_celsius=max((v for v in peaks if v is not None), default=None),
        trial_order=(*row.trial_order, order),
    )
    if rejection is not None:
        return row
    if failure or elapsed is None:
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
        )
    return replace(
        row,
        elapsed_ns=(*row.elapsed_ns, elapsed),
        vector_bytes=lengths[0] if lengths else None,
        child_cpu=cpu,
        openblas_threads=(*row.openblas_threads, *threads),
    )


def _finish(row: Comparison, passes: int, repetitions: int) -> Comparison:
    if row.reason:
        return row
    if len(set(row.openblas_threads)) > 1:
        return replace(row, status="failed", reason="openblas_threads_changed", parity=True)
    if row.affinity_failures:
        return replace(
            row,
            status="partial" if row.elapsed_ns else "unavailable",
            reason=row.affinity_failures[0].reason,
            parity=True if row.elapsed_ns and row.workload != "transition" else None,
        )
    if len(row.elapsed_ns) != repetitions:
        return replace(row, status="failed", reason="incomplete_samples")
    rates = [row.units_per_pass * passes * 1e9 / ns for ns in row.elapsed_ns]
    transition = row.workload == "transition"
    rate = statistics.median(rates)
    operations = {"real": 2, "complex": 6, "matrix": 1}.get(row.workload)
    return replace(
        row,
        status="available",
        parity=None if transition else True,
        median_ns_per_call=statistics.median(row.elapsed_ns) / (row.size * passes)
        if transition
        else None,
        median_per_second=rate,
        median_flops_per_second=rate * operations if operations else None,
        relative_stddev=statistics.stdev(rates) / statistics.mean(rates),
    )


def _sweep(values: tuple[int, ...] | None, default: int, limit: int) -> tuple[int, ...]:
    points = (default,) if values is None else tuple(values)
    if (
        not 1 <= len(points) <= 16
        or any(type(n) is not int or not 8 <= n <= limit or n % 8 for n in points)
        or len(set(points)) != len(points)
    ):
        raise ValueError(f"Expected 1..16 unique multiples of eight in 8..{limit}")
    return points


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
    sizes: tuple[int, ...] | None = None,
    matrix_sizes: tuple[int, ...] | None = None,
    cpu: int | None = None,
    interleaved: bool = False,
    cooldown_celsius: float | None = None,
    cooldown_seconds: float = 30,
    memcpy: bool = False,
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
    @param sizes Ordered vector sweep replacing size.
    @param matrix_sizes Ordered matrix sweep enabling matrix controls.
    @param cpu Pin only benchmark children to this inherited logical CPU.
    @param interleaved Rotate eligible variants each round within each workload and size.
    @param cooldown_celsius Maximum observed temperature before launching a trial.
    @param cooldown_seconds Shared wait budget in seconds across the complete run.
    @param memcpy Include the native libc copy control (also included with extended).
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
    sizes = _sweep(sizes, size, 8388608)
    orders = (
        _sweep(matrix_sizes, matrix_size, 256)
        if extended or openblas or matrix_sizes is not None
        else ()
    )
    if cpu is not None and (type(cpu) is not int or not 0 <= cpu < 1024):
        raise ValueError("Expected a logical CPU index in 0..1023")
    if (
        cooldown_celsius is not None and not math.isfinite(cooldown_celsius)
    ) or not 0 <= cooldown_seconds <= 300:
        raise ValueError("Expected a finite cooldown temperature and a budget of 0..300 seconds")
    size = sizes[0]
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
    cases: list[tuple[str, list[str], int]] = []
    for n in sizes:
        cases.extend(
            [
                ("real", ["scalar", "auto", vector, "fma"] + (["sve"] if arm else []) + extra, n),
                ("complex", ["scalar", "auto", vector] + (["fcma"] if arm else []) + extra, n),
                (
                    "memory",
                    ["scalar", "auto"] + (["memcpy"] if memcpy or extended else []) + extra,
                    n,
                ),
            ]
        )
        if extended:
            cases.append(("fixed", ["scalar", "auto"] + (["sve2"] if arm else []), n))
    for n in orders:
        cases.append(
            (
                "matrix",
                ["scalar", "auto"] + (["sme"] if arm else []) + (["openblas"] if openblas else []),
                n,
            )
        )
    if arm:
        cases.append(("transition", ["scalar", "sme"], 1024))
    cooldown = _Cooldown(cooldown_celsius, cooldown_seconds)
    order = 0
    for workload, variants, count in cases:
        group = [_plan(evidence, workload, variant, count) for variant in variants]
        active = [i for i, row in enumerate(group) if not row.reason]
        if interleaved:
            schedule = [
                active[(j + r) % len(active)]
                for r in range(repetitions)
                for j in range(len(active))
            ]
        else:
            schedule = [i for i in active for _ in range(repetitions)]
        for i in schedule:
            if group[i].reason:
                continue
            group[i] = _sample(
                group[i], backend, arch, helper, passes, warmups, timeout, cpu, cooldown, order
            )
            order += 1
        finished = [_finish(row, passes, repetitions) for row in group]
        baseline = finished[0].median_per_second
        for row in finished:
            if workload != "transition" and baseline and row.median_per_second:
                row = replace(row, speedup_vs_scalar=row.median_per_second / baseline)
            rows.append(row)
    states = {row.status for row in rows}
    status: VerificationStatus = "available"
    reason = None
    if "failed" in states:
        status, reason = "failed", "trial_failed"
    elif "partial" in states:
        status, reason = "partial", "incomplete_comparison"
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
        matrix_size=orders[0] if orders else None,
        sizes=sizes,
        matrix_sizes=orders,
        requested_cpu=cpu,
        interleaved=interleaved,
        cooldown_celsius=cooldown_celsius,
        cooldown_seconds=cooldown_seconds if cooldown_celsius is not None else 0,
        cooldown_used_seconds=cooldown_seconds - cooldown.remaining,
        thread_environment=tuple(
            (key, os.environ[key])
            for key in ("OPENBLAS_NUM_THREADS", "GOTO_NUM_THREADS", "OMP_NUM_THREADS")
            if openblas and key in os.environ
        ),
    )
