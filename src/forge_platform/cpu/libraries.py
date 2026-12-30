"""! @brief Optional numerical library discovery isolated from the calling application.
@details FP-C06 observes package imports and child metadata without calling
numerical kernels. A selected dispatch target cannot establish workload use.
@see libraries
"""

import json
import math
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from ..runner import run_probe
from ..validation import checked
from ._library_worker import LibraryEvidence
from .capabilities import Capability
from .verification import VerificationStatus


@dataclass(frozen=True)
class Library:
    """! @brief Interpreter import evidence and independent package observations."""

    feature: Capability
    reason: str | None
    evidence: LibraryEvidence | None


@dataclass(frozen=True)
class LibraryReport:
    """! @brief Per-package child observations and requested thread settings."""

    status: VerificationStatus
    reason: str | None
    interpreter: str
    libraries: tuple[Library, ...]
    thread_environment: dict[str, str]
    scope: str = "isolated_interpreter"
    absent_packages: tuple[str, ...] = ()


def _inspect(name: str, timeout: float) -> Library:
    worker = Path(__file__).with_name("_library_worker.py")
    unknown = Capability(name, None, None)
    try:
        outcome, output = run_probe(sys.executable, [str(worker), name], timeout, json_output=True)
    except OSError:
        return Library(unknown, "execution_error", None)
    if outcome.get("exit_code") == 3:
        return Library(Capability(name, False, "import"), "not_installed", None)
    if outcome["status"] != "available":
        return Library(unknown, outcome.get("reason", "import_failed"), None)
    try:
        evidence = checked(json.loads(output), LibraryEvidence, name)
        if evidence["schema_version"] != 1 or evidence["name"] != name:
            raise ValueError("unexpected worker response")
    except (ValueError, RecursionError):
        return Library(unknown, "malformed_output", None)
    return Library(Capability(name, True, "import"), None, evidence)


def libraries(*, timeout: float = 10) -> LibraryReport:
    """! @brief Inspect optional packages without importing them into the observer.
    @param timeout Per-package deadline in seconds, in (0, 60].
    @return Independent import, backend, dispatch and threading metadata.
    @exception ValueError Invalid timeout.
    """
    if not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError("Library timeout must be positive and at most 60 seconds")
    results = tuple(_inspect(name, timeout) for name in ("numpy", "scipy", "pyfftw"))
    keys = (
        "BLIS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    )
    environment = {key: os.environ[key] for key in keys if key in os.environ}
    status: VerificationStatus = "available"
    reason = None
    if all(item.feature.detected is False for item in results):
        status, reason = "unavailable", "no_packages"
    elif not any(item.evidence for item in results):
        status, reason = "failed", "inspection_failed"
    elif any(item.feature.detected is None for item in results):
        status, reason = "partial", "incomplete_evidence"
    absent = tuple(item.feature.name for item in results if item.reason == "not_installed")
    return LibraryReport(
        status, reason, sys.executable, results, environment, absent_packages=absent
    )
