"""Synthetic CPU fixtures and performance compatibility checks."""

from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import pytest

from forge_platform import cpu
from forge_platform.performance import LinuxPerformanceBackend, discovery, models


def write(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")


@pytest.mark.parametrize(
    ("part", "name"),
    [
        ("0xd03", "Cortex-A53"),
        ("0xd05", "Cortex-A55"),
        ("0xd08", "Cortex-A72"),
        ("0xd0b", "Cortex-A76"),
        ("0xfff", None),
    ],
)
def test_deployment_identity(tmp_path: Path, part: str, name: str | None) -> None:
    write(
        tmp_path / "cpuinfo",
        f"""processor : 0
CPU implementer : 0x41
CPU architecture : 8
CPU variant : 0x0
CPU part : {part}
CPU revision : 3
""",
    )
    assert cpu.detect(tmp_path, machine="aarch64").processors == (
        cpu.CpuIdentity(0, "Arm", None, "0x41", "8", "0x0", part, "3", name),
    )


def test_heterogeneous_layout(tmp_path: Path) -> None:
    write(
        tmp_path / "cpuinfo",
        "processor: 0\nCPU implementer: 0x41\nCPU part: 0xd08\n\n"
        "processor: 2\nCPU implementer: 0x99\nCPU part: 0xd08\n",
    )
    identities = cpu.detect(tmp_path, machine="aarch64").processors
    assert identities and [i.microarchitecture for i in identities] == ["Cortex-A72", None]
    root = tmp_path / "devices/system/cpu"
    for key, value in {"possible": "0-3", "present": "0,2", "online": "2"}.items():
        write(root / key, value)
    for index in (0, 2):
        base = root / f"cpu{index}"
        write(base / "cpu_capacity", str(512 + 256 * index))
        write(base / "topology/cluster_id", str(index))
        write(base / "topology/core_cpus_list", str(index))
    policy = root / "cpufreq/policy2"
    for key, value in {
        "related_cpus": "2",
        "cpuinfo_min_freq": "100",
        "cpuinfo_max_freq": "900",
        "scaling_min_freq": "200",
        "scaling_max_freq": "700",
    }.items():
        write(policy / key, value)
    write(tmp_path / "self/status", "Cpus_allowed_list: 2")
    with patch("os.sched_getaffinity", side_effect=PermissionError, create=True):
        report = cpu.discover_topology(tmp_path, tmp_path)
    assert report.affinity == (2,)
    assert report.hardware_limits == (cpu.HardwareLimits("policy2", 100, 900),)
    assert report.topology == cpu.CpuTopology(
        (0, 1, 2, 3),
        (0, 2),
        (2,),
        (cpu.CpuCore(0, None, None, 0, 512, (0,)), cpu.CpuCore(2, None, None, 2, 1024, (2,))),
        (cpu.FrequencyPolicy("policy2", (2,), None, 200, 700, None),),
    )


def test_cache_identity(tmp_path: Path) -> None:
    for index in range(2):
        for level in range(1, 5):
            base = tmp_path / f"devices/system/cpu/cpu{index}/cache/index{level}"
            for key, value in {
                "level": str(level),
                "type": "Unified",
                "size": "1M",
                "coherency_line_size": "64",
                "ways_of_associativity": "8",
                "number_of_sets": "2048",
            }.items():
                write(base / key, value)
            if level == 1:
                write(base / "shared_cpu_list", str(index))
            if level == 2:
                write(base / "shared_cpu_map", "00000003")
                if index == 1:
                    write(base / "id", "7")
            if level == 3:
                write(base / "id", "0")
    caches = cpu.discover_cache(tmp_path).caches
    assert caches and [item.level for item in caches] == [1, 1, 2, 3, 4, 4]
    assert caches[2] == cpu.Cache(0, "index2", 7, 2, "Unified", 1048576, 64, 8, 2048, (0, 1))
    assert all(item.shared_cpus is None for item in caches[3:])


def test_unavailable(tmp_path: Path) -> None:
    write(tmp_path / "devices/system/cpu/online", "3-1")
    write(tmp_path / "devices/system/cpu/cpu0/cache/index0/size", "bad")
    assert cpu.topology(tmp_path).online is None
    caches = cpu.discover_cache(tmp_path).caches
    assert caches and caches[0].size_bytes is None
    with patch.object(Path, "read_text", side_effect=PermissionError):
        assert cpu.detect(tmp_path, machine="unknown").processors is None
        assert cpu.topology(tmp_path).cores == ()


def test_legacy_sampling(tmp_path: Path) -> None:
    assert models.CpuCore is cpu.CpuCore
    assert models.CpuTopology is cpu.CpuTopology
    assert models.FrequencyPolicy is cpu.FrequencyPolicy
    assert discovery.topology is cpu.topology
    assert models.CpuCore(0, None, None, None, None).thread_siblings is None
    root = tmp_path / "devices/system/cpu"
    write(root / "online", "0")
    write(root / "cpufreq/policy0/scaling_max_freq", "123")
    with (
        patch("forge_platform.cpu.capabilities._getauxval", side_effect=AssertionError),
        patch.object(Path, "open", autospec=True, side_effect=Path.open) as opened,
        patch("os.sched_getaffinity", return_value={0}, create=True),
    ):
        snapshot = LinuxPerformanceBackend(tmp_path, tmp_path).snapshot(
            categories=("cpu", "topology")
        )
    paths = [call.args[0] for call in opened.call_args_list]
    assert root / "online" in paths
    assert not any(
        p.name in {"cpuinfo", "auxv", "exe"} or "cache" in p.parts or p.name.startswith("cpuinfo_")
        for p in paths
    )
    data = asdict(snapshot)
    assert data["schema_version"] == 1
    assert data["topology"] == {
        "online": (0,),
        "possible": None,
        "present": None,
        "cores": (
            {
                "cpu": 0,
                "package_id": None,
                "core_id": None,
                "cluster_id": None,
                "capacity": None,
                "thread_siblings": None,
            },
        ),
        "policies": (
            {
                "name": "policy0",
                "cpus": None,
                "current_khz": None,
                "minimum_khz": None,
                "maximum_khz": 123,
                "governor": None,
            },
        ),
    }


@pytest.mark.parametrize(
    ("code", "vendor"),
    [
        ("0x41", "Arm"),
        ("0x42", "Broadcom"),
        ("0x43", "Cavium"),
        ("0x4E", "NVIDIA"),
        ("0x51", "Qualcomm"),
        ("0x53", "Samsung"),
        ("0x61", "Apple"),
        ("0xc0", "Ampere"),
        ("0xff", None),
    ],
)
def test_implementer(tmp_path: Path, code: str, vendor: str | None) -> None:
    write(tmp_path / "cpuinfo", f"CPU implementer: {code}\nCPU part: 0xd05")
    rows = cpu.detect(tmp_path, machine="arm64").processors
    assert rows and rows[0].implementer == code and rows[0].vendor == vendor
    assert rows[0].microarchitecture == ("Cortex-A55" if vendor == "Arm" else None)


def cache_row(root: Path, index: int, **attrs: str) -> None:
    path = root / f"devices/system/cpu/cpu{index}/cache/index0"
    for key, value in {"level": "2", "type": "Unified", **attrs}.items():
        write(path / key, value)


def test_complementary_cache(tmp_path: Path) -> None:
    cache_row(tmp_path, 0, id="0")
    cache_row(tmp_path, 1, shared_cpu_list="0-2", size="512K", coherency_line_size="64")
    cache_row(
        tmp_path, 2, id="0", shared_cpu_list="0-2", ways_of_associativity="8", number_of_sets="1024"
    )
    assert cpu.discover_cache(tmp_path).caches == (
        cpu.Cache(0, "index0", 0, 2, "Unified", 524288, 64, 8, 1024, (0, 1, 2)),
    )


def test_partial_cache(tmp_path: Path) -> None:
    for index in range(2):
        cache_row(tmp_path, index, shared_cpu_list="0-1")
    assert cpu.discover_cache(tmp_path).caches == (
        cpu.Cache(0, "index0", None, 2, "Unified", None, None, None, None, (0, 1)),
    )


def test_conflicting_cache(tmp_path: Path) -> None:
    cache_row(tmp_path, 0, id="1", shared_cpu_list="0-3")
    cache_row(tmp_path, 1, id="2", shared_cpu_list="0-3")
    cache_row(tmp_path, 2, id="1", shared_cpu_list="2-3")
    cache_row(tmp_path, 3, shared_cpu_list="0-3", size="128K")
    rows = cpu.discover_cache(tmp_path).caches
    assert rows and [item.id for item in rows] == [1, 2, 1, None]
    assert [item.size_bytes for item in rows] == [None, None, None, 131072]


def test_shared_identity_vectors(tmp_path: Path) -> None:
    vectors = Path(__file__).parents[1] / "sdk/identity.txt"
    cases = vectors.read_text(encoding="utf-8").split("@ ")[1:]
    assert cases
    for case in cases:
        header, *files = case.splitlines()
        name, machine, expected = header.split()
        root = tmp_path / name
        for line in files:
            path, text = line.split(" ", 1)
            write(root / path, text.replace("|", "\n") + "\n")
        result = cpu.discover_identity(root, root, machine=machine)
        if expected.startswith("cpu-v1/"):
            assert result.state is cpu.IdentityState.COMPLETE, name
            assert result.fingerprint == expected, name
        else:
            assert result.state.value == expected, name
            assert result.fingerprint == "", name


def test_identity_ignores_transient_and_unique_data(tmp_path: Path) -> None:
    info = "processor:0\nvendor_id:AuthenticAMD\ncpu family:25\nmodel:2\nstepping:0\n"
    write(tmp_path / "cpuinfo", info)
    root = tmp_path / "devices/system/cpu"
    write(root / "present", "0")
    base = root / "cpu0/topology"
    for field in ("physical_package_id", "core_id", "core_cpus_list"):
        write(base / field, "0")
    before = cpu.discover_identity(tmp_path, tmp_path, machine="x86_64")
    assert before.fingerprint == "cpu-v1/x86_64/physical/[[?[[AuthenticAMD.25.2.0]]]]"
    write(tmp_path / "cpuinfo", info + "Serial:123\ncpu MHz:999\nflags:avx\n")
    write(root / "online", "1")
    assert cpu.discover_identity(tmp_path, tmp_path, machine="x86_64") == before
    write(base / "thread_siblings_list", "0-1")
    assert not cpu.discover_identity(tmp_path, tmp_path, machine="x86_64").fingerprint
