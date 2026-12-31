"""! @brief Shared placement eligibility regression coverage."""

import pytest

from forge_platform.performance.placement import placement_rejection


@pytest.mark.parametrize(
    ("cpu", "online", "effective", "reason"),
    [
        (2, (0, 2), (2,), None),
        (2, (0,), (2,), "cpu_offline"),
        (2, (0, 2), None, "affinity_unavailable"),
        (2, (0, 2), (0,), "cpu_not_allowed"),
        (2, None, (2,), None),
        (None, None, None, None),
        (None, (0,), (2,), "no_online_allowed_cpu"),
        (None, (0, 2), (2, 3), None),
        (None, (0,), (), "no_online_allowed_cpu"),
    ],
)
def test_placement(
    cpu: int | None,
    online: tuple[int, ...] | None,
    effective: tuple[int, ...] | None,
    reason: str | None,
) -> None:
    assert placement_rejection(cpu, online, effective) == reason
