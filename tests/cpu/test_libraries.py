"""Bounded package reports without importing any numerical dependencies."""

import importlib
import json
import os
import sys
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from forge_platform import cli, cpu
from forge_platform.cpu import _library_worker as worker

RUN = "forge_platform.cpu.libraries.run_probe"


def numpy_fixture() -> worker.LibraryEvidence:
    modules = {
        "numpy": SimpleNamespace(
            __version__="2.1",
            lib=SimpleNamespace(
                introspect=SimpleNamespace(
                    opt_func_info=lambda **kwargs: {"add": {"fff": {"current": "NEON"}}}
                )
            ),
        ),
        "numpy.__config__": SimpleNamespace(
            CONFIG={"Build Dependencies": {"blas": {"name": "openblas", "found": True}}}
        ),
        "numpy._core._multiarray_umath": SimpleNamespace(
            __cpu_baseline__=["NEON"],
            __cpu_dispatch__=["ASIMDHP"],
            __cpu_features__={"NEON": True, "SVE": False},
        ),
        "numpy.fft": SimpleNamespace(fft=SimpleNamespace(__module__="numpy.fft")),
        "threadpoolctl": SimpleNamespace(
            threadpool_info=lambda: [
                {
                    "user_api": "blas",
                    "internal_api": "openblas",
                    "num_threads": 3,
                    "threading_layer": "pthreads",
                }
            ]
        ),
    }
    with (
        patch.object(worker, "_loaded", return_value=["libopenblas.so"]),
        patch.object(importlib, "import_module", side_effect=modules.__getitem__),
    ):
        return worker.inspect_package("numpy")


def test_isolation() -> None:
    payload = numpy_fixture()
    replies = [
        ({"status": "available", "exit_code": 0}, json.dumps(payload)),
        ({"status": "failed", "exit_code": 3}, ""),
        ({"status": "failed", "reason": "timeout"}, ""),
    ]
    with patch(RUN, side_effect=replies) as run, patch.dict(os.environ, {"OMP_NUM_THREADS": "8"}):
        result = cpu.libraries(timeout=2)
    assert run.call_count == 3 and all(
        call.args[0] == sys.executable and call.kwargs["json_output"] for call in run.call_args_list
    )
    assert result.status == "partial" and result.thread_environment["OMP_NUM_THREADS"] == "8"
    numpy, scipy, fftw = result.libraries
    assert numpy.feature == cpu.Capability("numpy", True, "import")
    assert scipy.feature.detected is False and fftw.feature.detected is None
    assert fftw.reason == "timeout"
    info = numpy.evidence
    assert info and info["blas_build"] == "openblas" and info["loaded"] == ["libopenblas.so"]
    assert info["selected"] == {"add/fff": "NEON"}
    assert info["baseline"] == ["NEON"] and info["dispatch"] == ["ASIMDHP"]
    assert info["pools"] and info["pools"][0]["threads"] == 3
    assert numpy.feature.utilized is None and numpy.feature.qualified is None


def test_optional_metadata() -> None:
    modules = {
        "scipy": SimpleNamespace(__version__="1.15"),
        "scipy.linalg.blas": SimpleNamespace(
            get_blas_funcs=lambda *args, **kwargs: SimpleNamespace(module_name="fblas")
        ),
        "scipy.fft": SimpleNamespace(
            get_workers=lambda: 2, fft=SimpleNamespace(__module__="scipy.fft")
        ),
    }
    with (
        patch.object(worker, "_loaded", side_effect=PermissionError),
        patch.object(importlib, "import_module", side_effect=modules.__getitem__),
    ):
        data = worker.inspect_package("scipy")
    assert data["blas_provider"] == "fblas" and data["fft_workers"] == 2 and data["fft_module"]
    assert data["loaded"] is None and data["pools"] is None and data["selected"] is None


def test_missing_packages() -> None:
    with patch(RUN, return_value=({"status": "failed", "exit_code": 3}, "")):
        assert cpu.libraries().status == "unavailable"
    with patch(RUN, return_value=({"status": "failed", "exit_code": 4}, "")):
        report = cpu.libraries()
    assert report.status == "failed" and all(
        item.feature.detected is None for item in report.libraries
    )


@pytest.mark.parametrize(
    "output", ["not-json", "{}", '{"schema_version":1,"name":"numpy","pools":42}']
)
def test_invalid_worker(output: str) -> None:
    with patch(RUN, return_value=({"status": "available"}, output)):
        assert all(item.reason == "malformed_output" for item in cpu.libraries().libraries)


@pytest.mark.parametrize("timeout", [0, 61, float("nan")])
def test_deadlines(timeout: float) -> None:
    with pytest.raises(ValueError):
        cpu.libraries(timeout=timeout)
    with pytest.raises(ValueError):
        cpu.compiler(timeout=timeout)


@pytest.mark.parametrize(
    ("command", "report", "exit_code"),
    [
        ("compiler", cpu.CompilerReport("unavailable", "tool_missing", "clang"), 3),
        ("compiler", cpu.CompilerReport("failed", "timeout", "clang"), 4),
        ("libraries", cpu.LibraryReport("partial", "incomplete_evidence", "python", (), {}), 0),
    ],
)
def test_contract(
    command: str,
    report: cpu.LibraryReport | cpu.CompilerReport,
    exit_code: int,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = ["forge-platform", "cpu", command, "--timeout", "2", "--json"]
    if command == "compiler":
        args.extend(["--cc", "clang"])
    with patch.object(sys, "argv", args), patch.object(cpu, command, return_value=report) as run:
        assert cli.main() == exit_code
        if command == "compiler":
            run.assert_called_once_with("clang", timeout=2)
        else:
            run.assert_called_once_with(timeout=2)
    assert (
        capsys.readouterr().out
        == json.dumps({"schema_version": 1, "command": command, **asdict(report)}, sort_keys=True)
        + "\n"
    )
