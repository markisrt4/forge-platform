"""! @brief Linux x86-64 CPUID and XCR0 execution requirements."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Registers:
    """! @brief CPUID leaf 1, leaf 7 subleaves 0 and 1, and optional XCR0."""

    ecx1: int
    edx1: int
    ebx7: int
    ecx7: int
    edx7: int
    eax71: int
    xcr0: int | None


def parse_registers(output: str) -> Registers | None:
    """! @brief Reject malformed frames and inconsistent XGETBV availability.
    @param output Complete native helper output frame.
    @return Parsed registers, or None for malformed or inconsistent output.
    """
    if not re.fullmatch(r"forge-x86-64-v1(?: [0-9a-f]{8}){6} (?:-|[0-9a-f]{16})\n", output):
        return None
    _, *fields, state = output.split()
    ecx, edx, b7, c7, d7, a71 = (int(field, 16) for field in fields)
    enabled = (ecx & (3 << 26)) == (3 << 26)
    if enabled != (state != "-"):
        return None
    return Registers(ecx, edx, b7, c7, d7, a71, int(state, 16) if enabled else None)


# CPUID register fields follow the Intel SDM leaf 01H and 07H bit numbering.
_BITS = {
    "sse": ("edx1", 25),
    "sse2": ("edx1", 26),
    "sse3": ("ecx1", 0),
    "ssse3": ("ecx1", 9),
    "sse4.1": ("ecx1", 19),
    "sse4.2": ("ecx1", 20),
    "avx": ("ecx1", 28),
    "fma": ("ecx1", 12),
    "avx2": ("ebx7", 5),
    "avx512f": ("ebx7", 16),
    "avx512dq": ("ebx7", 17),
    "avx512ifma": ("ebx7", 21),
    "avx512pf": ("ebx7", 26),
    "avx512er": ("ebx7", 27),
    "avx512cd": ("ebx7", 28),
    "avx512bw": ("ebx7", 30),
    "avx512vl": ("ebx7", 31),
    "avx512vbmi": ("ecx7", 1),
    "avx512_vbmi2": ("ecx7", 6),
    "avx512_vnni": ("ecx7", 11),
    "avx512_bitalg": ("ecx7", 12),
    "avx512_vpopcntdq": ("ecx7", 14),
    "avx512_4vnniw": ("edx7", 2),
    "avx512_4fmaps": ("edx7", 3),
    "avx512_vp2intersect": ("edx7", 8),
    "avx512_fp16": ("edx7", 23),
    "avx512_bf16": ("eax71", 5),
}


def advertised(registers: Registers, name: str) -> bool:
    """! @brief Read a single CPUID advertisement independently of OS support.
    @param registers Observed CPUID and optional XCR0 registers.
    @param name Recognized CPU feature name.
    @return Whether the corresponding CPUID feature bit is set.
    """
    field, bit = _BITS[name]
    return bool(getattr(registers, field) & (1 << bit))


def executable(registers: Registers, name: str) -> bool:
    """! @brief Require XMM/YMM and, for AVX-512, opmask and both ZMM state components.
    @param registers Observed CPUID and optional XCR0 registers.
    @param name Recognized CPU feature name.
    @return Whether the required hardware and OS state conditions are met.
    """
    if not advertised(registers, name) or not advertised(registers, "sse"):
        return False
    if name.startswith(("sse", "ssse")):
        # Linux x86-64 preserves XMM registers even without XSAVE.
        return name == "sse" or advertised(registers, "sse2")
    state = registers.xcr0 or 0
    if not advertised(registers, "avx") or state & 0x06 != 0x06:
        return False
    if name.startswith("avx512"):
        return advertised(registers, "avx512f") and state & 0xE6 == 0xE6
    return True
