"""! @brief Explicit exclusive creation and transactional file replacement."""

import os
from pathlib import Path

from forge_platform.filesystem.temporary import destination_stage


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _write(path: Path, data: bytes, mode: int, durable: bool) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        if durable:
            os.fsync(stream.fileno())


def exclusive_create(
    destination: Path, data: bytes, *, mode: int = 0o600, durable: bool = False
) -> None:
    """! @brief Create a new file without overwriting an existing entry.
    @param destination New file beneath a trusted existing parent.
    @param data Content to write.
    @param mode Requested creation permissions, restricted by umask.
    @param durable Request file and parent directory synchronization.
    @return None. Write failures may leave a partially written new file.
    """
    _write(destination, data, mode, durable)
    if durable:
        _sync_directory(destination.parent)


def atomic_write(
    destination: Path, data: bytes, *, mode: int = 0o600, durable: bool = False
) -> None:
    """! @brief Prepare complete content before atomically replacing a file entry.
    @param destination File entry beneath a trusted existing parent.
    @param data Replacement content.
    @param mode Requested new file permissions, restricted by umask.
    @param durable Request file and directory synchronization.
    @return None. Synchronization failure after replacement does not undo publication.
    """
    destination = destination.absolute()
    with destination_stage(destination) as stage:
        source = stage / "payload"
        _write(source, data, mode, durable)
        os.replace(source, destination)
        if durable:
            _sync_directory(stage)
            _sync_directory(destination.parent)
