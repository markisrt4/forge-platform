"""Read-only Linux and Android resource measurements from procfs and sysfs."""

import os
import time
from pathlib import Path
from typing import Callable

from .models import (
    SCHEMA_VERSION,
    Availability,
    CpuSnapshot,
    MemorySnapshot,
    PerformanceSnapshot,
    ProcessSnapshot,
    ThermalSensor,
    ThermalSnapshot,
)


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def _nonnegative(value: str) -> int | None:
    try:
        number = int(value)
    except ValueError:
        return None
    return number if number >= 0 else None


def _kib_values(text: str | None) -> dict[str, int]:
    values: dict[str, int] = {}
    for line in (text or "").splitlines():
        key, separator, rest = line.partition(":")
        fields = rest.split()
        if separator and len(fields) == 2 and fields[1] == "kB":
            number = _nonnegative(fields[0])
            if number is not None:
                values[key] = number * 1024
    return values


def _sysconf(name: str) -> int | None:
    try:
        value = os.sysconf(name)
    except (AttributeError, OSError, ValueError):
        return None
    return value if isinstance(value, int) and value > 0 else None


def _affinity_count() -> int | None:
    if not hasattr(os, "sched_getaffinity"):
        return None
    try:
        return len(os.sched_getaffinity(0)) or None
    except OSError:
        return None


class LinuxPerformanceBackend:
    """Collect host and selected-process metrics without elevated permissions."""

    def __init__(
        self,
        proc_root: Path = Path("/proc"),
        sys_root: Path = Path("/sys"),
        *,
        clock: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        self.proc_root = proc_root
        self.sys_root = sys_root
        self.clock = clock

    def cpu(self) -> CpuSnapshot:
        logical_count = os.cpu_count()
        affinity_count = _affinity_count()
        text = _read(self.proc_root / "stat")
        status: Availability
        for line in (text or "").splitlines():
            fields = line.split()
            if not fields or fields[0] != "cpu":
                continue
            counters = [_nonnegative(field) for field in fields[1:9]]
            if len(counters) >= 4 and all(value is not None for value in counters):
                valid = [value for value in counters if value is not None]
                # guest and guest_nice are already included in user/nice.
                total = sum(valid)
                idle = valid[3] + (valid[4] if len(valid) > 4 else 0)
                status = (
                    "available"
                    if logical_count is not None and affinity_count is not None
                    else "partial"
                )
                reason = None if status == "available" else "CPU topology incomplete"
                return CpuSnapshot(status, logical_count, affinity_count, total, idle, reason)
            break
        status = (
            "partial" if logical_count is not None or affinity_count is not None else "unavailable"
        )
        return CpuSnapshot(
            status, logical_count, affinity_count, None, None, "CPU counters unavailable"
        )

    def memory(self) -> MemorySnapshot:
        values = _kib_values(_read(self.proc_root / "meminfo"))
        metrics = tuple(
            values.get(key) for key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")
        )
        total, available, swap_total, swap_free = metrics
        if all(value is not None for value in metrics):
            return MemorySnapshot("available", total, available, swap_total, swap_free)
        status: Availability = (
            "partial" if any(value is not None for value in metrics) else "unavailable"
        )
        return MemorySnapshot(
            status, total, available, swap_total, swap_free, "Memory counters incomplete"
        )

    def thermal(self) -> ThermalSnapshot:
        root = self.sys_root / "class" / "thermal"
        try:
            zones = sorted(root.glob("thermal_zone*"))
        except OSError:
            zones = []
        sensors: list[ThermalSensor] = []
        missing = False
        for zone in zones:
            raw = _read(zone / "temp")
            try:
                temperature = int(raw.strip()) / 1000 if raw is not None else None
            except ValueError:
                temperature = None
            if temperature is None:
                missing = True
                continue
            name = _read(zone / "type")
            sensors.append(ThermalSensor(zone.name, name.strip() if name else None, temperature))
        if not sensors:
            return ThermalSnapshot("unavailable", (), "No readable thermal zones")
        return ThermalSnapshot(
            "partial" if missing else "available",
            tuple(sensors),
            "Some thermal zones unavailable" if missing else None,
        )

    def process(self, pid: int) -> ProcessSnapshot:
        if pid <= 0:
            raise ValueError("PID must be positive")
        root = self.proc_root / str(pid)
        raw = _read(root / "stat")
        # comm can contain spaces and closing parentheses. The final ')' terminates it.
        fields = raw.rpartition(")")[2].split() if raw and ")" in raw else []
        ticks = _sysconf("SC_CLK_TCK")
        pages = _sysconf("SC_PAGE_SIZE")
        start: int | None = None
        cpu_seconds: float | None = None
        rss: int | None = None
        threads: int | None = None
        if len(fields) >= 22:
            # fields[0] is field 3 (state) in the kernel format.
            user = _nonnegative(fields[11])
            system = _nonnegative(fields[12])
            threads = _nonnegative(fields[17])
            start = _nonnegative(fields[19])
            resident = _nonnegative(fields[21])
            if user is not None and system is not None and ticks is not None:
                cpu_seconds = (user + system) / ticks
            if resident is not None and pages is not None:
                rss = resident * pages
        peak = _kib_values(_read(root / "status")).get("VmHWM")
        values = (start, cpu_seconds, rss, peak, threads)
        if all(value is not None for value in values):
            return ProcessSnapshot("available", pid, start, cpu_seconds, rss, peak, threads)
        status: Availability = (
            "partial" if any(value is not None for value in values) else "unavailable"
        )
        return ProcessSnapshot(
            status, pid, start, cpu_seconds, rss, peak, threads, "Process counters incomplete"
        )

    def snapshot(self, pid: int | None = None) -> PerformanceSnapshot:
        start = self.clock()
        cpu = self.cpu()
        memory = self.memory()
        thermal = self.thermal()
        process = self.process(os.getpid() if pid is None else pid)
        return PerformanceSnapshot(
            SCHEMA_VERSION,
            "linux-procfs",
            start,
            self.clock() - start,
            cpu,
            memory,
            thermal,
            process,
        )
