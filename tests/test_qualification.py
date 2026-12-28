"""Deterministic native protocol, transport and CLI regressions without EGL."""

import json
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from forge_platform import qualify
from forge_platform.cli import main
from forge_platform.probes import run_probe
from forge_platform.qualification import STAGES

RUN = "forge_platform.qualification.run_probe"


def evidence(stage="", status="qualified"):
    return {
        "schema_version": 1,
        "api": "opengl",
        "platform": "device",
        "device": 0,
        "observed_device": 0,
        "devices": ["Adreno 840"],
        "device_identity": "Adreno 840",
        "client_extensions": "EGL_EXT_platform_device",
        "requested_version": "3.3",
        "major": 4,
        "minor": 6,
        "version": "4.6 Mesa",
        "vendor": "Mesa",
        "renderer": "zink Vulkan 1.4 (Adreno 840)",
        "glsl": "4.60",
        "passed": list(STAGES[: STAGES.index(stage)] if stage else STAGES),
        "framebuffer": "0x8cd5",
        "pixel": [64, 128, 191, 255],
        "initialization_ms": 12.0,
        "rendering_ms": 1.5,
        "status": status,
        "failure_stage": stage,
        "reason": f"{stage} diagnostic" if stage else "",
    }


def transport(record):
    return {"status": "available", "exit_code": 0}, json.dumps(record)


@pytest.mark.parametrize(
    ("stage", "status", "code"),
    [
        ("library", "unavailable", 3),
        ("extensions", "unsupported", 3),
        ("selection", "unsupported", 3),
        ("selection", "invalid", 2),
        ("initialize", "failed", 4),
        ("context", "failed", 4),
        ("vertex_shader", "failed", 4),
        ("fragment_shader", "failed", 4),
        ("link", "failed", 4),
        ("framebuffer", "failed", 4),
        ("pixel", "failed", 4),
        ("cleanup", "failed", 4),
        ("", "qualified", 0),
    ],
)
def test_cli_results(stage, status, code, capsys):
    record = evidence(stage, status)
    if stage == "pixel":
        record["pixel"] = [0] * 4
    if stage == "framebuffer":
        record["framebuffer"] = "0x8cd6"
    args = ["forge-platform", "graphics", "qualify", "--platform", "device", "--device", "0"]
    with patch(RUN, return_value=transport(record)), patch("sys.argv", [*args, "--json"]):
        assert main() == code
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == status
    assert result["failure_stage"] == stage
    assert result["reason"] == record["reason"]
    assert result["evidence"] == record
    assert result["renderer_class"] == "hardware"


@pytest.mark.parametrize(
    "change",
    [
        {"pixel": [0, 0, 0, 255]},
        {"passed": ["library", "context"]},
        {"framebuffer": "0x8cd6"},
        {"observed_device": 1},
        {"device": True},
        {"schema_version": 2},
        {"rendering_ms": float("inf")},
        {"major": 2},
        {"renderer": None},
    ],
)
def test_false_success(change):
    with patch(RUN, return_value=transport({**evidence(), **change})):
        result = qualify(platform="device", device=0)
    assert result["status"] == "failed"
    assert result["failure_stage"] == "protocol"


def test_unavailable_and_bad_transport(tmp_path):
    result = qualify(executable=str(tmp_path / "absent"))
    assert result["status"] == "unavailable"
    assert result["reason"] == "tool_missing"
    with patch(RUN, return_value=({"status": "failed", "reason": "timeout"}, "")):
        assert qualify()["reason"] == "timeout"
    with patch(RUN, return_value=({"status": "available"}, "{")):
        assert qualify()["failure_stage"] == "protocol"


def test_surfaceless_es_measurement():
    record = dict(
        evidence(),
        api="gles",
        version="OpenGL ES 3.2",
        requested_version="3.0",
        major=3,
        minor=2,
        platform="surfaceless",
        device=-1,
        observed_device=-1,
        devices=[],
        device_identity="",
        renderer="llvmpipe",
        pixel=[63, 129, 192, 255],
    )

    def execute(name, args, timeout, *, observe, json_output):
        assert args == ["gles", "surfaceless", "-1", "--measure"]
        assert json_output
        observe(123)
        return transport(record)

    original = dict(os.environ)
    with (
        patch(RUN, side_effect=execute),
        patch("forge_platform.performance.LinuxPerformanceBackend") as backend,
    ):
        backend.return_value.process.return_value = SimpleNamespace(
            cpu_seconds=0.1, peak_rss_bytes=42
        )
        backend.return_value.thermal.return_value.sensors = [
            SimpleNamespace(zone="zone0", temperature_celsius=36.5)
        ]
        result = qualify(api="gles", measure=True)
        backend.return_value.process.assert_called_once_with(123)
    assert dict(os.environ) == original
    assert result["renderer_class"] == "software"
    assert result["status"] == "qualified"
    assert result["measurement"] == {
        "cpu_seconds": 0.1,
        "peak_rss_bytes": 42,
        "thermal_celsius": {"zone0": 36.5},
    }


def test_handshake_and_stderr_isolation():
    observed = []
    script = (
        "import sys; print('warning', file=sys.stderr); print('{}', flush=True); sys.stdin.read()"
    )
    outcome, output = run_probe(
        sys.executable, ["-c", script], timeout=5, json_output=True, observe=observed.append
    )
    assert outcome["exit_code"] == 0
    assert output.strip() == "{}"
    assert len(observed) == 1


@pytest.mark.parametrize(
    "options", [["--device", "0"], ["--platform", "device"], ["--timeout", "nan"]]
)
def test_invalid_arguments(options):
    with (
        patch("sys.argv", ["forge-platform", "graphics", "qualify", *options]),
        patch(RUN) as run,
        pytest.raises(SystemExit) as error,
    ):
        main()
    assert error.value.code == 2
    run.assert_not_called()
