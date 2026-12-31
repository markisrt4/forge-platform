"""! @brief Isolated filesystem operation probes."""

import ctypes
import errno
import fcntl
import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import replace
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


def _native_hard_link(root: Path) -> bool:
    source, target = root / "source", root / "target"
    source.write_bytes(b"forge")
    link = getattr(ctypes.CDLL(None, use_errno=True), "link", None)
    if link is None:
        raise OSError(errno.ENOSYS, "Native link API unavailable")
    link.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    link.restype = ctypes.c_int
    if link(os.fsencode(source), os.fsencode(target)) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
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


def _no_replace(root: Path) -> bool:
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
    source, target = root / "source", root / "target"
    source.write_bytes(b"new")
    target.write_bytes(b"old")

    def publish() -> None:
        if rename(-100, os.fsencode(source), -100, os.fsencode(target), 1) != 0:
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code))

    try:
        publish()
    except FileExistsError:
        if source.read_bytes() != b"new" or target.read_bytes() != b"old":
            return False
    else:
        return False
    target.unlink()
    publish()
    return not source.exists() and target.read_bytes() == b"new"


def _copy(root: Path) -> bool:
    source, target = root / "source", root / "target"
    source.write_bytes(b"forge")
    shutil.copyfile(source, target)
    return not source.samefile(target) and target.read_bytes() == b"forge"


def _case_sensitive(root: Path) -> bool:
    (root / "forge").write_bytes(b"forge")
    return not (root / "FORGE").exists()


def _lock(root: Path, directory: bool) -> bool:
    target = root if directory else root / "lock"
    if not directory:
        target.touch()
    first = os.open(target, os.O_RDONLY)
    try:
        second = os.open(target, os.O_RDONLY)
        try:
            fcntl.flock(first, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                fcntl.flock(second, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                fcntl.flock(first, fcntl.LOCK_UN)
                fcntl.flock(second, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            return False
        finally:
            os.close(second)
    finally:
        os.close(first)


def _file_lock(root: Path) -> bool:
    return _lock(root, False)


def _directory_lock(root: Path) -> bool:
    return _lock(root, True)


def _permissions(root: Path) -> bool:
    target = root / "target"
    target.touch()
    for mode in (0o600, 0o400):
        target.chmod(mode)
        if target.stat().st_mode & 0o777 != mode:
            return False
    return True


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
        ("atomic_no_replace", None, _no_replace),
        ("independent_copy", None, _copy),
        ("case_sensitive", None, _case_sensitive),
        ("file_lock", None, _file_lock),
        ("directory_lock", None, _directory_lock),
        ("permission_control", "chmod", _permissions),
    )
    mechanisms: dict[Operation, str] = {
        "hard_link": "os.link",
        "symbolic_link": "os.symlink",
        "exclusive_create": "open.xb",
        "atomic_replace": "os.replace",
        "atomic_no_replace": "libc.renameat2",
        "independent_copy": "shutil.copyfile",
        "case_sensitive": "path.lookup",
        "file_lock": "fcntl.flock",
        "directory_lock": "fcntl.flock",
        "permission_control": "os.chmod",
    }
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
    evidence = [replace(item, mechanism=mechanisms[item.operation]) for item in evidence]
    if not callable(getattr(os, "link", None)):
        try:
            with tempfile.TemporaryDirectory(prefix="forge-fs-", dir=path) as directory:
                passed = _native_hard_link(Path(directory))
        except OSError as error:
            result = _failure("hard_link", error)
            evidence.append(
                CapabilityEvidence(
                    result.operation,
                    result.source,
                    result.status,
                    result.reason,
                    result.errno,
                    f"libc link: {error}",
                    "libc.link",
                )
            )
        else:
            status: Status = "available" if passed else "failed"
            evidence.append(
                CapabilityEvidence("hard_link", "probe", status, mechanism="libc.link")
            )
    return FilesystemCapabilities(str(path), tuple(evidence))
