"""! @brief Independent copying and explicit hard-link fallback."""

import errno
import os
import shutil
from pathlib import Path
from typing import Literal

from forge_platform.filesystem.publication import publish_no_replace
from forge_platform.filesystem.temporary import destination_stage

TransferMethod = Literal["hard_link", "independent_copy"]


def independent_copy(source: Path, destination: Path) -> None:
    """! @brief Copy file content independently and publish without replacement.
    @param source Trusted regular source file.
    @param destination New entry beneath a trusted existing parent.
    @return None. Source metadata and crash durability are not guaranteed.
    """
    with destination_stage(destination) as stage:
        payload = stage / "payload"
        with source.open("rb") as reader, payload.open("xb") as writer:
            shutil.copyfileobj(reader, writer)
        publish_no_replace(payload, destination)


def link_or_copy(
    source: Path, destination: Path, *, allow_copy: bool = False
) -> TransferMethod:
    """! @brief Attempt a hard link with explicitly authorized independent copying.
    @param source Trusted regular source file, not a symbolic link.
    @param destination New entry beneath a trusted existing parent.
    @param allow_copy Permit independent copying when linking is unavailable or denied.
    @return Actual transfer method used.
    """
    link = getattr(os, "link", None)
    if not callable(link):
        if not allow_copy:
            raise OSError(errno.ENOSYS, "Python hard-link API unavailable")
    else:
        try:
            link(source, destination)
            return "hard_link"
        except OSError as error:
            if not allow_copy or error.errno not in (
                errno.ENOSYS,
                errno.ENOTSUP,
                errno.EOPNOTSUPP,
                errno.EACCES,
                errno.EPERM,
                errno.EXDEV,
            ):
                raise
    independent_copy(source, destination)
    return "independent_copy"
