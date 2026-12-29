"""! @brief Compile-only GCC and Clang evidence for an explicit target.
@details FP-C05 compares default driver macros with isolated ISA options.
The generated functions use runtime arguments. No fixture is linked or run.
@see compiler
"""

import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from ..runner import run_probe
from .capabilities import Capability
from .verification import VerificationStatus


@dataclass(frozen=True)
class Compilation:
    """! @brief One intrinsic fixture and an independent auto-vectorization remark.
    @details Only the compilable dimension belongs to this observation.
    A null instruction or remark indicates missing positive evidence.
    """

    feature: Capability
    flags: tuple[str, ...]
    flags_accepted: bool | None
    instruction: str | None
    vectorization: str | None
    reason: str | None


@dataclass(frozen=True)
class Vectorization:
    """! @brief One baseline floating-point addition loop in its own translation unit.
    @details Only a positive compiler diagnostic or packed addition confirms
    vectorization. Absence of either kind of evidence is inconclusive.
    """

    precision: str
    compiled: bool | None
    vectorized: bool | None
    instruction: str | None
    remark: str | None
    reason: str | None


@dataclass(frozen=True)
class CompilerReport:
    """! @brief Target evidence scoped to the requested C compiler."""

    status: VerificationStatus
    reason: str | None
    compiler: str
    family: str | None = None
    version: str | None = None
    target: str | None = None
    architecture: str | None = None
    pointer_bits: int | None = None
    float_abi: str | None = None
    predefined_isa: tuple[str, ...] | None = None
    tests: tuple[Compilation, ...] = ()
    byte_order: str | None = None
    data_model: str | None = None
    scope: str = "compiler_target"
    auto_vectorization: tuple[Vectorization, ...] = ()


# Each intrinsic takes runtime arguments. The loop has its own diagnostic,
# so hand-written intrinsics cannot be mistaken for auto-vectorization.
def _loop(scalar: str) -> str:
    return f"""
void forge_loop({scalar} *restrict d, const {scalar} *restrict a, const {scalar} *restrict b) {{
    for (unsigned i = 0; i < 256; ++i) d[i] = a[i] + b[i];
}}
"""


_NEON = """#include <arm_neon.h>
uint32x4_t forge_simd(uint32x4_t a, uint32x4_t b) { return vaddq_u32(a, b); }
"""
_FMA = """#include <arm_neon.h>
float32x4_t forge_simd(float32x4_t a, float32x4_t b, float32x4_t c) { return vfmaq_f32(c, a, b); }
"""
_FP16 = """#include <arm_neon.h>
float16x8_t forge_simd(float16x8_t a, float16x8_t b) { return vaddq_f16(a, b); }
"""
_DOT = """#include <arm_neon.h>
int32x4_t forge_simd(int32x4_t c, int8x16_t a, int8x16_t b) { return vdotq_s32(c, a, b); }
"""
_AVX2 = """#include <immintrin.h>
__m256i forge_simd(__m256i a, __m256i b) { return _mm256_add_epi32(a, b); }
"""
_XFMA = """#include <immintrin.h>
__m256 forge_simd(__m256 a, __m256 b, __m256 c) { return _mm256_fmadd_ps(a, b, c); }
"""
_EXTENDED = (
    (
        "fcma",
        ("-march=armv8.3-a",),
        """#include <arm_neon.h>
float32x4_t forge_simd(float32x4_t a, float32x4_t b, float32x4_t c) {
    return vcmlaq_rot90_f32(vcmlaq_f32(c,a,b),a,b);
}
""",
        r"fcmla\s+v\d+\.4s",
    ),
    (
        "sve",
        ("-march=armv8-a+sve",),
        """#include <arm_sve.h>
svfloat32_t forge_simd(svfloat32_t a, svfloat32_t b) {
    return svadd_f32_x(svptrue_b32(),a,b);
}
""",
        r"fadd\s+z\d+\.s",
    ),
    (
        "sve2",
        ("-march=armv8-a+sve2",),
        """#include <arm_sve.h>
svint16_t forge_simd(svint16_t a, svint16_t b) { return svqrdmulh_s16(a,b); }
""",
        r"sqrdmulh\s+z\d+\.h",
    ),
    (
        "sme",
        ("-march=armv9-a+sme",),
        """#include <arm_sme.h>
void forge_simd(svbool_t p, svfloat32_t a, svfloat32_t b) __arm_streaming __arm_inout("za") {
    svmopa_za32_f32_m(0,p,p,a,b);
}
""",
        r"fmopa\s+za0\.s",
    ),
)
_CASES = {
    "aarch64": (
        ("neon", ("-march=armv8-a",), _NEON, r"add\s+v\d+\.4s"),
        ("fma", ("-march=armv8-a",), _FMA, r"fmla\s+v\d+\.4s"),
        ("fp16", ("-march=armv8.2-a+fp16",), _FP16, r"fadd\s+v\d+\.8h"),
        ("dotprod", ("-march=armv8.2-a+dotprod",), _DOT, r"sdot\s+v\d+\.4s"),
    ),
    "arm": (
        ("neon", ("-mfpu=neon",), _NEON, r"vadd\.i32\s+q\d+"),
        ("fma", ("-mfpu=neon-vfpv4",), _FMA, r"vfma\.f32\s+q\d+"),
        ("fp16", ("-march=armv8.2-a+fp16", "-mfpu=neon-fp-armv8"), _FP16, r"vadd\.f16\s+q\d+"),
        ("dotprod", ("-march=armv8.2-a+dotprod", "-mfpu=neon-fp-armv8"), _DOT, r"vsdot\.s8\s+q\d+"),
    ),
    "x86_64": (
        ("avx2", ("-mavx2",), _AVX2, r"vpaddd\s+[^\n]*%ymm\d+"),
        ("fma", ("-mavx", "-mfma"), _XFMA, r"vfmadd(?:132|213|231)ps\s+[^\n]*%ymm\d+"),
    ),
}
_ISA = (
    "__ARM_FEATURE_COMPLEX",
    "__ARM_FEATURE_SVE",
    "__ARM_FEATURE_SVE2",
    "__ARM_FEATURE_SME",
    "__ARM_NEON",
    "__ARM_NEON__",
    "__ARM_FEATURE_FMA",
    "__ARM_FEATURE_DOTPROD",
    "__ARM_FEATURE_FP16_VECTOR_ARITHMETIC",
    "__SSE2__",
    "__AVX__",
    "__AVX2__",
    "__FMA__",
    "__AVX512F__",
)


def _invoke(cc: str, args: list[str], timeout: float) -> tuple[str | None, str]:
    try:
        result, text = run_probe(cc, args, timeout, environment={**os.environ, "LC_ALL": "C"})
    except OSError:
        return "execution_error", ""
    if result["status"] == "available":
        return None, text
    if result.get("exit_code", 0) > 0:
        return "rejected", text
    return result.get("reason", "execution_error"), ""


_BASE = ("-std=c11", "-O3", "-fno-fast-math", "-Werror")
_PACKED_ADD = {
    "fp32": r"(?:v?addps|fadd[ \t]+v\d+\.[24]s|vadd\.f32[ \t]+[dq]\d+)",
    "fp64": r"(?:v?addpd|fadd[ \t]+v\d+\.2d)",
}


def _diagnostic(family: str) -> str:
    return "-Rpass=loop-vectorize" if family == "clang" else "-fopt-info-vec-optimized"


def _remark(output: str) -> str | None:
    found = re.search(r"(?:optimized: loop vectorized|remark: vectorized loop)[^\n]*", output)
    return found[0][:180] if found else None


def _vectorize(cc: str, family: str, source: Path, timeout: float, precision: str) -> Vectorization:
    """! @brief Compile a single strict floating-point loop without ISA overrides."""
    scalar = "float" if precision == "fp32" else "double"
    source.write_text(_loop(scalar), encoding="utf-8")
    error, output = _invoke(
        cc, [*_BASE, _diagnostic(family), "-S", str(source), "-o", "-"], timeout
    )
    if error:
        return Vectorization(
            precision, False if error == "rejected" else None, None, None, None, error
        )
    body = re.search(r"(?ms)^_?forge_loop:.*?(?=^[ \t]*\.size\s+_?forge_loop\b|\Z)", output)
    if body is None:
        return Vectorization(precision, None, None, None, None, "malformed_output")
    match = re.search(r"(?im)^[ \t]*(" + _PACKED_ADD[precision] + r")\b", body[0])
    instruction = match[1].split()[0].lower() if match else None
    remark = _remark(output)
    if instruction or remark:
        return Vectorization(precision, True, True, instruction, remark, None)
    return Vectorization(precision, True, None, None, None, "vectorization_unconfirmed")


def _compile(
    cc: str,
    family: str,
    source: Path,
    timeout: float,
    name: str,
    flags: tuple[str, ...],
    code: str,
    pattern: str,
) -> Compilation:
    args = [*_BASE, *flags]
    error, _ = _invoke(cc, [*args, "-x", "c", "-fsyntax-only", os.devnull], timeout)
    accepted = None if error and error != "rejected" else error is None
    instruction = remark = None
    compiled = None
    if error is None:
        source.write_text(code + _loop("unsigned"), encoding="utf-8")
        diagnostic = _diagnostic(family)
        error, output = _invoke(cc, [*args, diagnostic, "-S", str(source), "-o", "-"], timeout)
        if error is None:
            # Restrict mnemonic evidence to the intrinsic function, away from the loop.
            body = re.search(
                r"(?ms)^_?forge_simd:.*?(?=^[ \t]*\.size\s+_?forge_simd\b|^_?forge_loop:|\Z)",
                output,
            )
            if body is None:
                error = "malformed_output"
            else:
                compiled = True
                match = re.search(r"(?im)^[ \t]*(" + pattern + r")\b", body[0])
                if match:
                    instruction = match[1].split()[0].lower()
                else:
                    error = "instruction_unconfirmed"
                remark = _remark(output)
        elif error == "rejected":
            compiled = False
            error = "fixture_rejected"
    elif error == "rejected":
        compiled = False
        error = "flags_rejected"
    return Compilation(
        Capability(name, None, None, compilable=compiled),
        flags,
        accepted,
        instruction,
        remark,
        error,
    )


def compiler(cc: str = "cc", *, extended: bool = False, timeout: float = 10) -> CompilerReport:
    """! @brief Inspect one trusted GCC or Clang driver without executing its output.
    @param extended Include isolated AArch64 ACLE diagnostics.
    @param cc Executable name or path, including a cross-compiler driver.
    @param timeout Per-invocation deadline in seconds.
    @return Compiler target, ABI, isolated flags and generated-code evidence.
    @exception ValueError Deadline outside (0, 60].
    """
    if not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError("Compiler timeout must be positive and at most 60 seconds")
    error, text = _invoke(cc, ["-dM", "-E", "-x", "c", os.devnull], timeout)
    if error:
        return CompilerReport("unavailable" if error == "tool_missing" else "failed", error, cc)
    macros: dict[str, str] = dict(re.findall(r"(?m)^#define (\w+) (.+)$", text))
    if not macros:
        return CompilerReport("failed", "malformed_output", cc)
    family = "clang" if "__clang__" in macros else "gcc" if "__GNUC__" in macros else None
    raw_version = macros.get("__clang_version__") or macros.get("__VERSION__") or ""
    version = raw_version.strip().strip('"').strip() or None
    error, triple = _invoke(cc, ["-dumpmachine"], timeout)
    target = triple.strip() if not error and re.fullmatch(r"[\w.+-]+", triple.strip()) else None
    arch = next((name for name in _CASES if f"__{name}__" in macros), None)
    bits = {"4": 32, "8": 64}.get(macros.get("__SIZEOF_POINTER__", ""))
    order = {"__ORDER_LITTLE_ENDIAN__": "little", "__ORDER_BIG_ENDIAN__": "big"}.get(
        macros.get("__BYTE_ORDER__", "")
    )
    model = (
        {("4", "4", 32): "ILP32", ("4", "8", 64): "LP64", ("4", "4", 64): "LLP64"}.get(
            (macros.get("__SIZEOF_INT__", ""), macros.get("__SIZEOF_LONG__", ""), bits)
        )
        if bits
        else None
    )
    float_abi = None
    if arch == "arm":
        if "__ARM_PCS_VFP" in macros:
            float_abi = "hard"
        elif "__ARM_PCS" in macros or "__SOFTFP__" in macros:
            float_abi = "base_pcs"
    baseline = tuple(key for key in _ISA if key in macros)
    if not family or not arch:
        return CompilerReport(
            "unavailable",
            "unsupported_compiler" if not family else "unsupported_target",
            cc,
            family,
            version,
            target,
            arch,
            bits,
            float_abi,
            baseline,
            byte_order=order,
            data_model=model,
        )
    with TemporaryDirectory(prefix="forge-cc-") as directory:
        tests = tuple(
            _compile(cc, family, Path(directory) / "probe.c", timeout, *case)
            for case in (*_CASES[arch], *(_EXTENDED if extended and arch == "aarch64" else ()))
        )
        loops = tuple(
            _vectorize(cc, family, Path(directory) / f"{precision}.c", timeout, precision)
            for precision in ("fp32", "fp64")
        )
    status: VerificationStatus = "available"
    if (
        not target
        or not bits
        or not version
        or any(t.reason for t in tests)
        or any(v.reason for v in loops)
    ):
        status = "partial"
    if all(t.feature.compilable is None for t in tests) and all(v.compiled is None for v in loops):
        status = "failed"
    return CompilerReport(
        status,
        error or ("incomplete_evidence" if status != "available" else None),
        cc,
        family,
        version,
        target,
        arch,
        bits,
        float_abi,
        baseline,
        tests,
        auto_vectorization=loops,
        byte_order=order,
        data_model=model,
    )
