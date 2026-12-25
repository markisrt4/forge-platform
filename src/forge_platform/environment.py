"""Explicit environment proposals, never global mutation."""

import os

from .contracts import EnvironmentResult, ProfileSelection
from .probes import parse_egl, run_probe
from .profiles import select_profile


def plan_environment(selection: ProfileSelection, verify: bool = False) -> EnvironmentResult:
    candidate = selection.get("selected")
    result: EnvironmentResult = {
        "schema_version": 1,
        "status": "unavailable",
        "settings": {},
        "conflicts": {},
        "verification": "not_tested",
        "candidate": candidate,
    }
    if not candidate:
        return result
    result["status"] = "available"
    if candidate["backend"] != "egl" or not candidate["renderer"].lower().startswith("zink"):
        result["reason"] = "no_supported_override_required_or_known"
        return result
    settings = {"MESA_LOADER_DRIVER_OVERRIDE": "zink"}
    result["settings"] = settings
    result["reason"] = "test observed Zink renderer through default EGL surfaceless path"
    result["conflicts"] = {
        k: os.environ[k] for k, v in settings.items() if k in os.environ and os.environ[k] != v
    }
    if result["conflicts"]:
        result["status"] = "conflict"
        return result
    if verify:
        environment = {**os.environ, **settings}
        probe, output = run_probe("eglinfo", ["-B"], environment=environment)
        platforms = [p for p in parse_egl(output) if p["platform"] == "Surfaceless platform"]
        measured = select_profile(
            {"egl": {"platforms": platforms}}, "hardware", selection["api"], selection["minimum"]
        )
        selected = measured["selected"]
        passed = bool(selected and selected["renderer"] == candidate["renderer"])
        result["verification"] = "context_observed" if passed else "failed"
        result["status"] = "available" if passed else "failed"
        result["probe"] = probe
        result["observed"] = selected
    return result
