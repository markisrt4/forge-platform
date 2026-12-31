"""Filesystem CLI regression coverage."""

import json
import sys
from pathlib import Path

import pytest

from forge_platform import cli
from forge_platform.filesystem.contracts import CapabilityEvidence, FilesystemCapabilities


@pytest.mark.parametrize("command", ["detect", "capabilities"])
def test_passive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    def unexpected(path: Path) -> FilesystemCapabilities:
        pytest.fail("Passive discovery invoked active verification")

    monkeypatch.setattr(cli, "verify_filesystem", unexpected)
    monkeypatch.setattr(
        sys, "argv", ["forge-platform", "filesystem", command, "--path", str(tmp_path), "--json"]
    )
    assert cli.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["schema_version"] == 1
    assert report["command"] == command
    assert report["path"] == str(tmp_path.resolve())
    assert all(item["source"] == "runtime" for item in report["evidence"])
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("status", "expected", "exit_code"),
    [("available", "available", 0), ("failed", "failed", 4)],
)
def test_verify(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    status: str,
    expected: str,
    exit_code: int,
) -> None:
    evidence = CapabilityEvidence(
        "hard_link", "probe", "available" if status == "available" else "failed"
    )
    monkeypatch.setattr(
        cli, "verify_filesystem", lambda path: FilesystemCapabilities(str(path), (evidence,))
    )
    monkeypatch.setattr(
        sys, "argv", ["forge-platform", "filesystem", "verify", "--path", str(tmp_path), "--json"]
    )
    assert cli.main() == exit_code
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == expected
    assert report["evidence"][-1]["source"] == "probe"


def test_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    evidence = (
        CapabilityEvidence("hard_link", "probe", "failed", "permission_denied"),
        CapabilityEvidence("atomic_replace", "probe", "available"),
    )
    monkeypatch.setattr(
        cli, "verify_filesystem", lambda path: FilesystemCapabilities(str(path), evidence)
    )
    monkeypatch.setattr(
        sys, "argv", ["forge-platform", "filesystem", "verify", "--path", str(tmp_path), "--json"]
    )
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)["status"] == "partial"


def test_invalid_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        sys, "argv", ["forge-platform", "filesystem", "verify", "--path", str(tmp_path / "missing")]
    )
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2
