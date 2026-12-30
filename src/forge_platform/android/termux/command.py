"""! @brief Bounded Termux API transport."""

import json
import math
import subprocess
from typing import Any

from forge_platform.runner import run_probe


def read_json(command: list[str], timeout: float) -> dict[str, Any]:
    """! @brief Preserve command failures while keeping stderr out of JSON."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Expected a positive finite timeout")
    result, output = run_probe(command[0], command[1:], timeout, json_output=True)
    if result.get("reason") == "timeout":
        raise subprocess.TimeoutExpired(command, timeout)
    if "exit_code" in result and result["exit_code"]:
        raise subprocess.CalledProcessError(result["exit_code"], command, output)
    if result["status"] != "available":
        raise RuntimeError(f"{command[0]} failed: {result.get('reason')}")
    payload = json.loads(output)
    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected JSON payload from {command[0]}")
    return payload
