"""! @brief Versioned target-scoped build plans for Forge SDK consumers."""

import sys
from dataclasses import dataclass
from typing import Literal

from ._gates import gate, requirements
from .abi import ProcessABI, process_abi
from .compiler import CompilerReport, compiler
from .verification import Verification, VerificationStatus, verify

PROFILE_NAMES = ("portable", "auto-vectorized", "runtime-dispatch", "native-local", "diagnostic")


@dataclass(frozen=True)
class BuildVariant:
    """! @brief Options for one separate object and its mandatory runtime checks."""

    name: str
    compile_options: tuple[str, ...]
    requires: tuple[str, ...]
    runtime_guard: bool = True
    minimum_isa: str | None = None


@dataclass(frozen=True)
class AccelerationProfile:
    """! @brief CMake-consumable C target plan with separate observer and compiler facts."""

    name: str
    status: VerificationStatus
    reason: str | None
    target: str | None
    compiler: CompilerReport
    host: ProcessABI
    host_execution: Verification | None
    baseline_options: tuple[str, ...]
    variants: tuple[BuildVariant, ...]
    fallback: str = "portable"
    schema_version: int = 1
    language: Literal["C"] = "C"


def _local(host: ProcessABI, tool: CompilerReport) -> bool:
    if not tool.target or not tool.architecture or not tool.pointer_bits or not tool.byte_order:
        return False
    if not sys.platform.startswith(("linux", "android")):
        return False
    android = sys.platform == "android" or hasattr(sys, "getandroidapilevel")
    triple = tool.target.lower()
    if "linux" not in triple or ("android" in triple) != android:
        return False
    return (host.process_architecture, host.pointer_bits, host.byte_order) == (
        tool.architecture,
        tool.pointer_bits,
        tool.byte_order,
    )


def profile(
    name: str = "portable",
    *,
    cc: str = "cc",
    target: str | None = None,
    probe: str = "forge-cpu-probe",
    timeout: float = 10,
) -> AccelerationProfile:
    """! @brief Describe an SDK build profile without applying compiler flags.
    @param name One of PROFILE_NAMES.
    @param cc Trusted target C driver or cross-driver.
    @param target Optional expected compiler triple. Explicit targets never use host execution.
    @param probe Register helper used only for native-local verification.
    @param timeout Maximum seconds per diagnostic child.
    @return Versioned build plan. No optional variant is baseline-safe by implication.
    @exception ValueError Unknown profile or empty target.
    """
    if name not in PROFILE_NAMES or (target is not None and not target.strip()):
        raise ValueError("Invalid CPU profile or target")
    host = process_abi()
    tool = compiler(cc, timeout=timeout)
    expected = target or tool.target

    def unavailable(reason: str, status: VerificationStatus = "unavailable") -> AccelerationProfile:
        return AccelerationProfile(name, status, reason, expected, tool, host, None, (), ())

    if tool.status == "failed":
        return unavailable(tool.reason or "compiler_failed", "failed")
    if tool.status == "unavailable" or not tool.architecture or not tool.target:
        return unavailable(tool.reason or "unknown_target")
    if expected != tool.target:
        return unavailable("target_mismatch")
    execution = None
    if name == "native-local":
        if target is not None or not _local(host, tool):
            return unavailable("local_abi_unconfirmed")
        execution = verify(probe=probe, timeout=timeout)
        if execution.architecture != tool.architecture:
            return unavailable("local_abi_unconfirmed")

    strict = ("-fno-fast-math", "-ffp-contract=off")
    options: tuple[str, ...] = ("-O2", *strict)
    variants = []
    status: VerificationStatus = "available"
    reason = None
    if name == "diagnostic":
        remark = "-Rpass=loop-vectorize" if tool.family == "clang" else "-fopt-info-vec-optimized"
        options = ("-O2", "-g", *strict, remark)
    elif name == "auto-vectorized":
        options = ("-O3", *strict)
        if not all(
            any(v.precision == p and v.vectorized is True for v in tool.auto_vectorization)
            for p in ("fp32", "fp64")
        ):
            status, reason = "partial", "vectorization_unconfirmed"
    elif name in ("runtime-dispatch", "native-local"):
        for case in tool.tests:
            if not (case.flags_accepted and case.feature.compilable and case.instruction):
                continue
            required = requirements(tool.architecture, case.feature.name)
            # The compiler probes for FP16 and dot product raise the ISA
            # floor. Individual HWCAP bits alone cannot prove that floor.
            floor = next(
                (
                    opt.split("+")[0].removeprefix("-march=")
                    for opt in case.flags
                    if opt.startswith("-march=armv8.2-a")
                ),
                None,
            )
            if execution is not None and (floor or gate(execution, required)):
                continue
            variants.append(
                BuildVariant(
                    case.feature.name,
                    ("-O3", *strict, "-fno-lto", *case.flags),
                    required,
                    minimum_isa=floor,
                )
            )
        if not variants:
            status, reason = "partial", "portable_only"
    return AccelerationProfile(
        name, status, reason, expected, tool, host, execution, options, tuple(variants)
    )
