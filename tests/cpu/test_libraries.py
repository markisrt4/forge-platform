"""Bounded package reports without importing any numerical dependencies."""

import importlib
import json
import os
import sys
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import Mock, mock_open, patch

import pytest

from forge_platform import cli, cpu
from forge_platform.cpu import _library_worker as worker

RUN = "forge_platform.cpu.libraries.run_probe"


def numpy_fixture() -> worker.LibraryEvidence:
    modules = {
        "numpy": SimpleNamespace(__version__="2.1"),
        "numpy.lib.introspect": SimpleNamespace(
            opt_func_info=lambda: {
                "add": {"fff": {"current": "NEON"}, "ddd": {"current": "baseline"}},
                "subtract": {"iii": {"current": "ASIMD"}, "fff": {}},
            }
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
    assert info["selected"] == {"add/fff": "NEON", "add/ddd": "baseline", "subtract/iii": "ASIMD"}
    assert info["baseline"] == ["NEON"] and info["dispatch"] == ["ASIMDHP"]
    assert info["pools"] and info["pools"][0]["threads"] == 3
    assert numpy.feature.utilized is None and numpy.feature.qualified is None


def test_optional_metadata() -> None:
    modules = {
        "scipy": SimpleNamespace(__version__="1.15"),
        "scipy.linalg.blas": SimpleNamespace(
            get_blas_funcs=lambda *args, **kwargs: SimpleNamespace(module_name="fblas")
        ),
        "scipy.fft._pocketfft": SimpleNamespace(),
        "scipy.fft": SimpleNamespace(
            get_workers=lambda: 2, fft=SimpleNamespace(__module__="scipy.fft._basic")
        ),
    }
    with (
        patch.object(worker, "_loaded", side_effect=PermissionError),
        patch.object(worker, "_openblas_paths", side_effect=PermissionError),
        patch.object(importlib, "import_module", side_effect=modules.__getitem__),
    ):
        data = worker.inspect_package("scipy")
    assert data["blas_provider"] == "fblas" and data["fft_workers"] == 2 and data["fft_module"]
    assert data["fft_frontend"] == "scipy.fft" and data["fft_backend"] == "pocketfft"
    assert data["fft_backend_source"] == "scipy.fft._pocketfft"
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
        args.extend(["--cc", "clang", "--extended"])
    with patch.object(sys, "argv", args), patch.object(cpu, command, return_value=report) as run:
        assert cli.main() == exit_code
        if command == "compiler":
            run.assert_called_once_with("clang", timeout=2, extended=True)
        else:
            run.assert_called_once_with(timeout=2)
    assert (
        capsys.readouterr().out
        == json.dumps({"schema_version": 1, "command": command, **asdict(report)}, sort_keys=True)
        + "\n"
    )


def test_optional_absence_is_complete() -> None:
    missing = ({"status": "failed", "exit_code": 3}, "")
    replies = [({"status": "available"}, json.dumps(numpy_fixture())), missing, missing]
    with patch(RUN, side_effect=replies):
        report = cpu.libraries()
    assert report.status == "available" and report.reason is None
    assert report.absent_packages == ("scipy", "pyfftw")
    assert report.libraries[-1].reason == "not_installed"


def test_openblas_mapping_filter() -> None:
    text = """01-02 r-xp 0000 00:00 1 /lib/libopenblas.so
02-03 r-xp 0000 00:00 1 /lib/libopenblas.so
03-04 r--p 0000 00:00 2 /lib/libopenblas_copy.so
04-05 r-xp 0000 00:00 3 /lib/libscipy_openblas64_-abc.so.0
05-06 r-xp 0000 00:00 4 /lib/notopenblas.so
06-07 r-xp 0000 00:00 5 /lib/libopenblas.so (deleted)
"""
    with patch("builtins.open", mock_open(read_data=text)):
        assert worker._openblas_paths() == [
            "/lib/libopenblas.so",
            "/lib/libscipy_openblas64_-abc.so.0",
        ]


@pytest.mark.parametrize(
    ("prefix", "suffix"), [("openblas_", ""), ("scipy_openblas_", "64_"), ("openblas_", "_64_")]
)
def test_getters_only(prefix: str, suffix: str) -> None:
    path = "/lib/libopenblas.so"
    config = Mock(return_value=b"OpenBLAS 0.3 DYNAMIC_ARCH")
    count = Mock(return_value=6)
    setter = Mock()
    handle = SimpleNamespace(
        **{
            prefix + "get_config" + suffix: config,
            prefix + "get_num_threads" + suffix: count,
            prefix + "set_num_threads" + suffix: setter,
        }
    )
    with (
        patch.object(worker, "_openblas_paths", return_value=[path]),
        patch.object(os, "RTLD_NOLOAD", 4, create=True),
        patch("ctypes.CDLL", return_value=handle) as load,
    ):
        pools = worker._openblas()
    load.assert_called_once_with(path, mode=4 | os.RTLD_LOCAL | os.RTLD_NOW)
    assert pools[0]["threads"] == 6 and pools[0]["configuration"] == "OpenBLAS 0.3 DYNAMIC_ARCH"
    assert pools[0]["source"] == "openblas_getters"
    config.assert_called_once_with()
    count.assert_called_once_with()
    setter.assert_not_called()


def test_no_load_required() -> None:
    with patch.object(os, "RTLD_NOLOAD", 0, create=True), patch("ctypes.CDLL") as load:
        assert worker._openblas() == []
        load.assert_not_called()


def test_missing_threadpoolctl() -> None:
    fallback = worker.ThreadPool(
        api="blas",
        backend="openblas",
        threads=2,
        version=None,
        architecture=None,
        threading_layer=None,
        source="openblas_getters",
    )
    with (
        patch.object(worker, "_pools", side_effect=ImportError),
        patch.object(worker, "_openblas", return_value=[fallback]),
        patch.object(worker, "_loaded", return_value=[]),
        patch.object(
            importlib,
            "import_module",
            side_effect={
                "scipy": SimpleNamespace(),
                "scipy.fft": SimpleNamespace(fft=SimpleNamespace(__module__="scipy.fft._basic")),
            }.__getitem__,
        ),
        patch.dict(
            sys.modules,
            {key: None for key in sys.modules if key.startswith("scipy.fft._pocketfft")},
        ),
    ):
        result = worker.inspect_package("scipy")
    assert result["pools"] == [fallback]
    assert result["fft_frontend"] == "scipy.fft" and result["fft_backend"] is None
