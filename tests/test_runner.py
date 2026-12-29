"""Shared transport compatibility and child cleanup regressions."""

import os
import sys

import pytest

from forge_platform import contracts, probes, runner


def test_graphics_exports() -> None:
    assert probes.run_probe is runner.run_probe
    assert contracts.ProbeResult is probes.ProbeResult is runner.ProbeResult
    assert contracts.ProbeOutcome is runner.ProbeOutcome


@pytest.mark.parametrize("failure", [RuntimeError("observer"), OSError("observer")])
def test_callback_reaped(failure: Exception) -> None:
    observed = []

    def observe(pid: int) -> None:
        observed.append(pid)
        raise failure

    script = "import time; print('ready', flush=True); time.sleep(15)"
    with pytest.raises(type(failure)) as caught:
        runner.run_probe(sys.executable, ["-c", script], timeout=3, observe=observe)
    assert caught.value is failure
    assert len(observed) == 1
    with pytest.raises(ChildProcessError):
        os.waitpid(observed[0], os.WNOHANG)
