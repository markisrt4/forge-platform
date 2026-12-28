"""Regression coverage for Forge-managed runtime inputs."""

import subprocess
from pathlib import Path

import pytest


def test_runtime_scope(tmp_path: Path) -> None:
    """Keep deployment and kernel files outside validation and correction inputs."""
    scope = pytest.importorskip("forge_ci_engine.source_scope")
    subprocess.run(["git", "init", "--quiet"], cwd=tmp_path, check=True)
    policy = Path(__file__).resolve().parents[1] / "forge-ci.toml"
    (tmp_path / policy.name).write_bytes(policy.read_bytes())
    runtime = Path("src/forge_platform/probe.py")
    deployment = Path("deploy/kernels/test_probe.py")
    kernel = Path("sources/libretech-linux/tools/probe.py")
    for relative in (runtime, deployment, kernel):
        path = tmp_path / relative
        path.parent.mkdir(parents=True)
        path.touch()
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)

    files = scope.configured_scope(tmp_path).files
    assert runtime in files
    assert deployment not in files
    assert kernel not in files
