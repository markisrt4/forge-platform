"""Deterministic active-test wire fixtures. No instruction helper is executed."""

import json
import struct
import sys
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import pytest

from forge_platform import cli, cpu
from forge_platform.runner import ProbeResult

RUN = "forge_platform.cpu.instructions.run_probe"
FULL = 3 | (1 << 10) | (1 << 20)
LANES = {
    "fp32": struct.pack(">f", 3.75).hex() * 4,
    "fp64": struct.pack(">d", 3.75).hex() * 2,
    "fma32": struct.pack(">f", -(2.0**-26)).hex() * 4,
    "fma64": struct.pack(">d", -(2.0**-54)).hex() * 2,
    "integer": struct.pack(">I", 42).hex() * 4,
    "fp16": struct.pack(">e", 3.75).hex() * 8,
    "dotprod": struct.pack(">i", -23).hex() * 4,
}


def success(
    helper: str, args: list[str], timeout: float, *, json_output: bool
) -> tuple[ProbeResult, str]:
    assert helper == "forge-cpu-probe" and json_output and timeout == 5 and len(args) == 1
    name = args[0]
    return {"status": "available", "exit_code": 0}, f"forge-arm-v1 aarch64 {name} {LANES[name]}\n"


def test_native_contract(tmp_path: Path) -> None:
    with patch(RUN, side_effect=success) as run:
        result = cpu.probe(tmp_path, machine="aarch64", reader={16: FULL}.get)
    assert result.status == "available" and result.scope == "helper_local"
    assert run.call_count == 7
    assert {item.name: item.observed for item in result.tests} == LANES
    assert result.evidence.features and all(
        f.qualified is None and f.executable is None for f in result.evidence.features
    )


def test_gates(tmp_path: Path) -> None:
    with patch(RUN, side_effect=success) as run:
        result = cpu.probe(tmp_path, machine="arm64", reader={16: 3}.get)
        assert run.call_count == 5
        assert all(item.reason == "feature_absent" for item in result.tests[-2:])
        run.reset_mock()
        (tmp_path / "cpuinfo").write_text("Features: fp asimd asimddp asimdhp", encoding="utf-8")
        for arch in ("arm64", "x86_64"):
            skipped = cpu.probe(tmp_path, machine=arch, reader=lambda tag: None)
            assert skipped.status == "unavailable"
        run.assert_not_called()


def test_arm32(tmp_path: Path) -> None:
    bits = sum(1 << bit for bit in (6, 12, 16, 23, 24))
    with patch(RUN, return_value=({"status": "unavailable", "reason": "tool_missing"}, "")) as run:
        result = cpu.probe(tmp_path, machine="armv7l", reader={16: bits}.get)
    assert run.call_count == 5
    assert result.status == "unavailable"
    assert {item.reason for item in result.tests} == {"requires_aarch64", "tool_missing"}


@pytest.mark.parametrize(
    ("outcome", "payload", "reason"),
    [
        ({"status": "failed", "exit_code": -4}, "", "illegal_instruction"),
        ({"status": "failed", "reason": "timeout"}, "", "timeout"),
        ({"status": "available"}, "broken", "malformed_output"),
        (
            {"status": "available"},
            "forge-arm-v1 arm integer " + LANES["integer"] + "\n",
            "malformed_output",
        ),
        (
            {"status": "available"},
            "forge-arm-v1 aarch64 integer " + "0" * 32 + "\n",
            "numerical_mismatch",
        ),
    ],
)
def test_failures(tmp_path: Path, outcome: ProbeResult, payload: str, reason: str) -> None:
    with patch(RUN, return_value=(outcome, payload)):
        result = cpu.probe(tmp_path, machine="aarch64", reader={16: 2}.get)
    assert result.status == "failed"
    assert next(item for item in result.tests if item.name == "integer").reason == reason


@pytest.mark.parametrize("reason", ["uncompiled", "no_mask", "rejected"])
def test_partial(tmp_path: Path, reason: str) -> None:
    def partial(
        helper: str, args: list[str], timeout: float, *, json_output: bool
    ) -> tuple[ProbeResult, str]:
        if args == ["fp16"]:
            return {"status": "available", "exit_code": 0}, f"forge-arm-v1 aarch64 fp16 {reason}\n"
        return success(helper, args, timeout, json_output=json_output)

    with patch(RUN, side_effect=partial):
        result = cpu.probe(tmp_path, machine="aarch64", reader={16: FULL}.get)
    assert result.status == "partial"
    assert result.tests[-2].reason == reason
    assert sum(item.status == "passed" for item in result.tests) == 6


@pytest.mark.parametrize(
    ("status", "code"), [("available", 0), ("partial", 0), ("unavailable", 3), ("failed", 4)]
)
def test_cli(status: cpu.VerificationStatus, code: int, capsys: pytest.CaptureFixture[str]) -> None:
    report = cpu.InstructionReport(
        status, None, cpu.Capabilities("arm", None, None, None), "test", ()
    )
    with (
        patch.object(sys, "argv", ["forge-platform", "cpu", "probe", "--json", "--probe", "test"]),
        patch.object(cpu, "probe", return_value=report) as run,
    ):
        assert cli.main() == code
        run.assert_called_once_with(helper="test", timeout=5, extended=False)
    assert (
        capsys.readouterr().out
        == json.dumps({"schema_version": 1, "command": "probe", **asdict(report)}, sort_keys=True)
        + "\n"
    )


@pytest.mark.parametrize("name", ["fma32", "fma64"])
def test_separate_rounding_rejected(name: str, tmp_path: Path) -> None:
    def rounded(
        helper: str, args: list[str], timeout: float, *, json_output: bool
    ) -> tuple[ProbeResult, str]:
        if args == [name]:
            return {
                "status": "available",
                "exit_code": 0,
            }, f"forge-arm-v1 aarch64 {name} {'0' * 32}\n"
        return success(helper, args, timeout, json_output=json_output)

    with patch(RUN, side_effect=rounded):
        result = cpu.probe(tmp_path, machine="aarch64", reader={16: FULL}.get)
    assert result.status == "failed"
    assert next(t for t in result.tests if t.name == name).reason == "numerical_mismatch"
    assert sum(t.status == "passed" for t in result.tests) == 6
