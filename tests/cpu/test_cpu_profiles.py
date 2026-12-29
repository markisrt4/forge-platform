"""Cross-target CMake contract and runtime gate tests."""

import json
import sys
from dataclasses import replace
from unittest.mock import patch

import pytest

from forge_platform import cli, cpu

HOST = cpu.ProcessABI("x86_64", "x86_64", 64, "little", "elf")
CASE = cpu.Compilation(
    cpu.Capability("avx2", None, None, compilable=True), ("-mavx2",), True, "vpaddd", None, None
)
TOOL = cpu.CompilerReport(
    "available",
    None,
    "cc",
    "gcc",
    "13",
    "x86_64-linux-gnu",
    "x86_64",
    64,
    tests=(CASE,),
    byte_order="little",
)
COMMON = tuple(cpu.ExecutionFeature(name, True, "cpuinfo") for name in ("avx", "avx2"))
LOCAL = tuple(
    cpu.ExecutionFeature(name, True, "CPUID", executable=True) for name in ("avx", "avx2")
)
VERIFIED = cpu.Verification(
    "x86_64", "available", None, None, None, None, COMMON, "helper_local", LOCAL
)


@pytest.mark.parametrize("name", cpu.PROFILE_NAMES)
def test_policy(name: str) -> None:
    with (
        patch("forge_platform.cpu.profiles.compiler", return_value=TOOL),
        patch("forge_platform.cpu.profiles.process_abi", return_value=HOST),
        patch("forge_platform.cpu.profiles._local", return_value=True),
        patch("forge_platform.cpu.profiles.verify", return_value=VERIFIED) as run,
    ):
        result = cpu.profile(name)
    assert result.schema_version == 1 and result.fallback == "portable"
    assert run.call_count == int(name == "native-local")
    assert not any(opt.startswith("-m") or opt == "-ffast-math" for opt in result.baseline_options)
    if name in ("native-local", "runtime-dispatch"):
        variant = result.variants[0]
        assert variant.runtime_guard and variant.requires == ("avx", "avx2")
        assert "-mavx2" in variant.compile_options and "-fno-lto" in variant.compile_options
    else:
        assert not result.variants
    if name == "auto-vectorized":
        assert result.reason == "vectorization_unconfirmed"


def test_cross_target() -> None:
    target = "aarch64-linux-gnu"
    case = replace(
        CASE,
        feature=cpu.Capability("neon", None, None, compilable=True),
        flags=("-march=armv8-a",),
        instruction="add",
    )
    tool = replace(TOOL, target=target, architecture="aarch64", tests=(case,))
    with (
        patch("forge_platform.cpu.profiles.compiler", return_value=tool),
        patch("forge_platform.cpu.profiles.process_abi", return_value=HOST),
        patch("forge_platform.cpu.profiles.verify", side_effect=AssertionError),
    ):
        report = cpu.profile("runtime-dispatch", target=target)
        assert report.variants[0].requires == ("neon", "fp") and report.host_execution is None
        assert cpu.profile("native-local", target=target).status == "unavailable"
        assert cpu.profile("native-local").status == "unavailable"
        assert cpu.profile(target="other").reason == "target_mismatch"


@pytest.mark.parametrize(
    "evidence",
    [
        replace(VERIFIED, features=None),
        replace(VERIFIED, local_features=None),
        replace(VERIFIED, contradictions=("avx2",)),
    ],
)
def test_native_requires_agreement(evidence: cpu.Verification) -> None:
    with (
        patch("forge_platform.cpu.profiles.compiler", return_value=TOOL),
        patch("forge_platform.cpu.profiles._local", return_value=True),
        patch("forge_platform.cpu.profiles.verify", return_value=evidence),
    ):
        report = cpu.profile("native-local")
    assert report.reason == "portable_only" and not report.variants


def test_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with (
        patch.object(
            sys,
            "argv",
            ["forge-platform", "cpu", "profile", "--profile", "runtime-dispatch", "--json"],
        ),
        patch("forge_platform.cpu.profiles.compiler", return_value=TOOL),
    ):
        assert cli.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["schema_version"] == 1 and report["command"] == "profile"
    assert report["variants"][0]["requires"] == ["avx", "avx2"]


def test_unconfirmed_codegen_is_excluded() -> None:
    with patch(
        "forge_platform.cpu.profiles.compiler",
        return_value=replace(TOOL, tests=(replace(CASE, instruction=None),)),
    ):
        result = cpu.profile("runtime-dispatch")
    assert result.reason == "portable_only" and not result.variants


def test_extended_architecture_floor() -> None:
    case = replace(
        CASE,
        feature=cpu.Capability("dotprod", None, None, compilable=True),
        flags=("-march=armv8.2-a+dotprod",),
        instruction="sdot",
    )
    with patch(
        "forge_platform.cpu.profiles.compiler",
        return_value=replace(
            TOOL, architecture="aarch64", target="aarch64-linux-gnu", tests=(case,)
        ),
    ):
        result = cpu.profile("runtime-dispatch")
    assert result.variants[0].minimum_isa == "armv8.2-a"
    assert result.variants[0].requires == ("neon", "fp", "dotprod")


def test_compiler_failure_blocks_build_options() -> None:
    with patch(
        "forge_platform.cpu.profiles.compiler",
        return_value=cpu.CompilerReport("failed", "timeout", "cc"),
    ):
        report = cpu.profile()
    assert report.status == "failed" and report.reason == "timeout"
    assert not report.baseline_options and not report.variants
