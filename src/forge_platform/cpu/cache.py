"""! @brief Kernel cache hierarchy discovery."""

import re
from dataclasses import dataclass, replace
from pathlib import Path

from .._kernel import _nonnegative, _read, cpu_list, number


@dataclass(frozen=True)
class Cache:
    """! @brief Cache observation with first reporting CPU and kernel sharing evidence."""

    cpu: int
    index: str
    id: int | None
    level: int | None
    type: str | None
    size_bytes: int | None
    line_size: int | None
    associativity: int | None
    sets: int | None
    shared_cpus: tuple[int, ...] | None


@dataclass(frozen=True)
class CacheHierarchy:
    """! @brief Distinct visible cache observations."""

    caches: tuple[Cache, ...] | None


def _size(path: Path) -> int | None:
    match = re.fullmatch(r"([0-9]+)([KMG]?)", (_read(path) or "").strip())
    if not match:
        return None
    value = _nonnegative(match[1])
    return value << (10 * ("", "K", "M", "G").index(match[2])) if value is not None else None


def _sharing(path: Path, cpu: int) -> tuple[int, ...] | None:
    mask = cpu_list(_read(path / "shared_cpu_list"))
    if mask is None:
        raw = (_read(path / "shared_cpu_map") or "").strip()
        if re.fullmatch(r"[a-fA-F0-9]{1,8}(?:,[a-fA-F0-9]{8})*", raw):
            bits = int(raw.replace(",", ""), 16)
            mask = tuple(i for i in range(bits.bit_length()) if bits & (1 << i))
    return mask if mask and cpu in mask else None


def discover_cache(sys: Path = Path("/sys")) -> CacheHierarchy:
    """! @brief Collapse repeated observations only with kernel identity or sharing evidence.
    @param sys Sysfs root directory.
    @return Consolidated cache hierarchy with unavailable observations represented by None.
    """
    root = sys / "devices/system/cpu"
    try:
        paths = sorted(root.glob("cpu[0-9]*/cache/index[0-9]*"))
    except OSError:
        return CacheHierarchy(None)
    caches: list[Cache] = []
    for path in paths:
        cpu = _nonnegative(path.parents[1].name[3:])
        if cpu is None or not path.name[5:].isdigit():
            continue
        level = number(path / "level")
        kind = (_read(path / "type") or "").strip() or None
        identifier = number(path / "id")
        sharing = _sharing(path, cpu)
        caches.append(
            Cache(
                cpu,
                path.name,
                identifier,
                level,
                kind,
                _size(path / "size"),
                number(path / "coherency_line_size"),
                number(path / "ways_of_associativity"),
                number(path / "number_of_sets"),
                sharing,
            )
        )
    return CacheHierarchy(_consolidate(caches) or None)


def _merge(first: Cache, other: Cache) -> Cache:
    return replace(
        first,
        id=first.id if first.id is not None else other.id,
        shared_cpus=first.shared_cpus or other.shared_cpus,
        size_bytes=first.size_bytes if first.size_bytes is not None else other.size_bytes,
        line_size=first.line_size if first.line_size is not None else other.line_size,
        associativity=first.associativity
        if first.associativity is not None
        else other.associativity,
        sets=first.sets if first.sets is not None else other.sets,
    )


def _consolidate(observations: list[Cache]) -> tuple[Cache, ...]:
    # Collect all ID/mask associations before matching partial records. An
    # ambiguous partial record must never bridge two contradictory pairs.
    masks: dict[tuple[int, str, int], set[tuple[int, ...]]] = {}
    ids: dict[tuple[int, str, tuple[int, ...]], set[int]] = {}
    for row in observations:
        if row.level and row.type and row.id is not None and row.shared_cpus:
            masks.setdefault((row.level, row.type, row.id), set()).add(row.shared_cpus)
            ids.setdefault((row.level, row.type, row.shared_cpus), set()).add(row.id)

    groups: dict[tuple[int, str, int | None, tuple[int, ...] | None], Cache] = {}
    separate = []
    for row in observations:
        level, kind, identifier, sharing = row.level, row.type, row.id, row.shared_cpus
        if not level or not kind or (identifier is None and not sharing):
            separate.append(row)
            continue
        if identifier is not None and not sharing:
            candidates = masks.get((level, kind, identifier), set())
            if len(candidates) == 1:
                candidate = next(iter(candidates))
                if row.cpu in candidate:
                    sharing = candidate
        elif identifier is None and sharing:
            matching_ids = ids.get((level, kind, sharing), set())
            if len(matching_ids) == 1:
                identifier = next(iter(matching_ids))
        key = (level, kind, identifier, sharing)
        groups[key] = _merge(groups[key], row) if key in groups else row
    return tuple(
        sorted(
            [*groups.values(), *separate],
            key=lambda cache: (cache.level or 0, cache.cpu, cache.index),
        )
    )
