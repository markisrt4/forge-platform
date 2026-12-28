"""Selection uses explicit, environment-bound evidence without probing."""

import json
from unittest.mock import patch

import pytest
from test_probes import EGL
from test_qualification import evidence, transport

from forge_platform import load_qualification, qualify, select_profile
from forge_platform.probes import parse_egl


@pytest.fixture
def paths():
    native = evidence()
    platforms = parse_egl(EGL)
    core = platforms[-1]["contexts"]["core"]
    core["renderer"] = native["renderer"]
    platforms.append(
        {
            "platform": "Surfaceless platform",
            "device": None,
            "status": "available",
            "contexts": {
                "core": {"renderer": "Intel", "renderer_class": "hardware", "version": "4.7"}
            },
        }
    )
    with (
        patch("forge_platform.qualification.fingerprint", return_value="host"),
        patch("forge_platform.profiles.fingerprint", return_value="host"),
        patch("forge_platform.qualification.detect_graphics"),
        patch("forge_platform.profiles.detect_graphics"),
        patch("time.time", return_value=1000),
        patch("forge_platform.qualification.run_probe", return_value=transport(native)) as run,
    ):
        result = qualify(platform="device", device=0)
        yield {"egl": {"platforms": platforms}}, result
        run.assert_called_once()


def test_qualified_preference(paths, tmp_path):
    report, record = paths
    assert select_profile(report)["selected"]["renderer"] == "Intel"
    path = tmp_path / "pass.json"
    path.write_text(json.dumps(record))
    selection = select_profile(report, qualifications=[load_qualification(path)])
    assert selection["qualification"] == "qualified"
    assert selection["selected"]["device"] == "Device #0"
    assert selection["selected"]["evidence"] == "context_observed"
    assert selection["candidates"][1]["qualification"] == "not_tested"
    assert select_profile(report, minimum="4.7", qualifications=[record])["qualification"] == (
        "not_tested"
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"captured_at": 699},
        {"captured_at": 1001},
        {"fingerprint": "another host"},
        {"api": "gles"},
        {"device": 1},
        {"platform": "surfaceless"},
        {"status": "failed"},
    ],
)
def test_incompatible(paths, changes):
    report, record = paths
    with pytest.raises(ValueError):
        select_profile(report, qualifications=[{**record, **changes}])


def test_mismatched_and_ambiguous_renderer(paths):
    report, record = paths
    contexts = report["egl"]["platforms"]
    contexts.insert(0, contexts[-2])
    with pytest.raises(ValueError, match="unique"):
        select_profile(report, qualifications=[record])
    contexts.pop(0)
    contexts[-2]["contexts"]["core"]["renderer"] = "NVIDIA"
    with pytest.raises(ValueError, match="unique"):
        select_profile(report, qualifications=[record])


def test_failed_path_never_enables_software(paths):
    report, record = paths
    report["egl"]["platforms"].pop()
    native = evidence("pixel", "failed")
    native["pixel"] = [0] * 4
    record.update(status="failed", failure_stage="pixel", reason=native["reason"], evidence=native)
    selection = select_profile(report, qualifications=[record])
    assert selection["qualification"] == "failed"
    assert selection["selected"] is None
    for profile, allow in (("auto", True), ("software", False)):
        choice = select_profile(report, profile, allow_software=allow, qualifications=[record])
        assert choice["selected"]["renderer_class"] == "software"
    diagnostic = select_profile(report, "diagnostic", qualifications=[record])
    assert diagnostic["candidates"][0]["qualification"] == "failed"
