"""Regression coverage for shared benchmark conditions."""

from unittest.mock import Mock

import pytest

from forge_platform.performance.conditions import Cooldown, capture_context


@pytest.mark.parametrize("value", [None, float("nan"), float("inf"), -float("inf")])
def test_unavailable_temperature(value: float | None) -> None:
    backend = Mock()
    backend.snapshot.return_value.thermal.maximum_celsius = value
    pause = Mock()
    budget = Cooldown(60, 1)
    assert budget.wait(backend, clock=lambda: 0.0, sleep=pause) == "temperature_unavailable"
    assert budget.remaining == 1
    pause.assert_not_called()


@pytest.mark.parametrize("value", [59.0, 60.0])
def test_immediate_acceptance(value: float) -> None:
    backend = Mock()
    backend.snapshot.return_value.thermal.maximum_celsius = value
    pause = Mock()
    budget = Cooldown(60, 0)
    assert budget.wait(backend, clock=lambda: 0.0, sleep=pause) is None
    pause.assert_not_called()


def test_disabled_cooldown() -> None:
    backend = Mock()
    assert Cooldown(None, 1).wait(backend) is None
    backend.snapshot.assert_not_called()


def test_shared_budget() -> None:
    backend = Mock()
    elapsed = 0.0
    waits: list[float] = []

    def clock() -> float:
        return elapsed

    def sleep(seconds: float) -> None:
        nonlocal elapsed
        elapsed += seconds
        waits.append(seconds)
        if len(waits) == 1:
            backend.snapshot.return_value.thermal.maximum_celsius = 59

    backend.snapshot.return_value.thermal.maximum_celsius = 80
    budget = Cooldown(60, 0.75)
    assert budget.wait(backend, clock=clock, sleep=sleep) is None
    assert budget.remaining == 0.25
    backend.snapshot.return_value.thermal.maximum_celsius = 80
    assert budget.wait(backend, clock=clock, sleep=sleep) == "cooldown_exhausted"
    assert budget.remaining == 0
    assert waits == [0.5, 0.25]


@pytest.mark.parametrize("has_topology", [True, False])
def test_context_evidence(has_topology: bool) -> None:
    backend = Mock()
    sample = backend.snapshot.return_value
    sample.monotonic_ns = 123
    sample.cpu.affinity = (2, 4)
    policies = (Mock(),)
    if has_topology:
        sample.topology.policies = policies
    else:
        sample.topology = None
    context = capture_context(backend)
    assert context.monotonic_ns == 123
    assert context.affinity == (2, 4)
    assert context.policies == (policies if has_topology else ())
    assert context.thermal is sample.thermal
    backend.snapshot.assert_called_once_with(categories=("cpu", "thermal", "topology"))
