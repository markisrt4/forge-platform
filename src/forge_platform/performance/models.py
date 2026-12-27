"""Versioned platform resource measurement contracts."""

from dataclasses import dataclass
from typing import Literal

Availability = Literal["available", "partial", "unavailable"]
SCHEMA_VERSION = 1


@dataclass(frozen=True)
class CpuSnapshot:
    status: Availability
    logical_count: int | None
    affinity_count: int | None
    total_ticks: int | None
    idle_ticks: int | None
    reason: str | None = None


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
class PerformanceSnapshot:
    schema_version: int
    backend: str
    monotonic_ns: int
    collection_ns: int
    cpu: CpuSnapshot
    memory: MemorySnapshot
    thermal: ThermalSnapshot
    process: ProcessSnapshot


@dataclass(frozen=True)
class PerformanceDelta:
    schema_version: int
    elapsed_seconds: float
    cpu_busy_percent: float | None
    process_cpu_percent: float | None
    process_rss_change_bytes: int | None
