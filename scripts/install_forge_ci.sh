#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
unset PYTHONHOME PYTHONPATH
python -m venv .venv-quality
.venv-quality/bin/python -m pip install 'forge-ci @ git+https://github.com/markisrt4/forge-devcore.git@41faf2ef0b7c690877f497d3218dc731de5e462b'
.venv-quality/bin/python -m pip install --no-deps -e .
ci/forge setup-tools
.venv-quality/bin/python -I -c "import forge_platform.performance"
