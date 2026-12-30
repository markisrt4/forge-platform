"""! @brief Pure CPU comparison planning, validation and trial ordering."""

import math

from ._gates import gate, requirements
from .verification import Verification


def _sweep(values: tuple[int, ...] | None, default: int, limit: int) -> tuple[int, ...]:
    points = (default,) if values is None else tuple(values)
    if (
        not 1 <= len(points) <= 16
        or any(type(n) is not int or not 8 <= n <= limit or n % 8 for n in points)
        or len(set(points)) != len(points)
    ):
        raise ValueError(f"Expected 1..16 unique multiples of eight in 8..{limit}")
    return points


def _validate(
    *,
    size: int,
    matrix_size: int,
    passes: int,
    warmups: int,
    repetitions: int,
    timeout: float,
    sizes: tuple[int, ...] | None,
    matrix_sizes: tuple[int, ...] | None,
    extended: bool,
    openblas: bool,
    cpu: int | None,
    cooldown_celsius: float | None,
    cooldown_seconds: float,
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Validate the request before discovery and normalize both independent sweeps."""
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
    return sizes, orders


def _cases(
    arch: str,
    sizes: tuple[int, ...],
    orders: tuple[int, ...],
    extended: bool,
    numpy: bool,
    memcpy: bool,
    openblas: bool,
) -> list[tuple[str, list[str], int]]:
    """Expand each workload with its scalar control first."""
    vector = "avx2" if arch == "x86_64" else "neon"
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
    return cases


def _schedule(active: list[int], repetitions: int, interleaved: bool) -> list[int]:
    """Keep scheduled slots stable when a later trial becomes unavailable."""
    if interleaved:
        schedule = [
            active[(j + r) % len(active)] for r in range(repetitions) for j in range(len(active))
        ]
    else:
        schedule = [i for i in active for _ in range(repetitions)]
    return schedule


def _work(workload: str, size: int) -> tuple[str, int, int | None]:
    """Return the unit, quantity per pass and logical working set in bytes."""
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
    return unit, units, footprint


def _skip_reason(evidence: Verification, workload: str, variant: str) -> str | None:
    """Require the same ISA evidence before dispatch for each sweep point."""
    arch = evidence.architecture or ""
    if variant in ("neon", "avx2", "fma"):
        reason = gate(evidence, requirements(arch, variant))
        if reason:
            return reason
    if variant in ("fcma", "sve", "sve2", "sme"):
        required = {
            "fcma": ("neon", "fp", "fcma"),
            "sve": ("fp", "sve"),
            "sve2": ("fp", "sve", "sve2"),
            "sme": ("sme",) if workload == "transition" else ("fp", "sme"),
        }[variant]
        reason = gate(evidence, required)
        if reason:
            return reason
        if variant == "sme" and workload == "matrix" and not (evidence.hwcap2 or 0) & (1 << 29):
            return "missing_evidence" if evidence.hwcap2 is None else "unsupported"
    return None
