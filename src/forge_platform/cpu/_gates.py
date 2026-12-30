"""! @brief Conservative host gates shared by CPU diagnostics."""

from .verification import Verification


def requirements(arch: str, variant: str) -> tuple[str, ...]:
    """! @brief Return the runtime checks required by an isolated variant.
    @param arch Canonical target ISA.
    @param variant Compiler feature or implementation name.
    @return Required feature names, independent of host observations.
    """
    if arch == "x86_64":
        return ("avx", variant)
    if variant == "neon":
        return ("neon", "fp")
    return ("neon", "fp", variant)


def gate(evidence: Verification, required: tuple[str, ...]) -> str | None:
    """! @brief Require common advertisement and matching execution evidence.
    @param evidence Observer and optional helper-local records.
    @param required All features needed by the variant.
    @return A skip reason, or None to permit an additional child-side check.
    """
    common = {f.name: f for f in evidence.features or ()}
    local = {f.name: f for f in evidence.local_features or ()}
    x86 = evidence.architecture in ("x86_64", "amd64")
    for name in required:
        if name in evidence.contradictions:
            return "contradictory_evidence"
        feature = common.get(name)
        observed = local.get(name) if x86 else feature
        if (feature and feature.detected is False) or (observed and observed.executable is False):
            return "unsupported"
        if (
            not feature
            or feature.detected is not True
            or not observed
            or observed.executable is not True
        ):
            return "missing_evidence"
    return None
