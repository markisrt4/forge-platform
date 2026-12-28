"""Resource capacity regressions for heterogeneous CPUs and SMT."""

from dataclasses import replace

import pytest

from forge_platform.performance import (
    LinuxPerformanceBackend,
    resource_bounds,
)
from forge_platform.performance.models import (
    CgroupSnapshot,
    CpuCore,
    CpuTopology,
)


def bounds(cores, affinity=None, group=None):
    sample = LinuxPerformanceBackend().snapshot(categories=())
    cpus = tuple(c.cpu for c in cores)
    return resource_bounds(
        replace(
            sample,
            topology=CpuTopology(cpus, cpus, cpus, cores, ()),
            cpu=replace(sample.cpu, affinity=affinity),
            memory=replace(sample.memory, swap_free_bytes=4096),
            cgroup=group,
        )
    )


@pytest.mark.parametrize("siblings", [True, False])
def test_heterogeneous_clusters(siblings):
    cores = tuple(
        CpuCore(
            i,
            0,
            i if i < 6 else i - 6,
            int(i >= 6),
            741 if i < 6 else 1024,
            (i,) if siblings else None,
        )
        for i in range(8)
    )
    assert bounds(cores).physical_cores == 8


def test_smt_sibling_masks():
    cores = tuple(CpuCore(i, 0, i % 4, 0, None, (i % 4, i % 4 + 4)) for i in range(8))
    assert bounds(cores).physical_cores == 4
    assert bounds(cores, (0, 4, 5)).physical_cores == 2


def test_restricted_affinity_and_cpuset():
    cores = tuple(CpuCore(i, 0, i, 0, None, (i,)) for i in range(8))
    group = CgroupSnapshot("partial", cpuset=(2, 3, 4))
    assert bounds(cores, (0, 1, 2, 3), group).physical_cores == 2


def test_unknown_topology():
    cores = (CpuCore(0, None, None, None, None),)
    assert bounds(cores).physical_cores is None


@pytest.mark.parametrize(
    ("limit", "current", "expected"),
    [
        (2048, None, None),
        (0, None, 0),
        (2048, 512, 1536),
        (2048, 4096, 0),
        (8192, 0, 4096),
        (None, None, 4096),
    ],
)
def test_swap_headroom(limit, current, expected):
    group = CgroupSnapshot(
        "partial",
        swap_limit_bytes=limit,
        swap_current_bytes=current,
    )
    assert bounds((), group=group).swap_free_bytes == expected
