"""! @brief Visible Linux descendants, keyed by PID and kernel start time."""

from collections import defaultdict
from collections.abc import Callable, Iterable
from pathlib import Path

from .counters import _nonnegative, _read
from .models import ProcessSnapshot, ProcessTree, TreeDelta, TreeMember


def _identity(path: Path) -> tuple[int, int] | None:
    raw = _read(path / "stat")
    if not raw or ")" not in raw:
        return None
    fields = raw.rpartition(")")[2].split()
    if len(fields) < 20:
        return None
    parent, start = _nonnegative(fields[1]), _nonnegative(fields[19])
    return (parent, start) if parent is not None and start is not None else None


def _sum(values: Iterable[int | None]) -> int | None:
    known = [v for v in values if v is not None]
    return sum(known) if known else None


def collect(proc: Path, pid: int, read_process: Callable[[int], ProcessSnapshot]) -> ProcessTree:
    """! @brief Discover and measure visible descendants using process identities.
    @param proc Procfs root directory.
    @param pid Target process identifier; None selects the observer where supported.
    @param read_process Callable collecting an individual process.
    @return Visible process-tree measurements.
    """
    if pid <= 0:
        raise ValueError("PID must be positive")
    unavailable = ProcessTree("unavailable", pid, (), reason="Root identity unavailable or changed")
    root = _identity(proc / str(pid))
    if root is None:
        return unavailable
    children: dict[int, list[int]] = defaultdict(list)
    identities = {pid: root}
    partial = False
    try:
        for path in proc.iterdir():
            if not path.name.isdecimal() or int(path.name) == pid:
                continue
            identity = _identity(path)
            if identity is None:
                partial = True
                continue
            child = int(path.name)
            identities[child] = identity
            children[identity[0]].append(child)
    except OSError:
        partial = True

    pending = [pid]
    members: list[TreeMember] = []
    for current in pending:
        parent, start = identities[current]
        path = proc / str(current)
        process = read_process(current)
        io: dict[str, int | None] = {}
        for row in (_read(path / "io") or "").splitlines():
            key, _, value = row.partition(":")
            io[key] = _nonnegative(value)
        if process.start_ticks != start or _identity(path) != identities[current]:
            if current == pid:
                return unavailable
            partial = True
            continue
        member = TreeMember(process, parent, io.get("read_bytes"), io.get("write_bytes"))
        members.append(member)
        if process.status != "available" or None in (
            member.read_bytes,
            member.write_bytes,
        ):
            partial = True
        for child in sorted(children[current]):
            if identities[child][1] >= start:
                pending.append(child)
            else:
                partial = True
    if _identity(proc / str(pid)) != root:
        return unavailable
    cpu = [m.process.cpu_seconds for m in members if m.process.cpu_seconds is not None]
    return ProcessTree(
        "partial" if partial else "available",
        pid,
        tuple(members),
        sum(cpu) if cpu else None,
        _sum(m.process.rss_bytes for m in members),
        _sum(m.process.peak_rss_bytes for m in members),
        _sum(m.process.threads for m in members),
        _sum(m.read_bytes for m in members),
        _sum(m.write_bytes for m in members),
        "Incomplete visibility or counters" if partial else None,
    )


def _index(tree: ProcessTree) -> dict[tuple[int, int], TreeMember]:
    return {
        (m.process.pid, m.process.start_ticks): m
        for m in tree.members
        if m.process.start_ticks is not None
    }


def changes(old: ProcessTree | None, new: ProcessTree | None, elapsed: float) -> TreeDelta | None:
    """! @brief Compute matched-process deltas and identify incomplete accounting.
    @param old Earlier process-tree observation.
    @param new Later process-tree observation.
    @param elapsed Elapsed interval in seconds.
    @return Matched-process changes or None for incompatible identities.
    """
    if not old or not new or old.root_pid != new.root_pid:
        return None
    before, after = _index(old), _index(new)
    common = before.keys() & after.keys()
    if not any(pid == old.root_pid for pid, _ in common):
        return None
    cpu: list[float] = []
    reads: list[int] = []
    writes: list[int] = []
    for key in sorted(common):
        a, b = before[key], after[key]
        x, y = a.process.cpu_seconds, b.process.cpu_seconds
        if x is not None and y is not None and y >= x:
            cpu.append(y - x)
        for first, last, values in (
            (a.read_bytes, b.read_bytes, reads),
            (a.write_bytes, b.write_bytes, writes),
        ):
            if first is not None and last is not None and last >= first:
                values.append(last - first)
    partial = (
        old.status != "available"
        or new.status != "available"
        or before.keys() != after.keys()
        or min(len(cpu), len(reads), len(writes)) < len(common)
    )
    return TreeDelta(
        len(common),
        len(before) - len(common),
        len(after) - len(common),
        100 * sum(cpu) / elapsed if cpu else None,
        _sum(reads),
        _sum(writes),
        partial,
    )
