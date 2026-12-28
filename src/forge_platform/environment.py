"""! @brief Explicit environment proposals, never global mutation."""

import os

from .contracts import EnvironmentResult, ProfileSelection
from .probes import parse_egl, run_probe
from .profiles import select_profile


def plan_environment(selection: ProfileSelection, verify: bool = False) -> EnvironmentResult:
    """! @brief Propose child settings for an observed EGL Zink candidate.
    @param selection Profile result to inspect.
    @param verify Request a separate surfaceless child probe if conflict-free.
    @return Settings, conflicts and optional observation without parent mutation.
    @exception OSError Diagnostic process cleanup failed.
    @exception ValueError Invalid selection requirements.
    """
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
            {
                "schema_version": 1,
                "egl": {**probe, "platforms": platforms},
                "glx": {"status": "unverified"},
                "vulkan": {"status": "unverified", "devices": [], "instance_version": None},
                "qualification": "not_tested",
            },
            "hardware",
            selection["api"],
            selection["minimum"],
        )
        selected = measured["selected"]
        passed = bool(selected and selected["renderer"] == candidate["renderer"])
        result["verification"] = "context_observed" if passed else "failed"
        result["status"] = "available" if passed else "failed"
        result["probe"] = probe
        result["observed"] = selected
    return result
