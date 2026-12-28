"""Versioned platform resource measurement contracts."""

from dataclasses import dataclass
from typing import Literal

Availability = Literal["available", "partial", "unavailable"]
SCHEMA_VERSION = 1
Category = Literal[
    "cpu", "topology", "memory", "thermal", "process", "cgroup", "load", "psi", "tree"
]
CATEGORIES: tuple[Category, ...] = (
    "cpu",
    "topology",
    "memory",
    "thermal",
    "process",
    "cgroup",
    "load",
    "psi",
)
ALL_CATEGORIES: tuple[Category, ...] = (
    *CATEGORIES,
    "tree",
)


@dataclass(frozen=True)
class CpuCore:
    cpu: int
    package_id: int | None
    core_id: int | None
    cluster_id: int | None
    capacity: int | None
    thread_siblings: tuple[int, ...] | None = None


@dataclass(frozen=True)
class FrequencyPolicy:
    name: str
    cpus: tuple[int, ...] | None
    current_khz: int | None
    minimum_khz: int | None
    maximum_khz: int | None
    governor: str | None


@dataclass(frozen=True)
class CpuTopology:
    possible: tuple[int, ...] | None
    present: tuple[int, ...] | None
    online: tuple[int, ...] | None
    cores: tuple[CpuCore, ...]
    policies: tuple[FrequencyPolicy, ...]


@dataclass(frozen=True)
class CgroupSnapshot:
    status: Availability
    mode: Literal["v1", "v2", "hybrid"] | None = None
    quota_cpus: float | None = None
    cpuset: tuple[int, ...] | None = None
    memory_limit_bytes: int | None = None
    memory_current_bytes: int | None = None
    swap_limit_bytes: int | None = None
    swap_current_bytes: int | None = None
    memsw_limit_bytes: int | None = None
    memsw_current_bytes: int | None = None
    reason: str | None = None
    memory_headroom_bytes: int | None = None


@dataclass(frozen=True)
class LoadAverage:
    one: float
    five: float
    fifteen: float


@dataclass(frozen=True)
class Pressure:
    resource: str
    scope: Literal["some", "full"]
    avg10: float
    avg60: float
    avg300: float
    total_us: int


@dataclass(frozen=True)
class ThermalReading:
    zone: str
    name: str | None
    raw: int
    kind: Literal["temperature", "sentinel", "bcl", "hardware_trip"]


@dataclass(frozen=True)
class CpuSnapshot:
    status: Availability
    logical_count: int | None
    affinity_count: int | None
    total_ticks: int | None
    idle_ticks: int | None
    reason: str | None = None
    affinity: tuple[int, ...] | None = None
    effective_cpus: float | None = None


@dataclass(frozen=True)
class MemorySnapshot:
    status: Availability
    total_bytes: int | None
    available_bytes: int | None
    swap_total_bytes: int | None
    swap_free_bytes: int | None
    reason: str | None = None


@dataclass(frozen=True)
class ThermalSensor:
    zone: str
    name: str | None
    temperature_celsius: float


@dataclass(frozen=True)
class ThermalSnapshot:
    status: Availability
    sensors: tuple[ThermalSensor, ...]
    reason: str | None = None
    readings: tuple[ThermalReading, ...] = ()
    maximum_celsius: float | None = None
    mean_celsius: float | None = None


@dataclass(frozen=True)
class ProcessSnapshot:
    status: Availability
    pid: int
    start_ticks: int | None
    cpu_seconds: float | None
    rss_bytes: int | None
    peak_rss_bytes: int | None
    threads: int | None
    reason: str | None = None


@dataclass(frozen=True)
class TreeMember:
    process: ProcessSnapshot
    parent_pid: int
    read_bytes: int | None
    write_bytes: int | None


@dataclass(frozen=True)
class ProcessTree:
    status: Availability
    root_pid: int
    members: tuple[TreeMember, ...]
    cpu_seconds: float | None = None
    summed_rss_bytes: int | None = None
    summed_peak_rss_bytes: int | None = None
    threads: int | None = None
    read_bytes: int | None = None
    write_bytes: int | None = None
    reason: str | None = None


@dataclass(frozen=True)
class TreeDelta:
    matched: int
    disappeared: int
    appeared: int
    cpu_percent: float | None
    read_bytes: int | None
    write_bytes: int | None
    partial: bool


@dataclass(frozen=True)
class PerformanceSnapshot:
    schema_version: int
    backend: str
    monotonic_ns: int
    collection_ns: int
    cpu: CpuSnapshot
    memory: MemorySnapshot
    thermal: ThermalSnapshot
    process: ProcessSnapshot
    topology: CpuTopology | None = None
    cgroup: CgroupSnapshot | None = None
    load: LoadAverage | None = None
    psi: tuple[Pressure, ...] = ()
    categories: tuple[Category, ...] = ()
    tree: ProcessTree | None = None


@dataclass(frozen=True)
class PerformanceDelta:
    schema_version: int
    elapsed_seconds: float
    cpu_busy_percent: float | None
    process_cpu_percent: float | None
    process_rss_change_bytes: int | None
    tree: TreeDelta | None = None
