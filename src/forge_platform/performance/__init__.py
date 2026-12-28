"""! @brief Adapter-independent platform performance discovery and measurement."""

from .benchmark import BenchmarkConfig, BenchmarkReport, benchmark
from .capacity import ResourceBounds, resource_bounds
from .linux import LinuxPerformanceBackend
from .models import (
    ALL_CATEGORIES,
    CATEGORIES,
    Category,
    PerformanceDelta,
    PerformanceSnapshot,
    ProcessTree,
    TreeDelta,
    TreeMember,
)
from .periodic import (
    ResourcePeaks,
    SamplingConfig,
    SamplingReport,
    Utilization,
    sample_periodically,
)
from .sampling import PerformanceBackend, difference

__all__ = [
    "ALL_CATEGORIES",
    "CATEGORIES",
    "BenchmarkConfig",
    "BenchmarkReport",
    "Category",
    "LinuxPerformanceBackend",
    "PerformanceBackend",
    "PerformanceDelta",
    "PerformanceSnapshot",
    "ProcessTree",
    "ResourceBounds",
    "ResourcePeaks",
    "SamplingConfig",
    "SamplingReport",
    "TreeDelta",
    "TreeMember",
    "Utilization",
    "benchmark",
    "difference",
    "resource_bounds",
    "sample_periodically",
]
