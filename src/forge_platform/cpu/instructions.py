"""! @brief Explicit isolated ARM arithmetic observations with exact lane checks."""

import math
import re
import signal
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..runner import run_probe
from .capabilities import Capabilities, MaskReader, capabilities
from .verification import VerificationStatus


@dataclass(frozen=True)
class InstructionResult:
    """! @brief One gated test and the concatenated hexadecimal lane bits."""

    name: str
    status: Literal["passed", "failed", "unsupported", "unavailable"]
    reason: str | None
    requires: tuple[str, ...]
    expected: str
    observed: str | None = None
    exit_code: int | None = None
    vector_bytes: int | None = None


@dataclass(frozen=True)
class InstructionReport:
    """! @brief Independent observations, without process-wide or workload guarantees."""

    status: VerificationStatus
    reason: str | None
    evidence: Capabilities
    helper: str
    tests: tuple[InstructionResult, ...]
    scope: str = "helper_local"
    protocol: str = "forge-arm-v1"


# 1.5 + 2.25 = 3.75. Fused (1+d)(1-d)-1 = -d^2 for d=2^-13 or 2^-27.
# Rounding the product first gives zero after subtraction in both formats.
_TESTS = {
    "fp32": (("neon", "fp"), "40700000" * 4),
    "fma32": (("neon", "fp", "fma"), "b2800000" * 4),
    "fp64": (("neon", "fp"), "400e000000000000" * 2),
    "fma64": (("neon", "fp", "fma"), "bc90000000000000" * 2),
    "integer": (("neon",), "0000002a" * 4),  # 17 + 25
    "fp16": (("neon", "fp", "fp16"), "4380" * 8),
    "dotprod": (("neon", "dotprod"), "ffffffe9" * 4),  # 1 + 4*2*(-3)
}
# a=(1,2,3,4), b=(2,1,4,3). Complex product, a*b+a and A^T B.
_EXTRA = {
    "fcma": (("fp", "neon", "fcma"), "0000000040a000000000000041c80000"),
    "sve": (("fp", "sve"), "40400000408000004170000041800000"),
    "sve2": (("fp", "sve", "sve2"), "2000" * 8),
    "sme": (("fp", "sme", "sme_f32f32"), "416000004120000041a0000041600000"),
}


def _test(
    name: str, abi: str, gates: dict[str, bool | None], helper: str, timeout: float
) -> InstructionResult:
    required, expected = (_EXTRA if name in _EXTRA else _TESTS)[name]
    if abi == "arm" and name in {"fp64", "fma64"}:
        return InstructionResult(name, "unsupported", "requires_aarch64", required, expected)
    if any(gates.get(key) is False for key in required):
        return InstructionResult(name, "unsupported", "feature_absent", required, expected)
    if any(gates.get(key) is None for key in required):
        return InstructionResult(name, "unavailable", "missing_evidence", required, expected)
    try:
        outcome, output = run_probe(helper, [name], timeout, json_output=True)
    except OSError:
        return InstructionResult(name, "failed", "execution_error", required, expected)
    code = outcome.get("exit_code")
    if outcome["status"] == "unavailable":
        return InstructionResult(name, "unavailable", "tool_missing", required, expected)
    if outcome["status"] != "available":
        reason = (
            "illegal_instruction"
            if code == -signal.SIGILL
            else outcome.get("reason", "execution_error")
        )
        return InstructionResult(name, "failed", reason, required, expected, exit_code=code)
    frame = re.fullmatch(
        rf"forge-arm-v1 {abi} {name} ([0-9a-f]{{32}}|uncompiled|no_mask|rejected)(?: vl=([1-9][0-9]{{1,2}}))?\n",
        output,
    )
    if not frame:
        return InstructionResult(
            name, "failed", "malformed_output", required, expected, exit_code=code
        )
    value = frame[1]
    if value in ("uncompiled", "no_mask", "rejected"):
        return InstructionResult(name, "unavailable", value, required, expected, exit_code=code)
    vl = int(frame[2]) if frame[2] else None
    if (name in ("sve", "sve2", "sme")) != bool(vl) or (vl and (vl % 16 or vl > 256)):
        return InstructionResult(
            name, "failed", "malformed_output", required, expected, exit_code=code
        )
    if value != expected:
        return InstructionResult(
            name, "failed", "numerical_mismatch", required, expected, value, code, vl
        )
    return InstructionResult(name, "passed", None, required, expected, value, code, vl)


def probe(
    proc: Path = Path("/proc"),
    *,
    machine: str | None = None,
    reader: MaskReader | None = None,
    helper: str = "forge-cpu-probe",
    extended: bool = False,
    timeout: float = 5,
) -> InstructionReport:
    """! @brief Run each mask-authorized ARM operation in a fresh child.
    @param extended Add AArch64 vector and matrix operations.
    @param proc Procfs root for passive evidence.
    @param machine Optional ABI override for fixtures.
    @param reader Optional mask reader for fixtures.
    @param helper Trusted executable path or name.
    @param timeout Deadline per child in seconds.
    @return Scoped observations retaining partial successes.
    @exception ValueError Invalid timeout.
    """
    if not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError("CPU probe timeout must be positive and at most 60 seconds")
    info = capabilities(proc, machine=machine, reader=reader)
    features = {item.name: item for item in info.features or ()}
    if "neon" not in features:
        return InstructionReport("unavailable", "unsupported_architecture", info, helper, ())
    abi = "aarch64" if "asimd" in features else "arm"
    gates = {
        name: item.detected
        for name, item in features.items()
        if item.source in ("AT_HWCAP", "AT_HWCAP2")
    }
    if abi == "aarch64":
        gates["fma"] = gates.get("fp")
        if info.hwcap2 is not None:
            gates["sme_f32f32"] = bool(info.hwcap2 & (1 << 29))
    names = [*_TESTS, *(_EXTRA if extended and abi == "aarch64" else {})]
    tests = tuple(_test(name, abi, gates, helper, timeout) for name in names)
    states = {test.status for test in tests}
    if "failed" in states:
        return InstructionReport("failed", "test_failed", info, helper, tests)
    if "passed" not in states:
        return InstructionReport("unavailable", "no_observations", info, helper, tests)
    if "unavailable" in states:
        return InstructionReport("partial", "incomplete_evidence", info, helper, tests)
    return InstructionReport("available", None, info, helper, tests)
