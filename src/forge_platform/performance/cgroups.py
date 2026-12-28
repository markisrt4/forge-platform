"""! @brief Resolve the observer's controller paths within its visible mount namespace."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

from .counters import _nonnegative, _read, cpu_list, number
from .models import Availability, CgroupSnapshot


def _unescape(field: str) -> Path:
    return Path(re.sub(r"\\(040|011|012|134)", lambda m: chr(int(m[1], 8)), field))


def _mounts(proc: Path, sys: Path) -> Iterator[tuple[Path, Path, set[str]]]:
    for line in (_read(proc / "self/mountinfo") or "").splitlines():
        left, _, right = line.partition(" - ")
        fields, fs = left.split(), right.split()
        if len(fields) < 5 or len(fs) < 3 or fs[0] not in ("cgroup", "cgroup2"):
            continue
        root, mount = map(_unescape, fields[3:5])
        if not root.is_absolute() or not mount.is_absolute() or ".." in mount.parts:
            continue
        if mount.is_relative_to("/sys"):
            mount = sys / mount.relative_to("/sys")
        elif sys != Path("/sys") and not mount.is_relative_to(sys.parent):
            mount = sys.parent / mount.relative_to("/")
        yield root, mount, {""} if fs[0] == "cgroup2" else set(fs[2].split(","))


def _limit(path: Path, legacy: bool) -> int | None:
    value = number(path)
    # v1 exports page-rounded LONG_MAX for an unlimited counter.
    if legacy and value is not None and value >= (1 << 63) - 65536:
        return None
    return value


def _quota(path: Path, legacy: bool) -> float | None:
    if legacy:
        quota = number(path / "cpu.cfs_quota_us")
        period = number(path / "cpu.cfs_period_us")
    else:
        fields = (_read(path / "cpu.max") or "").split()
        if len(fields) != 2:
            return None
        quota, period = map(_nonnegative, fields)
    if quota and period and max(quota, period) < 1 << 64:
        return quota / period
    return None


def discover(proc: Path, sys: Path) -> CgroupSnapshot:
    """! @brief Discover visible cgroup constraints.
    @param proc Procfs root directory.
    @param sys Sysfs root directory.
    @return Visible cgroup constraints.
    """
    members: dict[str, Path] = {}
    for line in (_read(proc / "self/cgroup") or "").splitlines():
        fields = line.split(":", 2)
        if len(fields) != 3:
            continue
        path = Path(fields[2])
        if path.is_absolute() and ".." not in path.parts and "\x00" not in fields[2]:
            for controller in fields[1].split(","):
                members[controller] = path
    if not members:
        return CgroupSnapshot("unavailable", reason="Cgroup membership unavailable")
    mode: Literal["hybrid", "v1", "v2"]
    mode = "v1" if "" not in members else "hybrid" if len(members) > 1 else "v2"
    quotas: list[float] = []
    allowed: set[int] | None = None
    headroom: list[int] = []
    limits: dict[str, int] = {}
    usage: dict[str, int] = {}
    seen: set[str] = set()
    mounts = list(_mounts(proc, sys))
    for controller in ("cpu", "cpuset", "memory"):
        key = controller if controller in members else ""
        if key not in members:
            continue
        legacy = bool(key)
        for root, mount, controllers in mounts:
            if key not in controllers or not members[key].is_relative_to(root):
                continue
            leaf = mount / members[key].relative_to(root)
            path = leaf
            while True:
                if controller == "cpu":
                    quota = _quota(path, legacy)
                    if quota is not None:
                        quotas.append(quota)
                        seen.add(controller)
                    elif legacy:
                        if (_read(path / "cpu.cfs_quota_us") or "").strip() == "-1":
                            seen.add(controller)
                    elif (_read(path / "cpu.max") or "").startswith("max "):
                        seen.add(controller)
                elif controller == "cpuset":
                    effective = "cpuset.effective_cpus" if legacy else "cpuset.cpus.effective"
                    ids = cpu_list(_read(path / effective)) or cpu_list(_read(path / "cpuset.cpus"))
                    if ids:
                        allowed = set(ids) if allowed is None else allowed.intersection(ids)
                        seen.add(controller)
                else:
                    suffix = ".limit_in_bytes" if legacy else ".max"
                    current = ".usage_in_bytes" if legacy else ".current"
                    for name in ("memory", "memsw" if legacy else "swap"):
                        prefix = "memory" if name == "memory" else "memory." + name
                        limit = _limit(path / (prefix + suffix), legacy)
                        if limit is not None:
                            limits[name] = min(limits.get(name, limit), limit)
                            seen.add(controller)
                        value = number(path / (prefix + current))
                        if limit is not None and value is not None and name in ("memory", "memsw"):
                            headroom.append(max(0, limit - value))
                        if path == leaf and value is not None:
                            usage[name] = value
                            seen.add(controller)
                if path == mount:
                    break
                path = path.parent
    status: Availability = "available" if len(seen) == 3 else "partial"
    return CgroupSnapshot(
        status,
        mode,
        min(quotas, default=None),
        tuple(sorted(allowed)) if allowed is not None else None,
        limits.get("memory"),
        usage.get("memory"),
        limits.get("swap"),
        usage.get("swap"),
        limits.get("memsw"),
        usage.get("memsw"),
        None if status == "available" else "Some controllers unavailable",
        min(headroom, default=None),
    )
