"""Temporary resource lifecycle regression tests."""

import errno
from pathlib import Path

import pytest

from forge_platform.filesystem.temporary import destination_stage, private_directory


def test_private_directory(tmp_path: Path) -> None:
    with private_directory(tmp_path) as stage:
        assert stage.parent == tmp_path
        assert stage.stat().st_mode & 0o777 == 0o700
        (stage / "payload").write_bytes(b"forge")
    assert not stage.exists()


def test_exception_cleanup(tmp_path: Path) -> None:
    with pytest.raises(ValueError), private_directory(tmp_path) as stage:
        raise ValueError("failed transaction")
    assert not list(tmp_path.iterdir())


def test_destination_stage(tmp_path: Path) -> None:
    destination = tmp_path / "destination"
    with destination_stage(destination) as stage:
        assert stage.parent == tmp_path.resolve()
        assert stage.stat().st_dev == tmp_path.stat().st_dev
        assert not destination.exists()
    assert not list(tmp_path.iterdir())


def test_replaced_directory_preserved(tmp_path: Path) -> None:
    original = tmp_path / "original"
    with pytest.raises(OSError) as error, private_directory(tmp_path) as stage:
        stage.rename(original)
        stage.mkdir()
        (stage / "sentinel").write_bytes(b"preserve")
    assert error.value.errno == errno.ESTALE
    assert (stage / "sentinel").read_bytes() == b"preserve"
    assert original.is_dir()
