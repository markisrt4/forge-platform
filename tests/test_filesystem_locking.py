"""Regression coverage for bounded advisory locking."""

from pathlib import Path

import pytest

from forge_platform.filesystem.locking import advisory_lock


@pytest.mark.parametrize("directory", [False, True])
def test_contention(tmp_path: Path, directory: bool) -> None:
    path = tmp_path if directory else tmp_path / "lock"
    if not directory:
        path.touch()
    with advisory_lock(path, directory=directory):
        with pytest.raises(TimeoutError), advisory_lock(path, timeout=0, directory=directory):
            pytest.fail("Conflicting lock acquired")
    with advisory_lock(path, timeout=0, directory=directory):
        pass


def test_shared(tmp_path: Path) -> None:
    path = tmp_path / "lock"
    path.touch()
    with advisory_lock(path, exclusive=False), advisory_lock(path, exclusive=False, timeout=0):
        with pytest.raises(TimeoutError), advisory_lock(path, timeout=0):
            pytest.fail("Exclusive lock acquired")


def test_exception_release(tmp_path: Path) -> None:
    path = tmp_path / "lock"
    path.touch()
    with pytest.raises(ValueError), advisory_lock(path):
        raise ValueError("Transaction failed")
    with advisory_lock(path, timeout=0):
        pass


def test_symlink_refused(tmp_path: Path) -> None:
    path = tmp_path / "lock"
    path.touch()
    alias = tmp_path / "alias"
    alias.symlink_to(path)
    with pytest.raises(OSError), advisory_lock(alias):
        pytest.fail("Symbolic link accepted")


@pytest.mark.parametrize("timeout", [-1.0, float("inf"), float("nan")])
def test_invalid_timeout(tmp_path: Path, timeout: float) -> None:
    with pytest.raises(ValueError), advisory_lock(tmp_path, timeout=timeout, directory=True):
        pytest.fail("Invalid timeout accepted")
