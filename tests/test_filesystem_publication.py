"""Regression coverage for native no-replace publication."""

import errno
from pathlib import Path

import pytest

from forge_platform.filesystem import publication


def _publish(source: Path, destination: Path) -> None:
    try:
        publication.publish_no_replace(source, destination)
    except OSError as error:
        if error.errno in (errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP):
            pytest.skip("Native no-replace publication unavailable")
        raise


def test_publish(tmp_path: Path) -> None:
    source, destination = tmp_path / "source", tmp_path / "destination"
    source.write_bytes(b"forge")
    _publish(source, destination)
    assert not source.exists()
    assert destination.read_bytes() == b"forge"


@pytest.mark.parametrize("symlink", [False, True])
def test_collision(tmp_path: Path, symlink: bool) -> None:
    source, destination = tmp_path / "source", tmp_path / "destination"
    source.write_bytes(b"new")
    if symlink:
        destination.symlink_to("missing")
    else:
        destination.write_bytes(b"old")
    with pytest.raises(FileExistsError):
        _publish(source, destination)
    assert source.read_bytes() == b"new"
    if symlink:
        assert destination.is_symlink()
        assert not (tmp_path / "missing").exists()
    else:
        assert destination.read_bytes() == b"old"


def test_missing_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(publication.ctypes, "CDLL", lambda *args, **kwargs: object())
    source, destination = tmp_path / "source", tmp_path / "destination"
    source.write_bytes(b"forge")
    with pytest.raises(OSError) as error:
        publication.publish_no_replace(source, destination)
    assert error.value.errno == errno.ENOSYS
    assert source.read_bytes() == b"forge"
    assert not destination.exists()
