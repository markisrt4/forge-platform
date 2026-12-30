"""Synthetic FP-C04 evidence. No native binaries are needed."""

import json
import signal
import sys
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import pytest

from forge_platform import cli, cpu
from forge_platform.performance import LinuxPerformanceBackend

XSAVE = 1 << 26
OSXSAVE = 1 << 27
AVX = 1 << 28
FMA = 1 << 12
AVX2 = 1 << 5
FOUNDATION = 1 << 16


def frame(
    state: int | None, *, ecx: int = XSAVE | OSXSAVE | AVX | FMA, ebx: int = AVX2 | FOUNDATION
) -> str:
    xcr = "-" if state is None else f"{state:016x}"
    return f"forge-x86-64-v1 {ecx:08x} 06000000 {ebx:08x} 00000800 00800000 00000020 {xcr}\n"


def x86(root: Path, output: str) -> cpu.Verification:
    with patch(
        "forge_platform.cpu.verification.run_probe",
        return_value=({"status": "available", "exit_code": 0}, output),
    ) as run:
        result = cpu.verify(root, machine="x86_64", timeout=2)
        run.assert_called_once_with("forge-cpu-probe", [], 2, json_output=True)
        return result


def features(result: cpu.Verification) -> dict[str, cpu.ExecutionFeature]:
    assert result.features
    return {item.name: item for item in result.features}


def local_features(result: cpu.Verification) -> dict[str, cpu.ExecutionFeature]:
    assert result.scope == "helper_local" and result.local_features
    return {item.name: item for item in result.local_features}


@pytest.mark.parametrize(
    ("state", "avx", "wide"),
    [
        (0x01, False, False),
        (0x03, False, False),
        (0x05, False, False),
        (0x07, True, False),
        (0xC7, True, False),
        (0xA7, True, False),
        (0x67, True, False),
        (0xE7, True, True),
    ],
)
def test_state(tmp_path: Path, state: int, avx: bool, wide: bool) -> None:
    result = x86(tmp_path, frame(state))
    assert result.status == "available"
    assert result.registers and result.registers.xcr0 == state
    assert all(f.executable is None and f.detected is None for f in features(result).values())
    items = local_features(result)
    assert items["sse2"].executable is True
    for name in ("avx", "avx2", "fma"):
        assert items[name] == cpu.ExecutionFeature(
            name, True, "CPUID", executable=avx, execution_source="CPUID+XGETBV"
        )
    for name in ("avx512f", "avx512_vnni", "avx512_bf16", "avx512_fp16"):
        assert items[name].executable is wide
    assert items["avx512bw"].executable is False


@pytest.mark.parametrize("flags", [0, XSAVE, OSXSAVE])
def test_disabled_xgetbv(tmp_path: Path, flags: int) -> None:
    ecx = flags | AVX | FMA | 1 | (1 << 9) | (3 << 19)
    items = local_features(x86(tmp_path, frame(None, ecx=ecx)))
    for name in ("sse", "sse2", "sse3", "ssse3", "sse4.1", "sse4.2"):
        assert items[name].executable is True
    assert items["avx"].detected is True
    assert items["avx"].executable is False
    assert items["avx"].execution_source == "CPUID"


def test_prerequisites(tmp_path: Path) -> None:
    items = local_features(x86(tmp_path, frame(0xE7, ecx=XSAVE | OSXSAVE | FMA)))
    assert all(items[name].executable is False for name in ("avx2", "fma", "avx512f"))
    items = local_features(x86(tmp_path, frame(0xE7, ebx=AVX2)))
    assert items["avx512_vnni"].executable is False


@pytest.mark.parametrize(
    "output", ["", "garbage", frame(None), frame(7, ecx=AVX), frame(7) + "extra"]
)
def test_malformed(tmp_path: Path, output: str) -> None:
    result = x86(tmp_path, output)
    assert (result.status, result.reason) == ("failed", "malformed_output")
    assert all(item.executable is None for item in features(result).values())


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        ({"status": "unavailable", "reason": "tool_missing"}, "tool_missing"),
        ({"status": "failed", "reason": "execution_error"}, "execution_error"),
        ({"status": "failed", "reason": "timeout"}, "timeout"),
        ({"status": "failed", "reason": "output_limit"}, "output_limit"),
        ({"status": "failed", "exit_code": -signal.SIGILL}, "illegal_instruction"),
    ],
)
def test_failures(tmp_path: Path, outcome: dict[str, object], reason: str) -> None:
    (tmp_path / "cpuinfo").write_text("flags: avx2", encoding="utf-8")
    with patch("forge_platform.cpu.verification.run_probe", return_value=(outcome, frame(7))):
        result = cpu.verify(tmp_path, machine="amd64")
    assert (result.status, result.reason) == (outcome["status"], reason)
    assert features(result)["avx2"] == cpu.ExecutionFeature("avx2", True, "cpuinfo")


def test_denied(tmp_path: Path) -> None:
    with patch("forge_platform.cpu.verification.run_probe", side_effect=PermissionError):
        assert cpu.verify(tmp_path, machine="x86_64").reason == "execution_error"


@pytest.mark.parametrize("timeout", [0, -1, 61, float("nan"), float("inf")])
def test_deadline(timeout: float) -> None:
    with pytest.raises(ValueError):
        cpu.verify(timeout=timeout)


@pytest.mark.parametrize(
    ("part", "bits"), [("0xd08", 3), ("0xd0b", 3 | (1 << 9) | (1 << 10) | (1 << 20))]
)
def test_pi_masks(tmp_path: Path, part: str, bits: int) -> None:
    (tmp_path / "cpuinfo").write_text(
        f"CPU implementer: 0x41\nCPU part: {part}\nFeatures: sve2", encoding="utf-8"
    )
    with patch("forge_platform.cpu.verification.run_probe") as run:
        result = cpu.verify(tmp_path, machine="aarch64", reader={16: bits, 26: 0}.get)
        run.assert_not_called()
    assert result.status == "available"
    items = features(result)
    assert items["asimd"].executable is True
    assert items["fma"].execution_source == "AT_HWCAP+architecture"
    assert items["dotprod"].executable is (part == "0xd0b")
    assert items["sve2"].executable is False


def test_arm_abi_and_missing_masks(tmp_path: Path) -> None:
    (tmp_path / "cpuinfo").write_text("Features: fp asimd sve2", encoding="utf-8")
    result = cpu.verify(tmp_path, machine="armv7l", reader={16: (1 << 12) | (1 << 16), 26: 2}.get)
    items = features(result)
    assert items["neon"].executable and items["fma"].executable
    assert items["sve2"].executable is None
    result = cpu.verify(tmp_path, machine="arm64", reader={16: 3}.get)
    assert result.status == "partial"
    assert features(result)["sve2"] == cpu.ExecutionFeature("sve2", True, "cpuinfo")
    result = cpu.verify(tmp_path, machine="arm64", reader=lambda tag: None)
    assert result.status == "unavailable"
    assert features(result)["fma"].executable is None


def test_discovery_is_passive(tmp_path: Path) -> None:
    with patch("subprocess.Popen", side_effect=AssertionError) as launch:
        cpu.detect(tmp_path, machine="x86_64")
        cpu.discover_topology(tmp_path, tmp_path)
        cpu.discover_cache(tmp_path)
        report = cpu.capabilities(tmp_path, machine="x86_64")
        assert report.features and all(f.executable is None for f in report.features)
        assert "execution_source" not in asdict(report.features[0])
        LinuxPerformanceBackend(tmp_path, tmp_path).snapshot(categories=("cpu", "topology"))
        launch.assert_not_called()


@pytest.mark.parametrize(
    ("status", "code"), [("available", 0), ("partial", 0), ("unavailable", 3), ("failed", 4)]
)
def test_verify_cli(
    status: cpu.VerificationStatus,
    code: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = cpu.Verification("arm64", status, None, 3, None, None, None)
    monkeypatch.setattr(
        sys,
        "argv",
        ["forge-platform", "cpu", "verify", "--json", "--probe", "local", "--timeout", "2"],
    )
    with patch.object(cpu, "verify", return_value=result) as verify:
        assert cli.main() == code
        verify.assert_called_once_with(probe="local", timeout=2)
    assert (
        capsys.readouterr().out
        == json.dumps({"schema_version": 1, "command": "verify", **asdict(result)}, sort_keys=True)
        + "\n"
    )


def test_arm64_extensions(tmp_path: Path) -> None:
    hwcap = sum(1 << bit for bit in (0, 1, 9, 10, 14, 20, 22))
    hwcap2 = sum(1 << bit for bit in (1, 13, 14, 23))
    result = cpu.verify(tmp_path, machine="aarch64", reader={16: hwcap, 26: hwcap2}.get)
    items = features(result)
    for name in ("fp", "asimd", "fp16", "fp16_scalar", "fcma", "dotprod", "sve"):
        assert items[name].execution_source == "AT_HWCAP"
        assert items[name].executable is True
    for name in ("sve2", "bf16", "i8mm", "sme"):
        assert items[name].execution_source == "AT_HWCAP2"
        assert items[name].executable is True


def test_heterogeneous_scope(tmp_path: Path) -> None:
    (tmp_path / "cpuinfo").write_text(
        "processor: 0\nflags: avx avx2\n\nprocessor: 1\nflags: avx\n", encoding="utf-8"
    )
    result = x86(tmp_path, frame(7))
    assert features(result)["avx2"] == cpu.ExecutionFeature("avx2", None, None)
    assert local_features(result)["avx2"].executable is True
    assert features(result)["avx"] == cpu.ExecutionFeature("avx", True, "cpuinfo")
    conflict = x86(tmp_path, frame(7, ecx=XSAVE | OSXSAVE))
    assert conflict.contradictions == ("avx",)
    assert (conflict.status, conflict.reason) == ("partial", "contradictory_evidence")
    assert local_features(conflict)["avx"].detected is False
    assert features(conflict)["avx"].executable is None


def test_verified_alias(tmp_path: Path) -> None:
    from dataclasses import replace

    result = cpu.verify(tmp_path, machine="aarch64", reader={16: 3, 26: 0}.get)
    assert result.scope == "process_abi"
    assert result.hwcap_source == result.hwcap2_source == "injected"
    items = features(result)
    assert items["neon"] == replace(items["asimd"], name="neon")
