"""Regression coverage for filesystem evidence contracts."""

import errno
import json

from forge_platform.filesystem.contracts import CapabilityEvidence, FilesystemCapabilities


def test_runtime_and_probe_evidence_remain_distinct() -> None:
    """Missing Python APIs and denied native operations are independent observations."""
    report = FilesystemCapabilities(
        path="/example",
        evidence=(
            CapabilityEvidence("hard_link", "runtime", "unavailable", "api_missing"),
            CapabilityEvidence("hard_link", "probe", "failed", "permission_denied", errno.EACCES),
        ),
    )
    payload = report.to_dict()
    assert payload["schema_version"] == 1
    assert payload["path"] == "/example"
    assert json.loads(json.dumps(payload)) == {
        "schema_version": 1,
        "path": "/example",
        "evidence": [
            {
                "operation": "hard_link",
                "source": "runtime",
                "status": "unavailable",
                "reason": "api_missing",
                "errno": None,
                "detail": None,
                "mechanism": None,
            },
            {
                "operation": "hard_link",
                "source": "probe",
                "status": "failed",
                "reason": "permission_denied",
                "errno": errno.EACCES,
                "detail": None,
                "mechanism": None,
            },
        ],
    }


def test_unverified_is_not_unsupported() -> None:
    """An untested operation must not be represented as unsupported."""
    unknown = CapabilityEvidence("file_lock", "probe", "unverified", "not_tested")
    unsupported = CapabilityEvidence("file_lock", "probe", "unsupported", "unsupported_operation")
    assert unknown.status != unsupported.status
