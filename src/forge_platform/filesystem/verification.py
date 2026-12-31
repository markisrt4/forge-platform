"""! @brief Isolated filesystem operation probes."""

import errno
import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from forge_platform.filesystem.contracts import (
    CapabilityEvidence,
    FilesystemCapabilities,
    Operation,
    Reason,
)
from forge_platform.runner import Status


def _failure(operation: Operation, error: OSError) -> CapabilityEvidence:
    reason: Reason = "io_error"
    status: Status = "failed"
    if error.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
        reason = "permission_denied"
    elif error.errno in (errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP):
        reason = "unsupported_operation"
        status = "unsupported"
    elif error.errno == errno.EEXIST:
        reason = "destination_exists"
    return CapabilityEvidence(operation, "probe", status, reason, error.errno, str(error))


def _hard_link(root: Path) -> bool:
    source, target = root / "source", root / "target"
    source.write_bytes(b"forge")
    os.link(source, target)
    return source.samefile(target)


def _symbolic_link(root: Path) -> bool:
    source, target = root / "source", root / "target"
    source.write_bytes(b"forge")
    os.symlink(source.name, target)
    return target.is_symlink() and target.read_bytes() == b"forge"


def _exclusive_create(root: Path) -> bool:
    target = root / "target"
    with target.open("xb") as stream:
        stream.write(b"forge")
    try:
        with target.open("xb"):
            pass
    except FileExistsError:
        return target.read_bytes() == b"forge"
    return False


def _replace(root: Path) -> bool:
    source, target = root / "source", root / "target"
    source.write_bytes(b"new")
    target.write_bytes(b"old")
    os.replace(source, target)
    return not source.exists() and target.read_bytes() == b"new"


def _copy(root: Path) -> bool:
    source, target = root / "source", root / "target"
    source.write_bytes(b"forge")
    shutil.copyfile(source, target)
    return not source.samefile(target) and target.read_bytes() == b"forge"


def _case_sensitive(root: Path) -> bool:
    (root / "forge").write_bytes(b"forge")
    return not (root / "FORGE").exists()


def verify_filesystem(path: Path) -> FilesystemCapabilities:
    """! @brief Exercise operations in isolated directories beneath an existing directory.
    @param path Existing directory on the filesystem to verify.
    @return Path-scoped observations, including native operation errors.
    """
    probes: tuple[tuple[Operation, str | None, Callable[[Path], bool]], ...] = (
        ("hard_link", "link", _hard_link),
        ("symbolic_link", "symlink", _symbolic_link),
        ("exclusive_create", None, _exclusive_create),
        ("atomic_replace", "replace", _replace),
        ("independent_copy", None, _copy),
        ("case_sensitive", None, _case_sensitive),
    )
    evidence: list[CapabilityEvidence] = []
    for operation, api, probe in probes:
        if api is not None and not callable(getattr(os, api, None)):
            evidence.append(CapabilityEvidence(operation, "probe", "unverified", "api_missing"))
            continue
        try:
            with tempfile.TemporaryDirectory(prefix="forge-fs-", dir=path) as directory:
                passed = probe(Path(directory))
        except OSError as error:
            evidence.append(_failure(operation, error))
            continue
        if passed:
            evidence.append(CapabilityEvidence(operation, "probe", "available"))
        elif operation == "case_sensitive":
            evidence.append(
                CapabilityEvidence(operation, "probe", "unsupported", "unsupported_operation")
            )
        else:
            evidence.append(
                CapabilityEvidence(operation, "probe", "failed", detail="Unexpected result")
            )
    return FilesystemCapabilities(str(path), tuple(evidence))
