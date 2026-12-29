"""! @brief Process ABI evidence independent of the kernel machine name."""

import platform
import struct
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ProcessABI:
    """! @brief Kernel machine, process ISA and ELF data model."""

    kernel_architecture: str | None
    process_architecture: str | None
    pointer_bits: int | None
    byte_order: str | None
    source: str | None


def _elf(proc: Path) -> tuple[str | None, int, str] | None:
    try:
        with (proc / "self/exe").open("rb") as executable:
            header = executable.read(20)
    except OSError:
        return None
    if len(header) != 20 or header[:4] != b"\x7fELF" or header[6] != 1:
        return None
    if header[4] not in (1, 2) or header[5] not in (1, 2):
        return None
    bits = 32 if header[4] == 1 else 64
    order = "little" if header[5] == 1 else "big"
    machine = struct.unpack_from("<H" if order == "little" else ">H", header, 18)[0]
    # EM_X86_64 and EM_AARCH64 also allow ELFCLASS32 (ILP32).
    arch = {3: "i386", 40: "arm", 62: "x86_64", 183: "aarch64"}.get(machine)
    if bits == 64 and arch in ("arm", "i386"):
        return None
    return arch, bits, order


def process_abi(proc: Path = Path("/proc"), *, machine: str | None = None) -> ProcessABI:
    """! @brief Resolve ISA from e_machine and word size independently from EI_CLASS.
    @param proc Procfs root containing self/exe.
    @param machine Optional synthetic ISA override.
    @return ABI evidence with unknown fields when ambiguous.
    """
    kernel = platform.machine() or None
    live = proc == Path("/proc")
    elf = _elf(proc) if machine is None or not live else None
    if machine is not None:
        arch = machine.lower()
        wide = arch in ("aarch64", "arm64", "aarch64_be", "x86_64", "amd64")
        narrow = arch.startswith("armv") or arch in ("arm", "armhf", "arm32", "i386", "i686", "x86")
        bits = 64 if wide else 32 if narrow else None
        order = "big" if arch in ("aarch64_be", "armv7b") else "little"
        if elf and (elf[0] == arch or (arch == "arm64" and elf[0] == "aarch64")):
            _, bits, order = elf
        return ProcessABI(kernel, arch or None, bits, order if bits else None, "override")
    if elf:
        return ProcessABI(kernel, *elf, "elf")
    if not live:
        return ProcessABI(kernel, None, None, None, None)
    # The interpreter build target distinguishes compat userspace from ILP32.
    target = str(getattr(sys.implementation, "_multiarch", "")).split("-")[0]
    bits = struct.calcsize("P") * 8
    if target in ("x86_64", "i386", "i686", "aarch64", "aarch64_be", "arm") or target.startswith(
        "armv"
    ):
        return ProcessABI(kernel, target, bits, sys.byteorder, "interpreter")
    if (
        kernel
        and bits == 64
        and kernel.lower() in ("x86_64", "amd64", "aarch64", "arm64", "aarch64_be")
    ):
        return ProcessABI(kernel, kernel.lower(), bits, sys.byteorder, "kernel")
    return ProcessABI(kernel, None, bits, sys.byteorder, None)
