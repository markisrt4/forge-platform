"""Regression tests for filesystem write operations."""

import errno
from pathlib import Path

import pytest

from forge_platform.filesystem import writes


def test_exclusive_create(tmp_path: Path) -> None:
    destination = tmp_path / "file"
    writes.exclusive_create(destination, b"original")
    with pytest.raises(FileExistsError):
        writes.exclusive_create(destination, b"replacement")
    assert destination.read_bytes() == b"original"


def test_exclusive_create_dangling_symlink(tmp_path: Path) -> None:
    destination = tmp_path / "file"
    destination.symlink_to("missing")
    with pytest.raises(FileExistsError):
        writes.exclusive_create(destination, b"replacement")
    assert destination.is_symlink()
    assert not (tmp_path / "missing").exists()


def test_atomic_write(tmp_path: Path) -> None:
    destination = tmp_path / "file"
    destination.write_bytes(b"original")
    writes.atomic_write(destination, b"replacement")
    assert destination.read_bytes() == b"replacement"
    assert list(tmp_path.iterdir()) == [destination]


def test_preparation_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    destination = tmp_path / "file"
    destination.write_bytes(b"original")

    def fail(path: Path, data: bytes, mode: int, durable: bool) -> None:
        path.write_bytes(b"partial")
        raise OSError(errno.ENOSPC, "No space")

    monkeypatch.setattr(writes, "_write", fail)
    with pytest.raises(OSError):
        writes.atomic_write(destination, b"replacement")
    assert destination.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [destination]


def test_post_publication_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    destination = tmp_path / "file"

    def fail(path: Path) -> None:
        raise OSError(errno.EIO, "Synchronization failed")

    monkeypatch.setattr(writes, "_sync_directory", fail)
    with pytest.raises(OSError):
        writes.atomic_write(destination, b"published", durable=True)
    assert destination.read_bytes() == b"published"
    assert list(tmp_path.iterdir()) == [destination]
