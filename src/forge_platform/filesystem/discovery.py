"""! @brief Read-only runtime and mount discovery."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from forge_platform.filesystem.contracts import (
    CapabilityEvidence,
    FilesystemCapabilities,
    Operation,
)


@dataclass(frozen=True)
class Mount:
    """! @brief Mount identity and advertised options."""

    mount_id: int
    device: str
    root: str
    mountpoint: str
    filesystem: str
    source: str
    options: tuple[str, ...]
    super_options: tuple[str, ...]


def _decode(value: str) -> str:
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)


def parse_mountinfo(content: str) -> tuple[Mount, ...]:
    """! @brief Parse Linux mountinfo, ignoring malformed records.
    @param content Mount table text.
    @return Parsed mount records.
    """
    mounts = []
    for line in content.splitlines():
        before, separator, after = line.partition(" - ")
        fields, tail = before.split(), after.split()
        if not separator or len(fields) < 6 or len(tail) != 3:
            continue
        try:
            mounts.append(
                Mount(
                    int(fields[0]),
                    fields[2],
                    _decode(fields[3]),
                    _decode(fields[4]),
                    tail[0],
                    _decode(tail[1]),
                    tuple(fields[5].split(",")),
                    tuple(tail[2].split(",")),
                )
            )
        except ValueError:
            continue
    return tuple(mounts)


def discover_mount(path: Path, mounts: tuple[Mount, ...]) -> Mount | None:
    """! @brief Find the most specific unambiguous mount for an existing path.
    @param path Existing filesystem path.
    @param mounts Parsed mount records.
    @return Matching mount or None when unavailable or ambiguous.
    """
    try:
        resolved = path.resolve(strict=True)
        device = resolved.stat().st_dev
    except (OSError, RuntimeError):
        return None
    identity = f"{os.major(device)}:{os.minor(device)}"
    matches = [
        mount
        for mount in mounts
        if mount.device == identity and resolved.is_relative_to(Path(mount.mountpoint))
    ]
    if not matches:
        return None
    depth = max(len(Path(mount.mountpoint).parts) for mount in matches)
    best = [mount for mount in matches if len(Path(mount.mountpoint).parts) == depth]
    return best[0] if len(best) == 1 else None


def read_mounts() -> tuple[Mount, ...]:
    """! @brief Read the current process mount namespace.
    @return Mount records, or an empty tuple if unavailable.
    """
    try:
        return parse_mountinfo(Path("/proc/self/mountinfo").read_text())
    except (OSError, UnicodeError):
        return ()


def runtime_capabilities(path: Path) -> FilesystemCapabilities:
    """! @brief Report Python API availability without performing operations.
    @param path Requested filesystem path.
    @return Runtime evidence, not effective permission evidence.
    """
    operations: tuple[tuple[Operation, str], ...] = (
        ("hard_link", "link"),
        ("symbolic_link", "symlink"),
        ("exclusive_create", "open"),
        ("atomic_replace", "replace"),
        ("permission_control", "chmod"),
    )
    evidence = tuple(
        CapabilityEvidence(operation, "runtime", "available", mechanism=f"os.{api}")
        if callable(getattr(os, api, None))
        else CapabilityEvidence(
            operation, "runtime", "unavailable", "api_missing", mechanism=f"os.{api}"
        )
        for operation, api in operations
    )
    return FilesystemCapabilities(str(path), evidence)


def storage_capacity(path: Path) -> dict[str, int] | None:
    """! @brief Read filesystem capacity without creating files.
    @param path Existing filesystem path.
    @return Byte counts or None when unavailable.
    """
    try:
        info = os.statvfs(path)
    except (AttributeError, OSError):
        return None
    return {
        "total_bytes": info.f_blocks * info.f_frsize,
        "free_bytes": info.f_bfree * info.f_frsize,
        "available_bytes": info.f_bavail * info.f_frsize,
    }
