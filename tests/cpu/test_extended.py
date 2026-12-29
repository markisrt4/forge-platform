"""Synthetic FP-C16 transcripts. No native worker or host prctl is used."""

import struct
from pathlib import Path
from unittest.mock import patch

import pytest

from forge_platform import cpu
from forge_platform.cpu.comparison import _trial
from forge_platform.cpu.verification import _length
from forge_platform.runner import ProbeResult

H = 3 | (1 << 14) | (1 << 22)
H2 = 2 | (1 << 23) | (1 << 29)
OK: ProbeResult = {"status": "available", "exit_code": 0}


def test_thread_lengths(tmp_path: Path) -> None:
    with patch("forge_platform.cpu.verification.ctypes.CDLL") as libc:
        libc.return_value.prctl.side_effect = [65536 + 48, -1, 17, 0, 272]
        assert _length(51) == 48
        assert all(_length(64) is None for _ in range(4))
    with patch("forge_platform.cpu.verification._length", side_effect=[32, 64]) as read:
        fixture = cpu.verify(tmp_path, machine="aarch64", reader={16: H, 26: H2}.get)
        assert fixture.vector_lengths is None
        read.assert_not_called()
        info = cpu.capabilities(tmp_path, machine="aarch64", reader={16: H, 26: H2}.get)
        with patch("forge_platform.cpu.verification.capabilities", return_value=info):
            lengths = cpu.verify().vector_lengths
        assert lengths and lengths.sve_bytes == 32 and lengths.sme_bytes == 64
        assert [c.args[0] for c in read.call_args_list] == [51, 64]


def test_extended_lanes(tmp_path: Path) -> None:
    lanes = {
        "fcma": struct.pack(">4f", 0, 5, 0, 25).hex(),
        "sve": struct.pack(">4f", 3, 4, 15, 16).hex() + " vl=48",
        "sve2": struct.pack(">8h", *([8192] * 8)).hex() + " vl=48",
        "sme": struct.pack(">4f", 14, 10, 20, 14).hex() + " vl=64",
    }

    def worker(
        helper: str, args: list[str], timeout: float, *, json_output: bool
    ) -> tuple[ProbeResult, str]:
        name = args[0]
        return OK, f"forge-arm-v1 aarch64 {name} {lanes.get(name, 'uncompiled')}\n"

    with patch("forge_platform.cpu.instructions.run_probe", side_effect=worker):

        def report(mask: int) -> cpu.InstructionReport:
            return cpu.probe(
                tmp_path, machine="aarch64", reader={16: H, 26: mask}.get, extended=True
            )

        rows = report(H2).tests[-4:]
        assert all(row.status == "passed" for row in rows)
        assert [row.vector_bytes for row in rows] == [None, 48, 48, 64]
        assert report(H2 ^ (1 << 29)).tests[-1].status == "unsupported"
        assert report(0).tests[-2].status == "unsupported"
        lanes["sme"] = "0" * 32 + " vl=64"
        assert report(H2).tests[-1].reason == "numerical_mismatch"
        lanes["sme"] = "0" * 32
        assert report(H2).tests[-1].reason == "malformed_output"


@pytest.mark.parametrize(
    "length,reason", [(48, None), (64, "vector_length_changed"), (17, "malformed_output")]
)
def test_worker_length(length: int, reason: str | None) -> None:
    args = "aarch64 f sve2 8 1 1".split()
    with patch(
        "forge_platform.cpu.comparison.run_probe",
        return_value=(OK, f"forge-bench-v1 {' '.join(args)} pass 88 vl={length}\n"),
    ):
        assert _trial("helper", args, 2, [48])[1] == reason


def test_openblas_missing() -> None:
    with patch(
        "forge_platform.cpu.comparison.run_probe",
        return_value=({"status": "failed", "exit_code": 3}, ""),
    ):
        assert _trial("helper", "aarch64 g openblas 64 1 1".split(), 2) == (
            None,
            "openblas_unavailable",
        )
    with pytest.raises(ValueError):
        cpu.benchmark(matrix_size=264)
