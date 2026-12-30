"""Regression checks for independent release artifact scripts."""

import hashlib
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


@pytest.mark.parametrize("fault", [None, "artifact", "provenance", "tag", "api"])
def test_certification_evidence(monkeypatch, tmp_path, fault):
    """Exercise successful certification and fail-closed evidence checks."""
    module = load("certify_artifacts")
    monkeypatch.chdir(tmp_path)
    repo = "markisrt4/forge-platform"
    revision = "a" * 40
    names = {
        "wheel": "forge_platform-0.3.0-py3-none-any.whl",
        "sdist": "forge_platform-0.3.0.tar.gz",
        "sdk-source": "forge-platform-sdk-0.3.0.tar.gz",
    }
    payload = {name: name.encode() for name in names.values()}
    records = [
        {"id": key, "file": name, "size": len(payload[name]),
         "sha256": hashlib.sha256(payload[name]).hexdigest()}
        for key, name in names.items()
    ]
    raw = json.dumps({
        "schema_version": 1, "repository": repo, "version": "0.3.0",
        "tag": "v0.3.0", "revision": revision, "workflow": "publish-release.yml",
        "run_id": 123, "request_id": "test", "artifacts": records,
    }).encode()
    payload["forge-provenance.json"] = raw
    payload["SHA256SUMS"] = "".join(
        f"{item['sha256']}  {item['file']}\n" for item in records
    ).encode()
    release = {
        "tag_name": "v0.3.0", "draft": False, "prerelease": False,
        "assets": [{"name": name} for name in payload],
    }
    run = {
        "head_sha": revision, "conclusion": "success", "run_attempt": 1,
        "path": ".github/workflows/publish-release.yml",
        "display_title": "Forge publication / test",
    }
    for key, value in {
        "GITHUB_REPOSITORY": repo, "VERSION": "0.3.0",
        "EXPECTED_SHA": revision, "PUBLICATION_RUN": "123", "RELEASE_ID": "456",
        "PROVENANCE_SHA256": hashlib.sha256(raw).hexdigest(),
    }.items():
        monkeypatch.setenv(key, value)
    tag_reads = 0

    def api(path):
        nonlocal tag_reads
        if fault == "api":
            raise OSError("API unavailable")
        if path.endswith("/releases/456"):
            return release
        if path.endswith("/actions/runs/123"):
            return run
        assert path.endswith("/commits/v0.3.0")
        tag_reads += 1
        return {"sha": "b" * 40 if fault == "tag" and tag_reads > 1 else revision}

    def download(args, **kwargs):
        assert kwargs["check"]
        destination = Path(args[args.index("--dir") + 1])
        if args[1] == "run":
            (destination / "forge-provenance.json").write_bytes(
                raw + b" " if fault == "provenance" else raw
            )
        else:
            for name, data in payload.items():
                (destination / name).write_bytes(
                    data + b"x" if fault == "artifact" and name == names["wheel"] else data
                )

    monkeypatch.setattr(module, "api", api)
    monkeypatch.setattr(module.subprocess, "run", download)
    if fault is None:
        module.main()
        assert tag_reads == 2
    else:
        error, message = {
            "artifact": (ValueError, "Artifact integrity mismatch"),
            "provenance": (ValueError, "Actions and release provenance differ"),
            "tag": (ValueError, "Tag changed during download"),
            "api": (OSError, "API unavailable"),
        }[fault]
        with pytest.raises(error, match=message):
            module.main()
