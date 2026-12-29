"""! @brief Read-only logical CPU identity and extended layout discovery."""

import platform
import re
from dataclasses import dataclass
from pathlib import Path

from .._kernel import _nonnegative, _read, number
from .layout import observer_affinity, topology
from .models import CpuTopology


@dataclass(frozen=True)
class CpuIdentity:
    """! @brief One cpuinfo record with raw ARM identifiers."""

    cpu: int | None
    vendor: str | None
    model: str | None
    implementer: str | None
    architecture: str | None
    variant: str | None
    part: str | None
    revision: str | None
    microarchitecture: str | None


@dataclass(frozen=True)
class CpuInventory:
    """! @brief Machine architecture and visible processor identities."""

    architecture: str | None
    processors: tuple[CpuIdentity, ...] | None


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


def _identity(row: dict[str, str]) -> CpuIdentity:
    implementer = row.get("CPU implementer")
    part = row.get("CPU part")
    arm = (implementer or "").lower() == "0x41"
    known = {"0xd08": "Cortex-A72", "0xd0b": "Cortex-A76"}
    return CpuIdentity(
        _nonnegative(row.get("processor", "")),
        row.get("vendor_id") or ("Arm" if arm else None),
        row.get("model name") or row.get("Processor") or row.get("model"),
        implementer,
        row.get("CPU architecture"),
        row.get("CPU variant"),
        part,
        row.get("CPU revision"),
        known.get((part or "").lower()) if arm else None,
    )


def detect(proc: Path = Path("/proc"), *, machine: str | None = None) -> CpuInventory:
    """! @brief Read machine and processor metadata without inferring ISA support."""
    rows = [
        _identity(row)
        for row in _records(proc)
        if row.keys()
        & {"processor", "Processor", "model name", "vendor_id", "CPU implementer", "CPU part"}
    ]
    rows.sort(key=lambda item: (item.cpu is None, item.cpu or 0))
    return CpuInventory(
        (platform.machine() if machine is None else machine) or None, tuple(rows) or None
    )


def discover_topology(sys: Path = Path("/sys"), proc: Path = Path("/proc")) -> CpuLayout:
    """! @brief Extend lightweight layout discovery with hardware limits in kHz."""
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
