"""Filesystem operation verification regression tests."""

import errno
import os
from pathlib import Path

import pytest

from forge_platform.filesystem import verification


def test_isolated_operations(tmp_path: Path) -> None:
    sentinel = tmp_path / "sentinel"
    sentinel.write_bytes(b"preserve")
    report = verification.verify_filesystem(tmp_path)
    evidence = {item.operation: item for item in report.evidence}
    for operation in ("exclusive_create", "atomic_replace", "independent_copy"):
        assert evidence[operation].status == "available"
    assert sentinel.read_bytes() == b"preserve"
    assert list(tmp_path.iterdir()) == [sentinel]


def test_native_permission_denied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(root: Path) -> bool:
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.delattr(os, "link", raising=False)
    monkeypatch.setattr(verification, "_native_hard_link", denied)
    report = verification.verify_filesystem(tmp_path)
    missing, native = [item for item in report.evidence if item.operation == "hard_link"]
    assert missing.status == "unverified"
    assert missing.reason == "api_missing"
    assert native.status == "failed"
    assert native.reason == "permission_denied"
    assert native.errno == errno.EACCES
    assert not list(tmp_path.iterdir())


def test_missing_directory(tmp_path: Path) -> None:
    missing = tmp_path / "missing"
    report = verification.verify_filesystem(missing)
    assert all(item.status in ("failed", "unverified") for item in report.evidence)
    assert not missing.exists()
