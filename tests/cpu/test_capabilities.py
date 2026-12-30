"""Synthetic Linux process evidence, without native execution."""

import struct
from pathlib import Path
from unittest.mock import patch

from forge_platform import cpu


def features(report: cpu.Capabilities) -> dict[str, cpu.Capability]:
    assert report.features
    return {feature.name: feature for feature in report.features}


def test_arm_abi(tmp_path: Path) -> None:
    masks = {16: (1 << 12) | 3, 26: 2}
    narrow = features(cpu.capabilities(tmp_path, machine="armv7l", reader=masks.get))
    wide = features(cpu.capabilities(tmp_path, machine="aarch64", reader=masks.get))
    assert narrow["neon"].detected is True
    assert narrow["fp"].detected is False
    assert narrow["sve2"].detected is None
    assert wide["asimd"] == cpu.Capability("asimd", True, "AT_HWCAP")
    assert wide["fma"] == cpu.Capability("fma", True, "architecture")
    assert wide["sve2"] == cpu.Capability("sve2", True, "AT_HWCAP2")


def test_process_masks(tmp_path: Path) -> None:
    mask = sum(1 << bit for bit in (0, 1, 9, 10, 14, 20, 22))
    mask2 = sum(1 << bit for bit in (1, 13, 14, 23))
    (tmp_path / "self").mkdir()
    (tmp_path / "self/auxv").write_bytes(struct.pack("<6Q", 16, mask, 26, mask2, 0, 0))
    report = cpu.capabilities(tmp_path, machine="arm64")
    assert (report.hwcap, report.hwcap2) == (mask, mask2)
    assert all(item.detected is True for item in features(report).values())


def test_precedence(tmp_path: Path) -> None:
    (tmp_path / "cpuinfo").write_text("Features: fp asimd sve2\n", encoding="utf-8")
    result = features(cpu.capabilities(tmp_path, machine="aarch64", reader={16: 0}.get))
    assert result["asimd"] == cpu.Capability("asimd", False, "AT_HWCAP")
    assert result["sve2"] == cpu.Capability("sve2", True, "cpuinfo")
    assert result["bf16"] == cpu.Capability("bf16", None, None)
    with patch.object(Path, "read_bytes", side_effect=PermissionError):
        assert features(cpu.capabilities(tmp_path, machine="aarch64"))["fp"].source == "cpuinfo"
    (tmp_path / "self").mkdir()
    (tmp_path / "self/auxv").write_bytes(b"bad")
    assert cpu.capabilities(tmp_path, machine="aarch64").hwcap is None


def test_x86(tmp_path: Path) -> None:
    flags = "sse sse2 pni ssse3 sse4_1 sse4_2 avx avx2 fma avx512f avx512_vnni"
    (tmp_path / "cpuinfo").write_text(
        f"processor: 0\nvendor_id: GenuineIntel\nmodel name: Sample\nflags: {flags} avx512bw\n\n"
        f"processor: 1\nflags: {flags}\n",
        encoding="utf-8",
    )
    rows = cpu.detect(tmp_path, machine="x86_64").processors
    assert rows and (rows[0].vendor, rows[0].model) == ("GenuineIntel", "Sample")
    result = features(cpu.capabilities(tmp_path, machine="x86_64"))
    for name in (
        "sse",
        "sse2",
        "sse3",
        "ssse3",
        "sse4.1",
        "sse4.2",
        "avx",
        "avx2",
        "fma",
        "avx512f",
        "avx512_vnni",
    ):
        assert result[name] == cpu.Capability(name, True, "cpuinfo")
    assert result["avx512bw"].detected is None
    assert cpu.capabilities(tmp_path, machine="unknown").features is None
