"""! @brief OS-advertised instruction sets, independent of execution qualification."""

import struct
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from .abi import ProcessABI, process_abi
from .inventory import _records

AT_HWCAP = 16
AT_HWCAP2 = 26
MaskReader = Callable[[int], int | None]


@dataclass(frozen=True)
class Capability:
    """! @brief Independent evidence dimensions for one instruction family."""

    name: str
    detected: bool | None
    source: str | None
    compilable: bool | None = None
    executable: bool | None = None
    utilized: bool | None = None
    qualified: bool | None = None


@dataclass(frozen=True)
class Capabilities:
    """! @brief Process architecture, raw auxiliary vector masks and feature evidence."""

    architecture: str | None
    hwcap: int | None
    hwcap2: int | None
    features: tuple[Capability, ...] | None
    abi: ProcessABI | None = None
    hwcap_source: str | None = None
    hwcap2_source: str | None = None


# Linux UAPI asm/hwcap.h bit positions and corresponding cpuinfo tokens.
_ARM64 = {
    "fp": (AT_HWCAP, 0, "fp"),
    "asimd": (AT_HWCAP, 1, "asimd"),
    "fp16_scalar": (AT_HWCAP, 9, "fphp"),
    "fp16": (AT_HWCAP, 10, "asimdhp"),
    "fcma": (AT_HWCAP, 14, "fcma"),
    "dotprod": (AT_HWCAP, 20, "asimddp"),
    "sve": (AT_HWCAP, 22, "sve"),
    "sve2": (AT_HWCAP2, 1, "sve2"),
    "i8mm": (AT_HWCAP2, 13, "i8mm"),
    "bf16": (AT_HWCAP2, 14, "bf16"),
    "sme": (AT_HWCAP2, 23, "sme"),
}
_ARM32 = {
    "fp": (AT_HWCAP, 6, "vfp"),
    "neon": (AT_HWCAP, 12, "neon"),
    "fma": (AT_HWCAP, 16, "vfpv4"),
    "fp16": (AT_HWCAP, 23, "asimdhp"),
    "dotprod": (AT_HWCAP, 24, "asimddp"),
}
_X86 = {
    "sse": "sse",
    "sse2": "sse2",
    "sse3": "pni",
    "ssse3": "ssse3",
    "sse4.1": "sse4_1",
    "sse4.2": "sse4_2",
    "avx": "avx",
    "avx2": "avx2",
    "fma": "fma",
}


def _getauxval(tag: int) -> int | None:
    try:
        import ctypes

        lookup = ctypes.CDLL(None, use_errno=True).getauxval
        lookup.argtypes = [ctypes.c_ulong]
        lookup.restype = ctypes.c_ulong
        previous = ctypes.set_errno(0)
        try:
            value = lookup(tag)
            return None if ctypes.get_errno() else int(value)
        finally:
            ctypes.set_errno(previous)
    except (ImportError, AttributeError, OSError):
        return None


def _auxv(proc: Path, abi: ProcessABI) -> dict[int, int]:
    if abi.pointer_bits not in (32, 64) or abi.byte_order is None:
        return {}
    try:
        data = (proc / "self/auxv").read_bytes()
    except OSError:
        return {}
    endian = "<" if abi.byte_order == "little" else ">"
    pair = struct.Struct(endian + ("II" if abi.pointer_bits == 32 else "QQ"))
    if len(data) % pair.size:
        return {}
    result: dict[int, int] = {}
    for tag, value in pair.iter_unpack(data):
        if tag == 0:
            return result
        if tag in (AT_HWCAP, AT_HWCAP2):
            result[tag] = value
    return {}


def _flags(proc: Path, field: str) -> set[str]:
    # Avoid taking a union across heterogeneous processors.
    rows = [row for row in _records(proc) if field in row or "processor" in row]
    return (
        set.intersection(*(set(row.get(field, "").lower().split()) for row in rows))
        if rows
        else set()
    )


def _read_mask(reader: MaskReader, tag: int) -> int | None:
    try:
        value = reader(tag)
    except (OSError, KeyError):
        return None
    return value if value is not None and value >= 0 else None


def _advertised(name: str, present: bool) -> Capability:
    return Capability(name, True if present else None, "cpuinfo" if present else None)


def _arm(proc: Path, wide: bool, reader: MaskReader) -> tuple[Capability, ...]:
    flags = _flags(proc, "Features")
    features = {}
    for name, (tag, bit, token) in (_ARM64 if wide else _ARM32).items():
        mask = reader(tag)
        if mask is None:
            features[name] = _advertised(name, token in flags)
        else:
            source = "AT_HWCAP" if tag == AT_HWCAP else "AT_HWCAP2"
            features[name] = Capability(name, bool(mask & (1 << bit)), source)
    if wide:
        features["neon"] = replace(features["asimd"], name="neon")
        # AArch64 FP includes fused operations. There is no separate FMA bit.
        fp = features["fp"]
        features["fma"] = Capability("fma", fp.detected, "architecture" if fp.source else None)
    else:
        for name in _ARM64.keys() - _ARM32.keys() - {"asimd"}:
            features[name] = Capability(name, None, None)
    return tuple(features[name] for name in sorted(features))


def capabilities(
    proc: Path = Path("/proc"),
    *,
    machine: str | None = None,
    reader: MaskReader | None = None,
) -> Capabilities:
    """! @brief Discover advertised features for the process ABI.
    @param proc Procfs root for auxiliary vector and cpuinfo.
    @param machine Explicit process architecture for fixtures or cross inspection.
    @param reader Optional AT_* tag lookup, returning None for unavailable evidence.
    @return Detection evidence without execution or library utilization claims.
    """
    abi = process_abi(proc, machine=machine)
    arch = abi.process_architecture or ""
    wide = arch in {"aarch64", "arm64", "aarch64_be"}
    if wide or arch in {"arm", "arm32", "armhf"} or arch.startswith("armv"):
        masks: dict[int, int | None] = {}
        sources: dict[int, str | None] = {}
        fallback = None
        live = proc == Path("/proc")
        for tag in (AT_HWCAP, AT_HWCAP2):
            value = None
            mechanism = None
            if reader is not None:
                value = _read_mask(reader, tag)
                mechanism = "injected"
            elif not live or machine is None:
                if live:
                    value = _read_mask(_getauxval, tag)
                    mechanism = "getauxval"
                if value is None:
                    if fallback is None:
                        fallback = _auxv(proc, abi)
                    value = fallback.get(tag)
                    mechanism = "procfs"
            masks[tag] = value
            sources[tag] = mechanism if value is not None else None
        return Capabilities(
            arch,
            masks[AT_HWCAP],
            masks[AT_HWCAP2],
            _arm(proc, wide, masks.get),
            abi,
            sources[AT_HWCAP],
            sources[AT_HWCAP2],
        )
    if arch in {"x86_64", "amd64", "i386", "i686", "x86"}:
        flags = _flags(proc, "flags")
        tokens = dict(_X86)
        for suffix in (
            "f",
            "dq",
            "ifma",
            "pf",
            "er",
            "cd",
            "bw",
            "vl",
            "vbmi",
            "_vbmi2",
            "_vnni",
            "_bitalg",
            "_vpopcntdq",
            "_4vnniw",
            "_4fmaps",
            "_vp2intersect",
            "_bf16",
            "_fp16",
        ):
            tokens["avx512" + suffix] = "avx512" + suffix
        features = tuple(
            _advertised(name, token in flags or name in flags)
            for name, token in sorted(tokens.items())
        )
        return Capabilities(arch, None, None, features, abi)
    return Capabilities(arch or None, None, None, None, abi)
