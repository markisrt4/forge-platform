#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# Compare the feature's changes, not unrelated updates already on main.
base="${1:-$(git merge-base HEAD origin/main)}"
git diff --exit-code "$base" HEAD -- deploy sources .gitmodules \
    .github/workflows/external-mpp.yml \
    .github/workflows/renegade-kernel.yml \
    .github/workflows/renegade-rtl8852cu.yml \
    .github/workflows/rk3328-artifact-regression.yml
