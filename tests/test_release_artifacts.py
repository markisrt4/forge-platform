"""Regression checks for independent release artifact scripts."""

import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    """Load a repository release script without installing it."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("version", ["../bad", "0.3", "v0.3.0"])
def test_invalid_version(monkeypatch, version):
    """Reject unsafe version strings before invoking build tools."""
    module = load("release_artifacts")
    monkeypatch.setenv("VERSION", version)
    monkeypatch.setenv("EXPECTED_SHA", "a" * 40)
    monkeypatch.setenv("REQUEST_ID", "test")
    with patch.object(module.subprocess, "run") as run:
        with pytest.raises(ValueError, match="Invalid release version"):
            module.main()
        run.assert_not_called()


def test_missing_sdk(monkeypatch, tmp_path):
    """Do not publish a Python-only release under the SDK contract."""
    module = load("release_artifacts")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.3.0"\n')
    monkeypatch.setenv("VERSION", "0.3.0")
    monkeypatch.setenv("EXPECTED_SHA", "a" * 40)
    monkeypatch.setenv("REQUEST_ID", "test")
    with patch.object(module.subprocess, "check_output", return_value="a" * 40):
        with patch.object(module.subprocess, "run") as run:
            with pytest.raises(ValueError, match="Native SDK missing"):
                module.main()
            run.assert_not_called()


def test_certification_rejects_wrong_release(monkeypatch):
    """Reject a draft before downloading or installing any artifacts."""
    module = load("certify_artifacts")
    for key, value in {
        "GITHUB_REPOSITORY": "markisrt4/forge-platform",
        "VERSION": "0.3.0",
        "EXPECTED_SHA": "a" * 40,
        "PUBLICATION_RUN": "123",
        "RELEASE_ID": "456",
        "PROVENANCE_SHA256": "b" * 64,
    }.items():
        monkeypatch.setenv(key, value)
    with patch.object(module.subprocess, "check_output", return_value=json.dumps(
        {"tag_name": "v0.3.0", "draft": True, "prerelease": False}
    )):
        with patch.object(module.subprocess, "run") as run:
            with pytest.raises(ValueError, match="Release mismatch"):
                module.main()
            run.assert_not_called()
