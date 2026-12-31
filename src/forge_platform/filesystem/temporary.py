"""! @brief Private temporary directories and destination-local staging."""

import errno
import os
import shutil
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def private_directory(parent: Path | None = None) -> Iterator[Path]:
    """! @brief Allocate a private directory beneath a trusted parent.
    @param parent Existing trusted parent, or the runtime temporary directory.
    @return Context manager yielding the temporary directory.
    """
    path = Path(tempfile.mkdtemp(prefix="forge-fs-", dir=parent)).absolute()
    original = path.lstat()
    try:
        yield path
    finally:
        current: os.stat_result | None
        try:
            current = path.lstat()
        except FileNotFoundError:
            current = None
        if current is not None:
            if not stat.S_ISDIR(current.st_mode) or (current.st_dev, current.st_ino) != (
                original.st_dev,
                original.st_ino,
            ):
                raise OSError(errno.ESTALE, "Temporary directory identity changed", str(path))
            shutil.rmtree(path)


@contextmanager
def destination_stage(destination: Path) -> Iterator[Path]:
    """! @brief Allocate private staging beside a destination on the same filesystem.
    @param destination Intended publication path beneath a trusted existing parent.
    @return Context manager yielding the staging directory.
    """
    with private_directory(destination.parent.resolve(strict=True)) as path:
        yield path
