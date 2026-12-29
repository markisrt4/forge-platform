"""! @brief Linux CPU layout and host contention."""

import math
from pathlib import Path

from ..cpu.layout import topology as topology
from .counters import _read
from .models import LoadAverage, Pressure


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
