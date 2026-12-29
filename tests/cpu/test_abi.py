"""Synthetic ELF, libc errno and per-tag auxiliary vector evidence."""

import ctypes
import errno
import struct
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from forge_platform import cpu
from forge_platform.cpu.capabilities import _getauxval


def elf(root: Path, machine: int, bits: int, endian: str = "<") -> None:
    (root / "self").mkdir(exist_ok=True)
    ident = b"\x7fELF" + bytes([bits // 32, 1 if endian == "<" else 2, 1])
    (root / "self/exe").write_bytes(ident.ljust(16, b"\0") + struct.pack(endian + "HH", 3, machine))


@pytest.mark.parametrize(
    ("kernel", "machine", "bits", "isa"),
    [
        ("aarch64", 40, 32, "arm"),
        ("aarch64", 183, 32, "aarch64"),
        ("aarch64", 183, 64, "aarch64"),
        ("x86_64", 3, 32, "i386"),
        ("x86_64", 62, 32, "x86_64"),
        ("x86_64", 62, 64, "x86_64"),
    ],
)
def test_compat(tmp_path: Path, kernel: str, machine: int, bits: int, isa: str) -> None:
    elf(tmp_path, machine, bits)
    with patch("platform.machine", return_value=kernel):
        inventory = cpu.detect(tmp_path)
        report = cpu.capabilities(tmp_path)
    assert inventory.architecture == kernel
    assert report.architecture == isa
    assert inventory.abi == report.abi == cpu.ProcessABI(kernel, isa, bits, "little", "elf")


@pytest.mark.parametrize(
    ("machine", "bits", "endian", "mask"),
    [(40, 32, "<", 1 << 12), (183, 32, ">", 2), (183, 64, "<", 2)],
)
def test_isolated_masks(tmp_path: Path, machine: int, bits: int, endian: str, mask: int) -> None:
    elf(tmp_path, machine, bits, endian)
    (tmp_path / "self/auxv").write_bytes(
        struct.pack(endian + ("6I" if bits == 32 else "6Q"), 16, mask, 26, 0, 0, 0)
    )
    with patch("forge_platform.cpu.capabilities._getauxval", side_effect=AssertionError):
        report = cpu.capabilities(tmp_path)
    assert (report.hwcap, report.hwcap2) == (mask, 0)
    assert report.hwcap_source == report.hwcap2_source == "procfs"
    assert report.features
    items = {item.name: item for item in report.features}
    assert items["neon"].detected is True
    assert items["neon"].executable is None
    if machine == 183:
        assert items["neon"] == replace(items["asimd"], name="neon")
    else:
        assert "asimd" not in items


@pytest.mark.parametrize(
    ("error", "expected"), [(0, 0), (errno.ENOENT, None), (errno.EACCES, None)]
)
def test_errno(error: int, expected: int | None) -> None:
    def lookup(tag: int) -> int:
        assert tag == 16 and ctypes.get_errno() == 0
        ctypes.set_errno(error)
        return 0

    saved = ctypes.set_errno(errno.EINVAL)
    try:
        with patch("ctypes.CDLL") as library:
            library.return_value.getauxval.side_effect = lookup
            assert _getauxval(16) == expected
            library.assert_called_once_with(None, use_errno=True)
            assert ctypes.get_errno() == errno.EINVAL
    finally:
        ctypes.set_errno(saved)


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([0, None], (0, 4, "getauxval", "procfs")),
        ([OSError(), 0], (2, 0, "procfs", "getauxval")),
        ([None, None], (2, 4, "procfs", "procfs")),
        ([3, 0], (3, 0, "getauxval", "getauxval")),
    ],
)
def test_per_tag(values: list[int | None | OSError], expected: tuple[int, int, str, str]) -> None:
    abi = cpu.ProcessABI("aarch64", "aarch64", 64, "little", "elf")
    with (
        patch("forge_platform.cpu.capabilities.process_abi", return_value=abi),
        patch("forge_platform.cpu.capabilities._getauxval", side_effect=values),
        patch("forge_platform.cpu.capabilities._auxv", return_value={16: 2, 26: 4}) as fallback,
        patch("forge_platform.cpu.capabilities._records", return_value=[]),
    ):
        report = cpu.capabilities()
    assert (report.hwcap, report.hwcap2, report.hwcap_source, report.hwcap2_source) == expected
    assert fallback.call_count == int("procfs" in expected)


def test_override_isolation(tmp_path: Path) -> None:
    elf(tmp_path, 62, 64)
    with (
        patch("forge_platform.cpu.capabilities._getauxval", side_effect=AssertionError),
        patch("forge_platform.cpu.capabilities._auxv", side_effect=AssertionError),
        patch("forge_platform.cpu.capabilities._records", return_value=[{"Features": "asimd"}]),
    ):
        report = cpu.capabilities(tmp_path, machine="arm64", reader={16: 0}.get)
        assert report.hwcap_source == "injected" and report.hwcap2_source is None
        assert report.features and cpu.Capability("neon", False, "AT_HWCAP") in report.features
        synthetic = cpu.capabilities(machine="aarch64")
        assert synthetic.hwcap is None and synthetic.features
        assert cpu.Capability("neon", True, "cpuinfo") in synthetic.features


def test_missing_elf(tmp_path: Path) -> None:
    (tmp_path / "self").mkdir()
    (tmp_path / "self/exe").write_bytes(b"invalid")
    assert cpu.process_abi(tmp_path).process_architecture is None
    assert cpu.capabilities(tmp_path).features is None


def test_missing_libc_symbol() -> None:
    with patch("ctypes.CDLL", return_value=object()):
        assert _getauxval(16) is None


def test_ambiguous_live_fallback() -> None:
    with (
        patch("forge_platform.cpu.abi._elf", return_value=None),
        patch("platform.machine", return_value="aarch64"),
        patch("forge_platform.cpu.abi.struct.calcsize", return_value=4),
        patch("forge_platform.cpu.abi.sys.implementation._multiarch", "", create=True),
    ):
        abi = cpu.process_abi()
    assert abi.pointer_bits == 32 and abi.process_architecture is None
