"""! @brief Versioned filesystem capability evidence contracts."""

from dataclasses import asdict, dataclass
from typing import Literal

from forge_platform.runner import Status

SCHEMA_VERSION = 1

Operation = Literal[
    "hard_link",
    "symbolic_link",
    "exclusive_create",
    "atomic_replace",
    "atomic_no_replace",
    "file_lock",
    "directory_lock",
    "independent_copy",
    "case_sensitive",
    "permission_control",
]
EvidenceSource = Literal["runtime", "filesystem", "probe"]
Reason = Literal[
    "api_missing",
    "permission_denied",
    "unsupported_operation",
    "destination_exists",
    "io_error",
    "not_tested",
]


@dataclass(frozen=True)
class CapabilityEvidence:
    """! @brief One observation, without inferring effective access from API availability."""

    operation: Operation
    source: EvidenceSource
    status: Status
    reason: Reason | None = None
    errno: int | None = None
    detail: str | None = None
    mechanism: str | None = None


@dataclass(frozen=True)
class FilesystemCapabilities:
    """! @brief Evidence scoped to the requested filesystem path."""

    path: str
    evidence: tuple[CapabilityEvidence, ...]

    def to_dict(self) -> dict[str, object]:
        """! @brief Return a versioned JSON-compatible representation.
        @param self Filesystem capability report.
        @return Versioned report containing the path and evidence records.
        """
        return {
            "schema_version": SCHEMA_VERSION,
            "path": self.path,
            "evidence": [asdict(item) for item in self.evidence],
        }
