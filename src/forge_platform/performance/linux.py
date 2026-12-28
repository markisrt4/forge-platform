"""! @brief Read-only Linux and Android resource measurements from procfs and sysfs."""

import os
import time
from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path

from . import cgroups, discovery, qualcomm, tree
from .counters import _nonnegative, _read, cpu_list
from .models import (
    ALL_CATEGORIES,
    CATEGORIES,
    SCHEMA_VERSION,
    Availability,
    Category,
    CpuSnapshot,
    MemorySnapshot,
    PerformanceSnapshot,
    ProcessSnapshot,
    ProcessTree,
    ThermalSensor,
    ThermalSnapshot,
)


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


class LinuxPerformanceBackend:
    """! @brief Collect host and selected-process metrics without elevated permissions.
    """

    def __init__(
        self,
        proc_root: Path = Path("/proc"),
        sys_root: Path = Path("/sys"),
        *,
        clock: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        """! @brief Initialize measurement sources and monotonic clock.
        @param self Current measurement provider instance.
        @param proc_root Configurable procfs root.
        @param sys_root Configurable sysfs root.
        @param clock Monotonic clock returning nanoseconds.
        """
        self.proc_root = proc_root
        self.sys_root = sys_root
        self.clock = clock

    def cpu(self) -> CpuSnapshot:
        """! @brief Collect observer CPU counters and affinity.
        @param self Current configuration or measurement provider instance.
        @return CPU counters and availability.
        """
        logical_count = os.cpu_count()
        try:
            affinity = tuple(sorted(os.sched_getaffinity(0))) or None
        except (OSError, AttributeError):
            affinity = None
        if affinity is None:
            for row in (_read(self.proc_root / "self/status") or "").splitlines():
                if row.startswith("Cpus_allowed_list:"):
                    affinity = cpu_list(row.partition(":")[2])
        affinity_count = len(affinity) if affinity else None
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
                return CpuSnapshot(
                    status,
                    logical_count,
                    affinity_count,
                    total,
                    idle,
                    reason,
                    affinity,
                    affinity_count or logical_count,
                )
            break
        status = (
            "partial" if logical_count is not None or affinity_count is not None else "unavailable"
        )
        return CpuSnapshot(
            status,
            logical_count,
            affinity_count,
            None,
            None,
            "CPU counters unavailable",
            affinity,
            affinity_count or logical_count,
        )

    def memory(self) -> MemorySnapshot:
        """! @brief Collect physical memory and swap counters.
        @param self Current configuration or measurement provider instance.
        @return Memory and swap counters.
        """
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
            status,
            total,
            available,
            swap_total,
            swap_free,
            "Memory counters incomplete",
        )

    def thermal(self) -> ThermalSnapshot:
        """! @brief Collect and classify thermal readings.
        @param self Current configuration or measurement provider instance.
        @return Classified thermal observations.
        """
        root = self.sys_root / "class" / "thermal"
        try:
            zones = sorted(root.glob("thermal_zone*"))
        except OSError:
            zones = []
        sensors: list[ThermalSensor] = []
        missing = False
        readings = []
        for zone in zones:
            raw = _read(zone / "temp")
            try:
                value = int(raw or "")
                temperature = value / 1000
            except (ValueError, OverflowError):
                missing = True
                continue
            name = (_read(zone / "type") or "").strip() or None
            reading = qualcomm.classify(zone.name, name, value)
            readings.append(reading)
            if reading.kind == "temperature":
                sensors.append(ThermalSensor(zone.name, name, temperature))
        if not sensors:
            return ThermalSnapshot("unavailable", (), "No usable temperatures", tuple(readings))
        return ThermalSnapshot(
            "partial" if missing else "available",
            tuple(sensors),
            "Some thermal zones unavailable" if missing else None,
            tuple(readings),
            max(sensor.temperature_celsius for sensor in sensors),
            sum(sensor.temperature_celsius / len(sensors) for sensor in sensors),
        )

    def process(self, pid: int) -> ProcessSnapshot:
        """! @brief Collect selected process counters and identity.
        @param self Current configuration or measurement provider instance.
        @param pid Target process identifier; None selects the observer where supported.
        @return Selected process measurements and availability.
        """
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
            status,
            pid,
            start,
            cpu_seconds,
            rss,
            peak,
            threads,
            "Process counters incomplete",
        )

    def process_tree(self, pid: int) -> ProcessTree:
        """! @brief Collect visible descendants of a selected process.
        @param self Current configuration or measurement provider instance.
        @param pid Target process identifier; None selects the observer where supported.
        @return Visible process-tree measurements.
        """
        return tree.collect(self.proc_root, pid, self.process)

    def snapshot(
        self, pid: int | None = None, *, categories: Iterable[Category] = CATEGORIES
    ) -> PerformanceSnapshot:
        """! @brief Collect a timestamped observation of selected resource categories.
        @param self Current measurement provider instance.
        @param pid Target process identifier; None selects the observer where supported.
        @param categories Resource categories selected for collection.
        @return Versioned resource snapshot.
        """
        start = self.clock()
        selected = frozenset(categories)
        if selected.difference(ALL_CATEGORIES):
            raise ValueError("Unknown performance category")
        target = os.getpid() if pid is None else pid
        if target <= 0:
            raise ValueError("PID must be positive")
        skipped = "Not sampled"
        layout = discovery.topology(self.sys_root) if "topology" in selected else None
        group = cgroups.discover(self.proc_root, self.sys_root) if "cgroup" in selected else None
        if "cpu" in selected:
            cpu = self.cpu()
            masks = (
                cpu.affinity,
                layout.online if layout else None,
                group.cpuset if group else None,
            )
            known = [set(mask) for mask in masks if mask is not None]
            bounds = [float(len(set.intersection(*known)))] if known else []
            if cpu.logical_count is not None:
                bounds.append(float(cpu.logical_count))
            if group and group.quota_cpus is not None:
                bounds.append(group.quota_cpus)
            cpu = replace(cpu, effective_cpus=min(bounds, default=None))
        else:
            cpu = CpuSnapshot("unavailable", None, None, None, None, skipped)
        memory = (
            self.memory()
            if "memory" in selected
            else MemorySnapshot("unavailable", None, None, None, None, skipped)
        )
        thermal = (
            self.thermal() if "thermal" in selected else ThermalSnapshot("unavailable", (), skipped)
        )
        descendants = self.process_tree(target) if "tree" in selected else None
        process = ProcessSnapshot("unavailable", target, None, None, None, None, None, skipped)
        if "process" in selected:
            root = (
                next(
                    (m.process for m in descendants.members if m.process.pid == target),
                    None,
                )
                if descendants is not None
                else None
            )
            process = root if root is not None else self.process(target)
        load = discovery.load_average(self.proc_root) if "load" in selected else None
        psi = discovery.pressure(self.proc_root) if "psi" in selected else ()
        return PerformanceSnapshot(
            SCHEMA_VERSION,
            "linux-procfs",
            start,
            self.clock() - start,
            cpu,
            memory,
            thermal,
            process,
            layout,
            group,
            load,
            psi,
            tuple(category for category in ALL_CATEGORIES if category in selected),
            descendants,
        )
