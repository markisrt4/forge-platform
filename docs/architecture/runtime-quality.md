# Runtime quality

Use Python 3.12 and a clean checkout. The locked installer verifies the
Forge CI 0.12.6 manifest, bootstrap and wheel. On Termux, install native
Ruff (>=0.17.6, <0.18.0) first. Forge provisions the quality tools separately
from the editable project.

```bash
FORGE_CI_REGISTER_COMMANDS=0 bash ci/setup_quality_env.sh
ci/forge policy-preflight
ci/forge validate --plain
ci/forge quality --check --plain
```

Local validate can repair tools and apply corrections in up to three passes.
Review the resulting diff. Automatic publication is disabled. Use the final
command alone after setup for read-only Full validation. Strict mypy remains
enabled and dynamic capability dictionaries may still need typing work.

Forge excludes deploy and sources from managed checks and corrections.
The workflow retains its branch triggers and independent deployment guard,
so its bytes differ from the generic locked workflow. Run
`bash ci/check-deployment-boundary.sh` with origin/main available or pass
a baseline commit. Kernel checkout and hardware qualification are separate.
