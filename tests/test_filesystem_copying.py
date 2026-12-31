"""Regression tests for copy and hard-link strategies."""

import errno
import os
from pathlib import Path

import pytest

from forge_platform.filesystem import copying


def test_missing_link_requires_authorization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"original")
    monkeypatch.delattr(os, "link", raising=False)
    with pytest.raises(OSError) as error:
        copying.link_or_copy(source, target)
    assert error.value.errno == errno.ENOSYS
    assert not target.exists()


def test_explicit_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"original")
    monkeypatch.delattr(os, "link", raising=False)
    assert copying.link_or_copy(source, target, allow_copy=True) == "independent_copy"
    assert not source.samefile(target)
    source.write_bytes(b"changed")
    assert target.read_bytes() == b"original"


def test_permission_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"original")

    def denied(*args: object) -> None:
        raise PermissionError(errno.EACCES, "Denied")

    monkeypatch.setattr(os, "link", denied, raising=False)
    assert copying.link_or_copy(source, target, allow_copy=True) == "independent_copy"
    assert target.read_bytes() == b"original"


def test_copy_collision(tmp_path: Path) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"new")
    target.write_bytes(b"old")
    with pytest.raises(FileExistsError):
        copying.independent_copy(source, target)
    assert target.read_bytes() == b"old"
    assert set(tmp_path.iterdir()) == {source, target}


def test_link_collision_not_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"new")
    target.write_bytes(b"old")

    def collision(*args: object) -> None:
        raise FileExistsError(errno.EEXIST, "Exists")

    def unexpected(*args: object) -> None:
        pytest.fail("Collision must not trigger fallback")

    monkeypatch.setattr(os, "link", collision, raising=False)
    monkeypatch.setattr(copying, "independent_copy", unexpected)
    with pytest.raises(FileExistsError):
        copying.link_or_copy(source, target, allow_copy=True)
    assert target.read_bytes() == b"old"
