"""Policy-free resource bounds for the calling process."""

from dataclasses import dataclass

from .models import PerformanceSnapshot


@dataclass(frozen=True)
class ResourceBounds:
    effective_cpus: float | None
    physical_cores: int | None
    available_bytes: int | None
    swap_free_bytes: int | None
    memory_pressure_avg10: float | None


def resource_bounds(sample: PerformanceSnapshot) -> ResourceBounds:
    """Intersect visible CPU masks and independently measured memory ceilings."""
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
    if cores and all(c.package_id is not None and c.core_id is not None for c in cores):
        physical = len({(c.package_id, c.core_id) for c in cores})
    memory = sample.memory.available_bytes
    swap = sample.memory.swap_free_bytes
    if group:
        bounds = [memory, group.memory_headroom_bytes, group.memory_limit_bytes]
        memory = min((v for v in bounds if v is not None), default=None)
        if group.swap_limit_bytes is not None:
            remaining = max(0, group.swap_limit_bytes - (group.swap_current_bytes or 0))
            swap = min(swap, remaining) if swap is not None else remaining
    pressure = next(
        (p.avg10 for p in sample.psi if p.resource == "memory" and p.scope == "some"), None
    )
    return ResourceBounds(sample.cpu.effective_cpus, physical, memory, swap, pressure)
