"""! @brief Regression coverage for comparative trial scheduling."""

import pytest

from forge_platform.performance.scheduling import schedule_trials


@pytest.mark.parametrize("interleaved", [False, True])
def test_empty_schedule(interleaved: bool) -> None:
    assert schedule_trials([], 3, interleaved) == []
    assert schedule_trials([2], 3, interleaved) == [2, 2, 2]
    assert schedule_trials([2, 5], 0, interleaved) == []


def test_sequential_schedule() -> None:
    assert schedule_trials([2, 5, 9], 2, False) == [2, 2, 5, 5, 9, 9]


def test_rotating_schedule() -> None:
    active = [2, 5, 9]
    expected = [2, 5, 9, 5, 9, 2, 9, 2, 5, 2, 5, 9]
    assert schedule_trials(active, 4, True) == expected
    assert schedule_trials(active, 4, True) == expected
    assert active == [2, 5, 9]
