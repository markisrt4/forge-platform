"""Check Makefile dispatch with a simulated compiler target and dry runs."""

import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not shutil.which("make"), reason="GNU make unavailable")
NATIVE = Path(__file__).resolve().parents[2] / "native"


@pytest.mark.parametrize(
    ("target", "baseline"),
    [
        ("aarch64-linux-gnu", "-march=armv8-a"),
        ("aarch64-unknown-linux-android", "-march=armv8-a"),
        ("arm-linux-gnueabihf", "-march=armv7-a"),
        ("x86_64-linux-gnu", "-march=x86-64"),
        ("riscv64-linux-gnu", None),
    ],
)
def test_compiler_target(tmp_path: Path, target: str, baseline: str | None) -> None:
    compiler = tmp_path / "compiler"
    compiler.write_text(f'printf "%s\\n" "{target}"\n', encoding="utf-8")
    plan = subprocess.run(
        ["make", "-n", "forge-cpu-probe", f"CXX=sh {compiler}"],
        cwd=NATIVE,
        capture_output=True,
        text=True,
    )
    if baseline is None:
        assert plan.returncode and "Unsupported CPU compiler target" in plan.stderr
        return
    assert plan.returncode == 0
    assert "-march=native" not in plan.stdout and "-ffast-math" not in plan.stdout
    if target.startswith("x86"):
        assert baseline in plan.stdout and "cpu_probe.cpp" in plan.stdout
        assert "arm_instruction.cpp" not in plan.stdout
        return
    main = next(line for line in plan.stdout.splitlines() if "arm_main.cpp" in line)
    assert baseline in main and "+fp16" not in main and "+dotprod" not in main
    for extension in ("fp16", "dotprod"):
        lines = [line for line in plan.stdout.splitlines() if f"+{extension}" in line]
        assert len(lines) == 1 and f"-DTEST={extension} " in lines[0]


def test_default_graphics_target() -> None:
    plan = subprocess.run(["make", "-Bn"], cwd=NATIVE, capture_output=True, text=True, check=True)
    assert "egl_probe.cpp" in plan.stdout
    assert "cpu-probe" not in plan.stdout


@pytest.mark.parametrize(
    ("target", "optional"),
    [
        ("aarch64-linux-gnu", "-march=armv8-a"),
        ("arm-linux-gnueabihf", "-mfpu=neon-vfpv4"),
        ("x86_64-linux-gnu", "-mavx2"),
    ],
)
def test_benchmark_objects(target: str, optional: str) -> None:
    plan = subprocess.run(
        ["make", "-n", "forge-cpu-benchmark", f"BENCH_TARGET={target}"],
        cwd=NATIVE,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    for name in ("fcma", "sve", "sve2", "sme"):
        assert (f"-c {name}.S" in plan) == target.startswith("aarch64")
    scalar = next(line for line in plan.splitlines() if "-DKERNEL=scalar" in line)
    assert "-fno-tree-vectorize" in scalar and "-ffp-contract=off" in scalar
    assert optional in plan and "-ffast-math" not in plan and "-march=native" not in plan
    for line in plan.splitlines():
        if "-DKERNEL=simd" not in line and "-DKERNEL=fused" not in line:
            assert not any(flag in line for flag in ("-mfpu=neon", "-mavx2", "-mfma"))
