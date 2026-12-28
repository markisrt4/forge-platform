"""Version-one snapshot compatibility and cache boundaries."""

import json
from unittest.mock import patch

import pytest
from test_probes import EGL, VULKAN
from test_qualification import evidence, transport

from forge_platform import capture, detect_graphics, load, plan_environment, qualify, select_profile
from forge_platform.cli import main
from forge_platform.snapshot import MAX_BYTES


@pytest.fixture
def cached(tmp_path):
    path = tmp_path / "snapshot.json"
    (tmp_path / "kgsl-3d0").touch()
    glx = "OpenGL renderer string: virgl\nOpenGL version string: 4.5"
    with (
        patch.dict("os.environ", {"DISPLAY": ":1"}, clear=True),
        patch("shutil.which", return_value=None),
        patch("forge_platform.snapshot.time.time", return_value=1000),
        patch(
            "forge_platform.snapshot.detect_graphics",
            return_value=detect_graphics(tmp_path, tmp_path),
        ),
        patch(
            "forge_platform.probes.run_probe",
            side_effect=[
                ({"status": "failed", "exit_code": 3}, EGL),
                ({"status": "available", "exit_code": 0}, VULKAN),
                ({"status": "available", "exit_code": 0}, glx),
            ],
        ) as probe,
    ):
        snapshot = capture()
        path.write_text(json.dumps(snapshot))
        yield path, snapshot
        assert probe.call_count == 3


def test_reuse(cached):
    path, original = cached
    snapshot = load(path)
    assert snapshot == original
    report = snapshot["verification"]
    assert report["egl"]["status"] == "partial"
    assert report["glx"]["OpenGL renderer string"] == "virgl"
    for kind in ("software", "hardware", "virtual"):
        selection = select_profile(report, kind)
        assert selection["selected"]["renderer_class"] == kind
        assert selection["selected"]["evidence"] == "context_observed"
        assert selection["qualification"] == "not_tested"
        assert plan_environment(selection)["verification"] == "not_tested"
    assert select_profile(report, api="vulkan")["selected"]["evidence"] == "device_enumerated"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", True),
        ("schema_version", 2),
        ("kind", "other"),
        ("captured_at", False),
        ("captured_at", 1001),
        ("captured_at", float("nan")),
        ("inventory.schema_version", 2),
        ("inventory.devices.0.read_write_access", 1),
        ("inventory.system.os", None),
        ("inventory.tools", {}),
        ("inventory.display.DISPLAY", 12),
        ("inventory.apis.egl.status", "available"),
        ("verification.schema_version", 2),
        ("verification.qualification", "passed"),
        ("verification.egl.exit_code", True),
        ("verification.egl.status", "ok"),
        ("verification.egl.platforms.0.status", "ok"),
        ("verification.egl.platforms.1.contexts.core.renderer_class", "gpu"),
        ("verification.egl.platforms.1.contexts.core.version", 4.6),
        ("verification.egl.platforms.1.contexts", []),
        ("verification.glx.OpenGL version string", []),
        ("verification.glx.status", "verified"),
        ("verification.vulkan.instance_version", 1),
        ("verification.vulkan.devices", []),
        ("verification.vulkan.devices.0.apiVersion", 123),
        ("verification.vulkan.devices.0.index", -1),
        ("verification.vulkan.devices.0.index", True),
    ],
)
def test_invalid_field(cached, field, value):
    path, snapshot = cached
    record = snapshot
    *parents, key = field.split(".")
    for parent in parents:
        record = record[int(parent) if parent.isdigit() else parent]
    record[key] = value
    path.write_text(json.dumps(snapshot))
    with pytest.raises(ValueError, match=key):
        load(path)


def test_missing_field(cached):
    path, snapshot = cached
    del snapshot["verification"]["egl"]["platforms"][0]["contexts"]
    path.write_text(json.dumps(snapshot))
    with pytest.raises(ValueError, match="contexts"):
        load(path)


def test_age_and_environment(cached, monkeypatch):
    path, snapshot = cached
    snapshot["captured_at"] -= 300
    path.write_text(json.dumps(snapshot))
    assert load(path) == snapshot
    with pytest.raises(ValueError, match="expired"):
        load(path, max_age=299)
    monkeypatch.setenv("MESA_LOADER_DRIVER_OVERRIDE", "zink")
    with pytest.raises(ValueError, match="mismatch"):
        load(path)


def test_invalid_input(tmp_path):
    path = tmp_path / "bad"
    path.write_bytes(b"[" * 10000)
    with pytest.raises(ValueError, match="JSON"):
        load(path)
    path.write_bytes(b" " * (MAX_BYTES + 1))
    with pytest.raises(ValueError, match="size limit"):
        load(path)


def test_cli_reuse(cached, capsys):
    path, original = cached
    options = ["--snapshot", str(path), "--json"]
    with patch("sys.argv", ["forge-platform", "graphics", "status", *options]):
        assert main() == 0
    assert json.loads(capsys.readouterr().out) == original
    args = ["forge-platform", "graphics", "profile", "--minimum", "99.0", *options]
    with patch("sys.argv", args):
        assert main() == 3
    assert json.loads(capsys.readouterr().out)["status"] == "unavailable"


def test_legacy_unavailable_snapshot(cached):
    path, snapshot = cached
    snapshot["verification"] = {
        "schema_version": 1,
        "qualification": "not_tested",
        "egl": {"status": "unavailable", "reason": "tool_missing", "platforms": []},
        "glx": {"status": "unavailable", "reason": "no_x11_display"},
        "vulkan": {
            "status": "unverified",
            "exit_code": 0,
            "instance_version": None,
            "devices": [],
        },
    }
    path.write_text(json.dumps(snapshot))
    assert load(path) == snapshot
    snapshot["verification"]["glx"] = {"status": "unsupported"}
    path.write_text(json.dumps(snapshot))
    assert select_profile(load(path)["verification"])["selected"] is None


def test_v1_snapshot_with_separate_qualification(cached, tmp_path, capsys):
    path, snapshot = cached
    inventory = snapshot["inventory"]
    native = evidence()
    platforms = snapshot["verification"]["egl"]["platforms"]
    native["renderer"] = platforms[-1]["contexts"]["core"]["renderer"]
    result_path = tmp_path / "native.json"
    with (
        patch("forge_platform.qualification.detect_graphics", return_value=inventory),
        patch("forge_platform.qualification.run_probe", return_value=transport(native)) as run,
        patch("forge_platform.profiles.detect_graphics", return_value=inventory),
    ):
        result_path.write_text(json.dumps(qualify(platform="device", device=0)))
        args = ["forge-platform", "graphics", "profile", "--snapshot", str(path), "--json"]
        with patch("sys.argv", [*args, "--qualification", str(result_path)]):
            assert main() == 0
        selected = json.loads(capsys.readouterr().out)
        assert selected["qualification"] == "qualified"
        assert selected["selected"]["device"] == "Device #0"
        assert load(path) == snapshot
        assert select_profile(snapshot["verification"], "virtual")["selected"]["backend"] == "glx"
        run.assert_called_once()
