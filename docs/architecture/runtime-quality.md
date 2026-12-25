# Runtime quality

Forge CI is pinned to published 0.12.3 until 0.12.4 is available. Run bash scripts/install_forge_ci.sh, ci/forge setup --extra quality, then ci/forge quality. The runtime quality workflow does not initialize kernel submodules or change deployment workflows. Strict mypy is enabled; existing dynamic capability dictionaries require typing remediation before the gate can be considered passing. All mandatory stages, including documentation and size, are enabled. Initial findings must be remediated rather than bypassed. Hardware qualification is separate and not claimed by this workflow.

Run bash ci/check-deployment-boundary.sh to compare protected paths against the merge base with origin/main, or supply an explicit baseline commit.
