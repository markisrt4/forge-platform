"""! @brief Atomic publication without destination replacement."""

import ctypes
import errno
import os
from pathlib import Path

_AT_FDCWD = -100
_RENAME_NOREPLACE = 1


def publish_no_replace(source: Path, destination: Path) -> None:
    """! @brief Atomically rename an entry without replacing an existing destination.
    @param source Prepared entry beneath a trusted parent.
    @param destination Unoccupied entry on the same filesystem.
    @note Native errors propagate; no non-atomic fallback is attempted.
    """
    source_bytes, destination_bytes = os.fsencode(source), os.fsencode(destination)
    if b"\x00" in source_bytes or b"\x00" in destination_bytes:
        raise ValueError("Embedded null byte in publication path")
    rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if rename is None:
        raise OSError(errno.ENOSYS, "Native renameat2 API unavailable")
    rename.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    rename.restype = ctypes.c_int
    if (
        rename(
            _AT_FDCWD, source_bytes, _AT_FDCWD, destination_bytes, _RENAME_NOREPLACE
        )
        != 0
    ):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(source), None, str(destination))
