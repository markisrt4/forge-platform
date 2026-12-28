"""Regression coverage for graphics contract validation."""

from typing import TypedDict

import pytest

from forge_platform.validation import checked


class UnionRecord(TypedDict):
    device: str | int | None


@pytest.mark.parametrize("device", ["Device #0", 0, None])
def test_union_accepts_all_members(device: object) -> None:
    record = {"device": device}
    assert checked(record, UnionRecord, "record") == record


@pytest.mark.parametrize("device", [True, 1.5, [], {}])
def test_union_rejects_invalid_members(device: object) -> None:
    with pytest.raises(ValueError, match=r"record\.device"):
        checked({"device": device}, UnionRecord, "record")


def test_union_field_remains_required() -> None:
    with pytest.raises(ValueError, match="missing required field"):
        checked({}, UnionRecord, "record")
