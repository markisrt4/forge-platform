"""! @brief Bounded POSIX advisory locking of existing files and directories."""

import errno
import fcntl
import math
import os
import stat
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def advisory_lock(
    path: Path, *, exclusive: bool = True, timeout: float = 5.0, directory: bool = False
) -> Iterator[None]:
    """! @brief Acquire an advisory lock on an existing trusted filesystem entry.
    @param path Existing regular file or directory; final symlinks are refused.
    @param exclusive Request exclusive rather than shared locking.
    @param timeout Maximum contention wait in seconds; zero attempts once.
    @param directory Require a directory rather than a regular file.
    @return Context manager releasing the descriptor and lock on exit.
    """
    if not math.isfinite(timeout) or timeout < 0:
        raise ValueError("Lock timeout must be finite and nonnegative")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    if directory:
        flags |= os.O_DIRECTORY
    descriptor = os.open(path, flags)
    try:
        mode = os.fstat(descriptor).st_mode
        if not (stat.S_ISDIR(mode) if directory else stat.S_ISREG(mode)):
            raise OSError(errno.EINVAL, "Unexpected lock entry type", str(path))
        operation = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(descriptor, operation | fcntl.LOCK_NB)
                break
            except BlockingIOError as error:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(errno.ETIMEDOUT, "Lock contention", str(path)) from error
                time.sleep(min(0.05, remaining))
        yield
    finally:
        os.close(descriptor)
