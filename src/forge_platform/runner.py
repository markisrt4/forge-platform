"""! @brief Shared bounded diagnostic transport."""

import os
import selectors
import shutil
import signal
import subprocess
import time
from collections.abc import Callable
from contextlib import suppress
from typing import Literal, TypedDict

Status = Literal["available", "partial", "unavailable", "unsupported", "failed", "unverified"]


class ProbeOutcome(TypedDict):
    """! @brief Probe state independent of subsystem interpretation."""

    status: Status


class ProbeResult(ProbeOutcome, total=False):
    """! @brief Utility termination code or diagnostic when execution was skipped or interrupted."""

    exit_code: int
    reason: str


def run_probe(
    name: str,
    args: list[str],
    timeout: float = 20,
    environment: dict[str, str] | None = None,
    *,
    json_output: bool = False,
    observe: Callable[[int], None] | None = None,
) -> tuple[ProbeResult, str]:
    """! @brief Run a diagnostic with a deadline and one MiB output limit.
    @param name Executable resolved on the current PATH.
    @param args Arguments excluding the executable.
    @param timeout Maximum elapsed seconds.
    @param environment Optional complete child environment.
    @param json_output Keep driver stderr out of structured stdout.
    @param observe Optional PID observer before closing stdin on the first complete line.
    @return Outcome and captured output, empty on interruption or launch failure.
    @exception OSError Process cleanup failed.
    """
    executable = shutil.which(name)
    if not executable:
        return {"status": "unavailable", "reason": "tool_missing"}, ""
    limit = 1024 * 1024
    data = bytearray()
    deadline = time.monotonic() + timeout
    try:
        process = subprocess.Popen(
            [executable, *args],
            stdout=subprocess.PIPE,
            stdin=subprocess.PIPE if observe else None,
            stderr=subprocess.DEVNULL if json_output else subprocess.STDOUT,
            env=environment,
            start_new_session=True,
        )
    except OSError:
        return {"status": "failed", "reason": "execution_error"}, ""
    assert process.stdout is not None
    stream = process.stdout
    reason = None
    observing = False
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(stream, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    reason = "timeout"
                    break
                chunk = os.read(stream.fileno(), min(65536, limit + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > limit:
                    reason = "output_limit"
                    break
                if observe and process.stdin and not process.stdin.closed and b"\n" in chunk:
                    observing = True
                    observe(process.pid)
                    observing = False
                    process.stdin.close()
        if reason is None:
            process.wait(timeout=max(0, deadline - time.monotonic()))
    except (subprocess.TimeoutExpired, OSError) as error:
        if observing:
            raise
        reason = "timeout" if isinstance(error, subprocess.TimeoutExpired) else "execution_error"
    finally:
        # Callback errors (including OSError) belong to the caller. Clean up
        # before propagation, without replacing the original exception.
        if reason is not None or observing:
            with suppress(OSError):
                os.killpg(process.pid, signal.SIGKILL)
            if process.poll() is None:
                with suppress(OSError):
                    process.kill()
            with suppress(OSError):
                process.wait()
        if process.stdin:
            with suppress(OSError):
                process.stdin.close()
        with suppress(OSError):
            stream.close()
    if reason:
        return {"status": "failed", "reason": reason}, ""
    return {
        "status": "available" if process.returncode == 0 else "failed",
        "exit_code": process.returncode,
    }, data.decode(errors="replace")


def run_command(
    arguments: list[str], *, timeout: float = 5
) -> subprocess.CompletedProcess[str]:
    """! @brief Adapt bounded probes for command consumers.
    @param arguments Executable followed by literal arguments.
    @param timeout Deadline in seconds.
    @return Exit status with combined diagnostics in stdout.
    @exception OSError No exit status was obtained.
    @exception subprocess.TimeoutExpired The deadline elapsed.
    """
    result, output = run_probe(arguments[0], arguments[1:], timeout)
    if result.get("reason") == "timeout":
        raise subprocess.TimeoutExpired(arguments, timeout)
    if "exit_code" not in result:
        raise OSError(result.get("reason", "execution_error"))
    return subprocess.CompletedProcess(arguments, result["exit_code"], output, "")
