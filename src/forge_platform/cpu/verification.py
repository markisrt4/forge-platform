"""! @brief Explicit execution checks, independent of workload qualification."""

import ctypes
import math
import signal
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..runner import run_probe
from ._x86 import Registers, advertised, executable, parse_registers
from .capabilities import Capabilities, Capability, MaskReader, capabilities


@dataclass(frozen=True)
class ExecutionFeature(Capability):
    """! @brief Detection and execution evidence with separate provenance."""

    execution_source: str | None = None


VerificationStatus = Literal["available", "partial", "unavailable", "failed"]


@dataclass(frozen=True)
class VectorLengths:
    """! @brief Linux GET_VL observations for one calling thread, in bytes."""

    thread_id: int
    sve_bytes: int | None
    sme_bytes: int | None


def _length(option: int) -> int | None:
    try:
        raw = ctypes.CDLL(None).prctl(option, *(ctypes.c_ulong(0) for _ in range(4)))
    except (OSError, AttributeError):
        return None
    size = raw & 0xFFFF
    return size if raw >= 0 and 16 <= size <= 256 and size % 16 == 0 else None


def _lengths(info: Capabilities) -> VectorLengths:
    return VectorLengths(
        threading.get_native_id(),
        _length(51) if (info.hwcap or 0) & (1 << 22) else None,
        _length(64) if (info.hwcap2 or 0) & (1 << 23) else None,
    )


@dataclass(frozen=True)
class Verification:
    """! @brief Process execution evidence and diagnostic outcome."""

    architecture: str | None
    status: VerificationStatus
    reason: str | None
    hwcap: int | None
    hwcap2: int | None
    registers: Registers | None
    features: tuple[ExecutionFeature, ...] | None
    scope: str | None = None
    local_features: tuple[ExecutionFeature, ...] | None = None
    contradictions: tuple[str, ...] = ()
    hwcap_source: str | None = None
    hwcap2_source: str | None = None
    vector_lengths: VectorLengths | None = None


def _feature(item: Capability, info: Capabilities, registers: Registers | None) -> ExecutionFeature:
    name = item.name
    detected, source = item.detected, item.source
    supported = None
    evidence = None
    if registers is not None:
        detected, source = advertised(registers, name), "CPUID"
        supported = executable(registers, name)
        evidence = "CPUID"
        if registers.xcr0 is not None and name.startswith(("avx", "fma")):
            evidence = "CPUID+XGETBV"
    elif source in ("AT_HWCAP", "AT_HWCAP2"):
        supported, evidence = detected, source
    elif name == "fma" and source == "architecture" and info.hwcap is not None:
        supported, evidence = detected, "AT_HWCAP+architecture"
    return ExecutionFeature(name, detected, source, executable=supported, execution_source=evidence)


def verify(
    proc: Path = Path("/proc"),
    *,
    machine: str | None = None,
    reader: MaskReader | None = None,
    probe: str = "forge-cpu-probe",
    timeout: float = 5,
) -> Verification:
    """! @brief Verify process ISA availability without dispatching workloads.
    @param proc Procfs root for discovery.
    @param machine Process ABI override for fixtures.
    @param reader Optional auxiliary vector lookup for fixtures.
    @param probe Trusted x86-64 helper name or path.
    @param timeout Maximum helper runtime in seconds.
    @return Execution evidence, retaining detection on diagnostic failure.
    @exception ValueError Timeout is outside the supported range.
    """
    if not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError("CPU probe timeout must be positive and at most 60 seconds")
    info = capabilities(proc, machine=machine, reader=reader)
    registers = None
    reason = None
    status: VerificationStatus = "available"
    if info.architecture in {"x86_64", "amd64"}:
        try:
            outcome, output = run_probe(probe, [], timeout, json_output=True)
        except OSError:
            status, reason = "failed", "execution_error"
        else:
            if outcome["status"] == "unavailable":
                status, reason = "unavailable", "tool_missing"
            elif outcome["status"] != "available":
                status, reason = "failed", outcome.get("reason", "execution_error")
                if outcome.get("exit_code") == -signal.SIGILL:
                    reason = "illegal_instruction"
            else:
                registers = parse_registers(output)
                if registers is None:
                    status, reason = "failed", "malformed_output"
    elif info.features is None or info.architecture in {"i386", "i686", "x86"}:
        status, reason = "unavailable", "unsupported_architecture"

    items = info.features or ()
    features = tuple(_feature(item, info, None) for item in items)
    local = None
    conflicts: tuple[str, ...] = ()
    scope = None
    if registers is not None:
        scope = "helper_local"
        local = tuple(_feature(item, info, registers) for item in items)
        conflicts = tuple(
            common.name
            for common, observed in zip(features, local, strict=True)
            if common.detected is not None and common.detected != observed.detected
        )
        if conflicts:
            status, reason = "partial", "contradictory_evidence"
    elif status == "available":
        scope = "process_abi"
        if all(item.executable is None for item in features):
            status, reason = "unavailable", "missing_masks"
        elif any(item.executable is None for item in features):
            status, reason = "partial", "incomplete_evidence"
    return Verification(
        info.architecture,
        status,
        reason,
        info.hwcap,
        info.hwcap2,
        registers,
        features or None,
        scope,
        local,
        conflicts,
        info.hwcap_source,
        info.hwcap2_source,
        _lengths(info)
        if info.architecture in ("aarch64", "arm64")
        and machine is None
        and reader is None
        and proc == Path("/proc")
        else None,
    )
