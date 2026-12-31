"""! @brief Read-only logical CPU identity and extended layout discovery."""

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from .._kernel import _nonnegative, _read, number
from .abi import ProcessABI, process_abi
from .layout import observer_affinity, topology
from .models import CpuTopology


@dataclass(frozen=True)
class CpuIdentity:
    """! @brief One cpuinfo record with raw architecture identifiers."""

    cpu: int | None
    vendor: str | None
    model: str | None
    implementer: str | None
    architecture: str | None
    variant: str | None
    part: str | None
    revision: str | None
    microarchitecture: str | None
    family: str | None = None
    model_id: str | None = None
    stepping: str | None = None


class IdentityState(str, Enum):
    """! @brief Completeness of deployment evidence across all visible processors."""

    COMPLETE = "complete"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class CpuInventory:
    """! @brief Machine architecture and visible processor identities."""

    architecture: str | None
    processors: tuple[CpuIdentity, ...] | None
    abi: ProcessABI | None = None
    guest: bool = False


@dataclass(frozen=True)
class HardwareLimits:
    """! @brief Hardware frequency range keyed by cpufreq policy name."""

    name: str
    minimum_khz: int | None
    maximum_khz: int | None


@dataclass(frozen=True)
class CpuLayout:
    """! @brief Layout with independent observer and hardware constraints."""

    topology: CpuTopology
    affinity: tuple[int, ...] | None
    hardware_limits: tuple[HardwareLimits, ...] | None


def _records(proc: Path) -> list[dict[str, str]]:
    records = []
    for block in re.split(r"\n\s*\n", _read(proc / "cpuinfo") or ""):
        fields = {}
        for line in block.splitlines():
            key, sep, value = line.partition(":")
            if sep and value.strip():
                fields[key.strip()] = value.strip()
        if fields:
            records.append(fields)
    return records


# MIDR_EL1 Implementer values, independent of the SoC brand.
_IMPLEMENTERS = {
    "0x41": "Arm",
    "0x42": "Broadcom",
    "0x43": "Cavium",
    "0x4e": "NVIDIA",
    "0x51": "Qualcomm",
    "0x53": "Samsung",
    "0x61": "Apple",
    "0xc0": "Ampere",
}
_ARM_PARTS = {
    "0xd03": "Cortex-A53",
    "0xd05": "Cortex-A55",
    "0xd08": "Cortex-A72",
    "0xd0b": "Cortex-A76",
}


def _identity(row: dict[str, str]) -> CpuIdentity:
    implementer = row.get("CPU implementer")
    part = row.get("CPU part")
    vendor = _IMPLEMENTERS.get((implementer or "").lower())
    return CpuIdentity(
        _nonnegative(row.get("processor", "")),
        row.get("vendor_id") or vendor,
        row.get("model name") or row.get("Processor") or row.get("model"),
        implementer,
        row.get("CPU architecture"),
        row.get("CPU variant"),
        part,
        row.get("CPU revision"),
        _ARM_PARTS.get((part or "").lower()) if vendor == "Arm" else None,
        row.get("cpu family"),
        row.get("model"),
        row.get("stepping"),
    )


def detect(proc: Path = Path("/proc"), *, machine: str | None = None) -> CpuInventory:
    """! @brief Read machine and processor metadata without inferring ISA support.
    @param proc Procfs root directory.
    @param machine Optional machine architecture override.
    @return CPU inventory containing architecture, processor identities and process ABI.
    """
    records = _records(proc)
    rows = [
        _identity(row)
        for row in records
        if row.keys()
        & {"processor", "Processor", "model name", "vendor_id", "CPU implementer", "CPU part"}
    ]
    rows.sort(key=lambda item: (item.cpu is None, item.cpu or 0))
    abi = process_abi(proc, machine=machine)
    return CpuInventory(
        (abi.kernel_architecture if machine is None else machine) or None,
        tuple(rows) or None,
        abi,
        any("hypervisor" in row.get("flags", "").split() for row in records)
        or any("Hypervisor vendor" in row for row in records),
    )


def discover_topology(sys: Path = Path("/sys"), proc: Path = Path("/proc")) -> CpuLayout:
    """! @brief Extend lightweight layout discovery with hardware limits in kHz.
    @param sys Sysfs root directory.
    @param proc Procfs root directory used for affinity fallback.
    @return CPU topology, observer affinity and hardware frequency limits.
    """
    layout = topology(sys)
    root = sys / "devices/system/cpu/cpufreq"
    limits = tuple(
        HardwareLimits(
            policy.name,
            number(root / policy.name / "cpuinfo_min_freq"),
            number(root / policy.name / "cpuinfo_max_freq"),
        )
        for policy in layout.policies
    )
    return CpuLayout(layout, observer_affinity(proc), limits or None)
