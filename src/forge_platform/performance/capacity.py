"""! @brief Policy-free resource bounds for the calling process."""

from dataclasses import dataclass

from .models import PerformanceSnapshot


@dataclass(frozen=True)
class ResourceBounds:
    """! @brief Report visible resource ceilings without execution policy.
    """
    effective_cpus: float | None
    physical_cores: int | None
    available_bytes: int | None
    swap_free_bytes: int | None
    memory_pressure_avg10: float | None


def resource_bounds(sample: PerformanceSnapshot) -> ResourceBounds:
    """! @brief Intersect visible CPU masks and independently measured memory ceilings.
    @param sample Resource observation used to derive bounds.
    @return Visible resource ceilings; unknown values remain None.
    """
    group = sample.cgroup
    layout = sample.topology
    masks = (
        sample.cpu.affinity,
        layout.online if layout else None,
        group.cpuset if group else None,
    )
    known = [set(mask) for mask in masks if mask is not None]
    allowed = set.intersection(*known) if known else None
    cores = [c for c in layout.cores if allowed is None or c.cpu in allowed] if layout else []
    physical = None
    if cores and all(c.thread_siblings and c.cpu in c.thread_siblings for c in cores):
        physical = len({tuple(sorted(c.thread_siblings or ())) for c in cores})
    elif cores and all(c.package_id is not None and c.core_id is not None for c in cores):
        physical = len({(c.package_id, c.cluster_id, c.core_id) for c in cores})
    memory = sample.memory.available_bytes
    swap = sample.memory.swap_free_bytes
    if group:
        bounds = [memory, group.memory_headroom_bytes, group.memory_limit_bytes]
        memory = min((v for v in bounds if v is not None), default=None)
        if group.swap_limit_bytes == 0:
            swap = 0
        elif group.swap_limit_bytes is not None:
            if group.swap_current_bytes is None:
                swap = None
            else:
                remaining = max(0, group.swap_limit_bytes - group.swap_current_bytes)
                swap = min(swap, remaining) if swap is not None else remaining
    pressure = next(
        (p.avg10 for p in sample.psi if p.resource == "memory" and p.scope == "some"), None
    )
    return ResourceBounds(sample.cpu.effective_cpus, physical, memory, swap, pressure)
