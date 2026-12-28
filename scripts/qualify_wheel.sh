#!/usr/bin/env bash
# Qualify the installed artifact independently of the source checkout.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
python="${FORGE_BUILD_PYTHON:-$PWD/.venv-quality/bin/python}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
"$python" -m build --wheel --outdir "$work"
wheels=("$work"/*.whl)
[[ ${#wheels[@]} -eq 1 ]]
"$python" scripts/verify_wheel.py "${wheels[0]}"
"$python" -m venv "$work/venv"
"$work/venv/bin/python" -m pip install --no-index --no-deps "${wheels[0]}"
cd "$work"
"$work/venv/bin/python" -I - <<'PY'
from importlib.metadata import version
from pathlib import Path
import sys

import forge_platform
from forge_platform.performance import (
    ALL_CATEGORIES,
    LinuxPerformanceBackend,
    resource_bounds,
)

assert version("forge-platform") == "0.1.0"
assert Path(forge_platform.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
snapshot = LinuxPerformanceBackend().snapshot(categories=ALL_CATEGORIES)
assert snapshot.schema_version == 1
print("Installed runtime:", forge_platform.__file__)
print("Schema:", snapshot.schema_version)
print("Resources:", resource_bounds(snapshot))
print("PASS: isolated wheel runtime")
PY
"$work/venv/bin/python" -m pip check
