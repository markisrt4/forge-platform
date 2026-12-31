"""Failure injection for filesystem transactions."""

import errno
from pathlib import Path

import pytest

from forge_platform.filesystem import copying, publication, writes


def _fail(*args: object) -> None:
    raise OSError(errno.EIO, "Injected failure")


def test_copy_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"original")
    monkeypatch.setattr(copying.shutil, "copyfileobj", _fail)
    with pytest.raises(OSError):
        copying.independent_copy(source, target)
    assert source.read_bytes() == b"original"
    assert set(tmp_path.iterdir()) == {source}


def test_copy_publication_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"original")
    monkeypatch.setattr(copying, "publish_no_replace", _fail)
    with pytest.raises(OSError):
        copying.independent_copy(source, target)
    assert source.read_bytes() == b"original"
    assert set(tmp_path.iterdir()) == {source}


def test_replace_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "target"
    target.write_bytes(b"original")
    monkeypatch.setattr(writes.os, "replace", _fail)
    with pytest.raises(OSError):
        writes.atomic_write(target, b"replacement")
    assert target.read_bytes() == b"original"
    assert set(tmp_path.iterdir()) == {target}


@pytest.mark.parametrize("invalid_source", [False, True])
def test_native_null_path(tmp_path: Path, invalid_source: bool) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"original")
    with pytest.raises(ValueError):
        publication.publish_no_replace(
            Path(str(source) + "\x00suffix") if invalid_source else source,
            target if invalid_source else Path(str(target) + "\x00suffix"),
        )
    assert source.read_bytes() == b"original"
    assert not target.exists()
