"""! @brief Resource counter deltas; execution and worker allocation remain with adapters."""

from typing import Protocol

from .models import SCHEMA_VERSION, PerformanceDelta, PerformanceSnapshot
from .tree import changes


class PerformanceBackend(Protocol):
    """! @brief Structural interface for read-only performance providers.
    """

    def snapshot(self, pid: int | None = None) -> PerformanceSnapshot:
        """! @brief Collect a timestamped observation of selected resource categories.
        @param self Current configuration or measurement provider instance.
        @param pid Target process identifier; None selects the observer where supported.
        @return Versioned resource snapshot.
        """
        ...


def difference(before: PerformanceSnapshot, after: PerformanceSnapshot) -> PerformanceDelta:
    """! @brief Compute rates only when counters and process identity are comparable.
    @param before Earlier resource observation.
    @param after Later compatible observation.
    @return Resource delta with unavailable counters represented by None.
    """
    if before.backend != after.backend or before.schema_version != after.schema_version:
        raise ValueError("Incompatible performance snapshots")
    elapsed = (after.monotonic_ns - before.monotonic_ns) / 1_000_000_000
    if elapsed <= 0:
        raise ValueError("Snapshots must be in strictly increasing monotonic order")
    busy = None
    previous = before.cpu
    current = after.cpu
    if (
        previous.total_ticks is not None
        and current.total_ticks is not None
        and previous.idle_ticks is not None
        and current.idle_ticks is not None
    ):
        total = current.total_ticks - previous.total_ticks
        idle = current.idle_ticks - previous.idle_ticks
        if total > 0 and 0 <= idle <= total:
            busy = 100 * (total - idle) / total
    process_percent = None
    rss_change = None
    old = before.process
    new = after.process
    if old.pid == new.pid and old.start_ticks is not None and old.start_ticks == new.start_ticks:
        if old.cpu_seconds is not None and new.cpu_seconds is not None:
            used = new.cpu_seconds - old.cpu_seconds
            if used >= 0:
                # One fully occupied logical CPU is 100%; multithreaded processes can exceed 100%.
                process_percent = 100 * used / elapsed
        if old.rss_bytes is not None and new.rss_bytes is not None:
            rss_change = new.rss_bytes - old.rss_bytes
    return PerformanceDelta(
        SCHEMA_VERSION,
        elapsed,
        busy,
        process_percent,
        rss_change,
        changes(before.tree, after.tree, elapsed),
    )
