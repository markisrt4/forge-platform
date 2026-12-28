"""! @brief Linux CPU layout and host contention."""

import math
from pathlib import Path

from .counters import _read, cpu_list, number
from .models import CpuCore, CpuTopology, FrequencyPolicy, LoadAverage, Pressure


def topology(sys: Path) -> CpuTopology:
    """! @brief Discover CPU topology and frequency policies.
    @param sys Sysfs root directory.
    @return Discovered CPU topology.
    """
    root = sys / "devices/system/cpu"
    possible = cpu_list(_read(root / "possible"))
    present = cpu_list(_read(root / "present"))
    online = cpu_list(_read(root / "online"))
    cores = []
    policies = []
    for cpu in present or online or possible or ():
        base = root / f"cpu{cpu}"
        info = base / "topology"
        cores.append(
            CpuCore(
                cpu,
                number(info / "physical_package_id"),
                number(info / "core_id"),
                number(info / "cluster_id"),
                number(base / "cpu_capacity"),
                cpu_list(_read(info / "thread_siblings_list"))
                or cpu_list(_read(info / "core_cpus_list")),
            )
        )
    try:
        paths = sorted((root / "cpufreq").glob("policy[0-9]*"))
    except OSError:
        paths = []
    for path in paths:
        policies.append(
            FrequencyPolicy(
                path.name,
                cpu_list(_read(path / "related_cpus")) or cpu_list(_read(path / "affected_cpus")),
                number(path / "scaling_cur_freq"),
                number(path / "scaling_min_freq"),
                number(path / "scaling_max_freq"),
                (_read(path / "scaling_governor") or "").strip() or None,
            )
        )
    return CpuTopology(possible, present, online, tuple(cores), tuple(policies))


def load_average(proc: Path) -> LoadAverage | None:
    """! @brief Read available system load averages.
    @param proc Procfs root directory.
    @return Load averages or None.
    """
    try:
        one, five, fifteen = map(float, (_read(proc / "loadavg") or "").split()[:3])
    except ValueError:
        return None
    if all(math.isfinite(v) and v >= 0 for v in (one, five, fifteen)):
        return LoadAverage(one, five, fifteen)
    return None


def pressure(proc: Path) -> tuple[Pressure, ...]:
    """! @brief Read available pressure stall statistics.
    @param proc Procfs root directory.
    @return Available pressure observations.
    """
    rows = []
    for resource in ("cpu", "memory", "io"):
        for line in (_read(proc / "pressure" / resource) or "").splitlines():
            fields = line.split()
            if not fields or fields[0] not in ("some", "full"):
                continue
            try:
                data = dict(field.split("=", 1) for field in fields[1:])
                a, b, c = (float(data[key]) for key in ("avg10", "avg60", "avg300"))
                total = int(data["total"])
            except (ValueError, KeyError):
                continue
            if total >= 0 and all(0 <= v <= 100 for v in (a, b, c)):
                rows.append(
                    Pressure(
                        resource,
                        "some" if fields[0] == "some" else "full",
                        a,
                        b,
                        c,
                        total,
                    )
                )
    return tuple(rows)
