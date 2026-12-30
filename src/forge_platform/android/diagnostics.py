"""! @brief Bounded Android command evidence and log tails."""

import os
from pathlib import Path

from forge_platform.runner import run_probe

MAX_OUTPUT = 16000


def probe(arguments: tuple[str, ...]) -> str:
    """! @brief Retain the last diagnostic characters including nonzero exits."""
    result, output = run_probe(arguments[0], list(arguments[1:]), timeout=8)
    if "exit_code" not in result:
        return f"Unavailable: {result.get('reason', 'unknown')}"
    return f"Exit: {result['exit_code']}\n{output[-MAX_OUTPUT:]}"



def tail(path: Path) -> str:
    """! @brief Read only the end of an existing diagnostic log."""
    try:
        with path.open("rb") as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - MAX_OUTPUT))
            return stream.read(MAX_OUTPUT).decode(errors="replace")
    except OSError as error:
        return f"Unavailable: {error}"


