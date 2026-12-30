"""! @brief Cover host compatibility and diagnostic limits."""

from unittest.mock import patch

import pytest

from forge_platform.android.diagnostics import MAX_OUTPUT, probe
from forge_platform.android.provisioning import validate_kernel


def test_host_preflight() -> None:
    validate_kernel("aarch64", 4096)
    with pytest.raises(RuntimeError):
        validate_kernel("aarch64", 16384)


def test_command_evidence() -> None:
    with patch("forge_platform.android.diagnostics.run_probe") as run:
        run.return_value = {"exit_code": 1}, "x" * MAX_OUTPUT + "end"
        result = probe(("waydroid", "status"))
        assert result.startswith("Exit: 1") and result.endswith("end")
        assert len(result.splitlines()[1]) == MAX_OUTPUT
        run.return_value = {"reason": "timeout"}, ""
        assert probe(("waydroid", "status")) == "Unavailable: timeout"
