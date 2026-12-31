"""! @brief Shared read-only benchmark boundary evidence and thermal wait budget."""

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..cpu.models import FrequencyPolicy
    from .linux import LinuxPerformanceBackend
    from .models import ThermalSnapshot


@dataclass(frozen=True)
class BenchmarkContext:
    """! @brief Observer state at a case boundary, without affinity changes."""

    monotonic_ns: int
    affinity: tuple[int, ...] | None
    policies: tuple["FrequencyPolicy", ...]
    thermal: "ThermalSnapshot"


def capture_context(backend: "LinuxPerformanceBackend") -> BenchmarkContext:
    """! @brief Capture read-only trial boundary evidence.
    @param backend Read-only performance sampler.
    @return Timestamp, affinity, frequency policies and thermal evidence.
    """
    sample = backend.snapshot(categories=("cpu", "thermal", "topology"))
    return BenchmarkContext(
        sample.monotonic_ns,
        sample.cpu.affinity,
        sample.topology.policies if sample.topology else (),
        sample.thermal,
    )


@dataclass
class Cooldown:
    """! @brief One shared monotonic wait budget across all cases and sizes."""

    threshold: float | None
    remaining: float

    def wait(
        self,
        backend: "LinuxPerformanceBackend",
        *,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> str | None:
        """! @brief Poll the observed maximum without changing thermal policy.
        @param self Shared cooldown budget.
        @param backend Read-only performance sampler.
        @param clock Optional monotonic clock for deterministic observation.
        @param sleep Optional wait function.
        @return A skip reason or None when the trial may proceed.
        """
        if self.threshold is None:
            return None
        now = clock or time.monotonic
        pause = sleep or time.sleep
        start = now()
        deadline = start + self.remaining
        try:
            while True:
                value = backend.snapshot(categories=("thermal",)).thermal.maximum_celsius
                if value is None or not math.isfinite(value):
                    return "temperature_unavailable"
                if value <= self.threshold:
                    return None
                left = deadline - now()
                if left <= 0:
                    return "cooldown_exhausted"
                pause(min(0.5, left))
        finally:
            self.remaining = max(0.0, self.remaining - (now() - start))
