"""Regression coverage for passive filesystem discovery."""

import os
from pathlib import Path

import pytest

from forge_platform.filesystem.discovery import (
    discover_mount,
    parse_mountinfo,
    read_mounts,
    runtime_capabilities,
    storage_capacity,
)


def test_mountinfo() -> None:
    mounts = parse_mountinfo(
        "invalid\n"
        "x 1 8:1 / / rw - ext4 /dev/test rw\n"
        r"12 1 8:1 / /some\040path ro,nosuid shared:1 - ext4 /dev/test rw"
    )
    assert len(mounts) == 1
    assert mounts[0].mountpoint == "/some path"
    assert mounts[0].options == ("ro", "nosuid")
    assert mounts[0].filesystem == "ext4"


def test_mount_selection(tmp_path: Path) -> None:
    path = tmp_path.resolve()
    device = path.stat().st_dev
    identity = f"{os.major(device)}:{os.minor(device)}"
    encoded = str(path).replace("\\", r"\134").replace(" ", r"\040")
    mounts = parse_mountinfo(
        f"1 0 {identity} / / rw - ext4 root rw\n"
        f"2 1 {identity} / {encoded} rw - ext4 nested rw\n"
        f"3 1 0:0 / {encoded} rw - tmpfs unrelated rw"
    )
    assert discover_mount(path, mounts) == mounts[1]
    assert discover_mount(path, (*mounts, mounts[1])) is None
    assert discover_mount(path / "missing", mounts) is None


def test_missing_runtime_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(os, "link", raising=False)
    report = runtime_capabilities(tmp_path)
    hard_link = next(item for item in report.evidence if item.operation == "hard_link")
    assert hard_link.source == "runtime"
    assert hard_link.status == "unavailable"
    assert hard_link.reason == "api_missing"
    assert not list(tmp_path.iterdir())


def test_capacity(tmp_path: Path) -> None:
    capacity = storage_capacity(tmp_path)
    assert capacity is not None
    assert capacity["total_bytes"] >= capacity["free_bytes"]
    assert capacity["free_bytes"] >= capacity["available_bytes"]
    assert not list(tmp_path.iterdir())


def test_restricted_discovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(*args: object, **kwargs: object) -> None:
        raise PermissionError("restricted")

    monkeypatch.setattr(Path, "read_text", denied)
    monkeypatch.setattr(os, "statvfs", denied)
    assert read_mounts() == ()
    assert storage_capacity(tmp_path) is None
