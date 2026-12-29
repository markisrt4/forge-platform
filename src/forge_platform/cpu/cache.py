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
    """! @brief Collapse repeated observations only with kernel identity or sharing evidence."""
    root = sys / "devices/system/cpu"
    try:
        paths = sorted(root.glob("cpu[0-9]*/cache/index[0-9]*"))
    except OSError:
        return CacheHierarchy(None)
    caches: list[Cache] = []
    by_id: dict[tuple[int, str, int], int] = {}
    by_mask: dict[tuple[int, str, tuple[int, ...]], int] = {}
    for path in paths:
        cpu = _nonnegative(path.parents[1].name[3:])
        if cpu is None or not path.name[5:].isdigit():
            continue
        level = number(path / "level")
        kind = (_read(path / "type") or "").strip() or None
        identifier = number(path / "id")
        sharing = _sharing(path, cpu)
        if level and kind:
            # A file can be readable from only one of the reporting CPUs.
            match = by_id.get((level, kind, identifier)) if identifier is not None else None
            if match is None and sharing:
                candidate = by_mask.get((level, kind, sharing))
                if candidate is not None and (
                    identifier is None or caches[candidate].id in (None, identifier)
                ):
                    match = candidate
            position = len(caches) if match is None else match
            if identifier is not None:
                by_id[level, kind, identifier] = position
            if sharing:
                by_mask[level, kind, sharing] = position
            if match is not None:
                previous = caches[match]
                caches[match] = replace(
                    previous,
                    id=previous.id if previous.id is not None else identifier,
                    shared_cpus=previous.shared_cpus or sharing,
                )
                continue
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
    caches.sort(key=lambda cache: (cache.level or 0, cache.cpu, cache.index))
    return CacheHierarchy(tuple(caches) or None)
