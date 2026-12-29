"""Compiler driver transcripts, independent of the test host."""

from pathlib import Path
from unittest.mock import patch

import pytest

from forge_platform import cpu
from forge_platform.runner import ProbeResult

RUN = "forge_platform.cpu.compiler.run_probe"
OK: ProbeResult = {"status": "available", "exit_code": 0}
GCC = '#define __GNUC__ 13\n#define __VERSION__ "13.2"\n'
CLANG = GCC + '#define __clang__ 1\n#define __clang_version__ "18.0 "\n'
ABI = "#define __SIZEOF_INT__ 4\n#define __SIZEOF_LONG__ 4\n#define __SIZEOF_POINTER__ 4\n#define __BYTE_ORDER__ __ORDER_LITTLE_ENDIAN__\n"


def asm(instruction: str) -> str:
    return f"forge_simd:\n  {instruction}\n .size forge_simd, .-forge_simd\nforge_loop:\n  ret\n"


@pytest.mark.parametrize(
    ("arch", "first", "second", "flags"),
    [
        ("arm", "vadd.i32 q0, q0, q1", "vfma.f32 q0, q1, q2", ("-mfpu=neon-vfpv4",)),
        ("aarch64", "add v0.4s, v0.4s, v1.4s", "fmla v0.4s, v1.4s, v2.4s", ("-march=armv8-a",)),
        (
            "x86_64",
            "vpaddd %ymm1, %ymm0, %ymm0",
            "vfmadd132ps %ymm1, %ymm2, %ymm0",
            ("-mavx", "-mfma"),
        ),
    ],
)
def test_target(arch: str, first: str, second: str, flags: tuple[str, ...]) -> None:
    macros = CLANG + ABI + f"#define __{arch}__ 1\n#define __ARM_PCS_VFP 1\n"
    extra = {
        "arm": ["vadd.f16 q0, q1, q2", "vsdot.s8 q0, q1, q2"],
        "aarch64": [
            "fadd v0.8h, v1.8h, v2.8h",
            "sdot v2.4s, v1.16b, v0.16b",
            "fcmla v1.4s, v0.4s, v2.4s, #90",
            "fadd z0.s, z0.s, z1.s",
            "sqrdmulh z0.h, z0.h, z1.h",
            "fmopa za0.s, p0/m, p1/m, z0.s, z1.s",
        ],
    }
    expected_instructions = [first, second, *extra.get(arch, [])]
    instructions = iter(expected_instructions)

    def driver(
        cc: str, args: list[str], timeout: float, environment: dict[str, str]
    ) -> tuple[ProbeResult, str]:
        assert cc == "cross-cc" and timeout == 4 and environment["LC_ALL"] == "C"
        assert "-march=native" not in args and "-ffast-math" not in args
        if "-dM" in args:
            return OK, macros
        if "-dumpmachine" in args:
            return OK, arch + "-linux-gnu\n"
        if "-fsyntax-only" in args:
            return OK, ""
        assert "-S" in args and args[-2:] == ["-o", "-"] and "-Rpass=loop-vectorize" in args
        source = Path(args[args.index("-S") + 1]).read_text()
        if "forge_simd" not in source:
            assert not any(arg.startswith("-m") for arg in args)
            assert "unsigned *" not in source
            assert ("float *" in source) != ("double *" in source)
            return OK, "remark: vectorized loop (vectorization width: 4)\nforge_loop:\n  ret\n"
        assert "forge_loop" in source
        if "vaddq_f16" in source:
            assert "-march=armv8.2-a+fp16" in args
        if "vdotq_s32" in source:
            assert "-march=armv8.2-a+dotprod" in args
        return OK, "remark: vectorized loop (vectorization width: 4)\n" + asm(next(instructions))

    with patch(RUN, side_effect=driver):
        report = cpu.compiler("cross-cc", timeout=4, extended=True)
    assert report.status == "available" and report.family == "clang" and report.version == "18.0"
    assert (
        report.architecture == arch and report.pointer_bits == 32 and report.data_model == "ILP32"
    )
    assert report.byte_order == "little" and report.tests[1].flags == flags
    if arch == "arm":
        assert report.float_abi == "hard"
    assert [v.precision for v in report.auto_vectorization] == ["fp32", "fp64"]
    assert all(v.vectorized and v.remark for v in report.auto_vectorization)
    for item, expected in zip(report.tests, expected_instructions, strict=True):
        assert item.flags_accepted and item.instruction == expected.split()[0]
        assert item.vectorization and item.feature == cpu.Capability(
            item.feature.name, None, None, compilable=True
        )


def test_rejection_and_missing_instruction() -> None:
    macros = GCC + ABI + "#define __x86_64__ 1\n"
    transcript = [
        (OK, macros),
        (OK, "x86_64-linux-gnu"),
        ({"status": "failed", "exit_code": 1}, ""),
        (OK, ""),
        (OK, asm("ret") + " vfmadd132ps %ymm1, %ymm2, %ymm0\n"),
        (OK, "forge_loop:\n  addps %xmm1, %xmm0\n"),
        (OK, "forge_loop:\n  addsd %xmm1, %xmm0\n"),
    ]
    with patch(RUN, side_effect=transcript):
        report = cpu.compiler()
    assert report.family == "gcc" and report.status == "partial"
    fp32, fp64 = report.auto_vectorization
    assert fp32.instruction == "addps" and fp32.vectorized
    assert fp64.compiled and fp64.vectorized is None and fp64.instruction is None
    rejected, unknown = report.tests
    assert rejected.feature.compilable is False and rejected.flags_accepted is False
    assert unknown.feature.compilable is True and unknown.instruction is None
    assert unknown.reason == "instruction_unconfirmed" and unknown.vectorization is None


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        ({"status": "unavailable", "reason": "tool_missing"}, "tool_missing"),
        ({"status": "failed", "reason": "timeout"}, "timeout"),
        ({"status": "available"}, "malformed_output"),
    ],
)
def test_missing(outcome: ProbeResult, reason: str) -> None:
    with patch(RUN, return_value=(outcome, "")):
        result = cpu.compiler()
    assert result.reason == reason and not result.tests


def test_optional_rejection_preserves_other_evidence() -> None:
    macros = GCC + ABI + "#define __aarch64__ 1\n"
    replies = [
        (OK, macros),
        (OK, "aarch64-linux-gnu"),
        (OK, ""),
        (OK, asm("add v0.4s, v1.4s, v2.4s")),
        (OK, ""),
        (OK, asm("fmla v0.4s, v1.4s, v2.4s")),
        ({"status": "failed", "exit_code": 1}, ""),
        (OK, ""),
        (OK, asm("sdot v0.4s, v1.16b, v2.16b")),
        ({"status": "failed", "reason": "timeout"}, ""),
        (OK, "forge_loop:\n  fadd v0.2d, v1.2d, v2.2d\n"),
    ]
    with patch(RUN, side_effect=replies):
        report = cpu.compiler()
    assert report.status == "partial"
    assert [case.feature.compilable for case in report.tests] == [True, True, False, True]
    assert report.auto_vectorization[0].reason == "timeout"
    assert report.auto_vectorization[1].vectorized is True
