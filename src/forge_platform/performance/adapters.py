"""! @brief External workload identity and correctness contracts."""

from collections.abc import Callable
from dataclasses import dataclass

from .benchmark import BenchmarkConfig


@dataclass(frozen=True)
class WorkloadAdapter:
    """! @brief Library-owned workload and parity check.

    Each adapter represents one prepared workload variant. The check runs
    outside the measured interval and must not alter subsequent workload
    semantics. The caller owns preparation and cleanup.
    """

    workload: str
    variant: str
    unit: str
    config: BenchmarkConfig
    action: Callable[[], object] | tuple[str, ...]
    check: Callable[[], bool]

    def __post_init__(self) -> None:
        """! @brief Validate adapter identity and execution form.
        @param self Current adapter.
        """
        if not all(value.strip() for value in (self.workload, self.variant, self.unit)):
            raise ValueError("Workload, variant and unit must be nonempty")
        if not callable(self.check):
            raise ValueError("A parity check is required")
        if not callable(self.action) and (
            not isinstance(self.action, tuple)
            or not self.action
            or not all(isinstance(arg, str) for arg in self.action)
            or not self.action[0]
        ):
            raise ValueError("Expected callable or nonempty argument vector")
