"""! @brief Lightweight CPU discovery shared with resource sampling."""

import os
from pathlib import Path

from .._kernel import _read, cpu_list, number
from .models import CpuCore, CpuTopology, FrequencyPolicy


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


def observer_affinity(proc: Path = Path("/proc")) -> tuple[int, ...] | None:
    """! @brief Read the observer's allowed CPUs with procfs fallback.
    @param proc Procfs root directory used for affinity fallback.
    @return Allowed logical CPU identifiers, or None if unavailable.
    """
    try:
        affinity = tuple(sorted(os.sched_getaffinity(0))) or None
    except (OSError, AttributeError):
        affinity = None
    if affinity is None:
        for row in (_read(proc / "self/status") or "").splitlines():
            if row.startswith("Cpus_allowed_list:"):
                affinity = cpu_list(row.partition(":")[2])
    return affinity
