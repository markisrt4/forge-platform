"""! @brief Shared CPU layout records."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CpuCore:
    """! @brief Describe a logical CPU and physical topology identifiers."""

    cpu: int
    package_id: int | None
    core_id: int | None
    cluster_id: int | None
    capacity: int | None
    thread_siblings: tuple[int, ...] | None = None


@dataclass(frozen=True)
class FrequencyPolicy:
    """! @brief Describe CPU frequency limits in kHz and governor."""

    name: str
    cpus: tuple[int, ...] | None
    current_khz: int | None
    minimum_khz: int | None
    maximum_khz: int | None
    governor: str | None


@dataclass(frozen=True)
class CpuTopology:
    """! @brief Describe visible CPU masks, cores and frequency policies."""

    possible: tuple[int, ...] | None
    present: tuple[int, ...] | None
    online: tuple[int, ...] | None
    cores: tuple[CpuCore, ...]
    policies: tuple[FrequencyPolicy, ...]
