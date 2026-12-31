"""! @brief Public read-only CPU inventory and instruction evidence."""

from ._library_worker import LibraryEvidence, ThreadPool
from ._x86 import Registers
from .abi import ProcessABI, process_abi
from .cache import Cache, CacheHierarchy, discover_cache
from .capabilities import Capabilities, Capability, capabilities
from .comparison import AffinityFailure, BenchmarkContext, Comparison, CpuBenchmark, benchmark
from .compiler import Compilation, CompilerReport, Vectorization, compiler
from .identity import DeploymentIdentity, deployment_identity, discover_identity
from .instructions import InstructionReport, InstructionResult, probe
from .inventory import (
    CpuIdentity,
    CpuInventory,
    CpuLayout,
    HardwareLimits,
    IdentityState,
    detect,
    discover_topology,
)
from .layout import observer_affinity, topology
from .libraries import Library, LibraryReport, libraries
from .models import CpuCore, CpuTopology, FrequencyPolicy
from .profiles import PROFILE_NAMES, AccelerationProfile, BuildVariant, profile
from .verification import ExecutionFeature, VectorLengths, Verification, VerificationStatus, verify

__all__ = [
    "PROFILE_NAMES",
    "AccelerationProfile",
    "AffinityFailure",
    "BenchmarkContext",
    "BuildVariant",
    "Cache",
    "CacheHierarchy",
    "Capabilities",
    "Capability",
    "Comparison",
    "Compilation",
    "CompilerReport",
    "CpuBenchmark",
    "CpuCore",
    "CpuIdentity",
    "CpuInventory",
    "CpuLayout",
    "CpuTopology",
    "DeploymentIdentity",
    "ExecutionFeature",
    "FrequencyPolicy",
    "HardwareLimits",
    "IdentityState",
    "InstructionReport",
    "InstructionResult",
    "Library",
    "LibraryEvidence",
    "LibraryReport",
    "ProcessABI",
    "Registers",
    "ThreadPool",
    "Vectorization",
    "VectorLengths",
    "Verification",
    "VerificationStatus",
    "benchmark",
    "capabilities",
    "compiler",
    "deployment_identity",
    "detect",
    "discover_cache",
    "discover_identity",
    "discover_topology",
    "libraries",
    "observer_affinity",
    "probe",
    "process_abi",
    "profile",
    "topology",
    "verify",
]
