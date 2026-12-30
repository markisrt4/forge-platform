# Python testing

Use the existing Forge CI quality environment and pytest. Existing unittest.TestCase tests remain supported; do not rewrite them solely to change frameworks.

## Layout and execution

Mirror src/forge_platform under tests/. Hardware-independent unit tests are unmarked. Use integration and system markers for their respective scopes. Mark every test requiring physical hardware with hardware. Physical hardware tests must not be added to the automated suite until an explicit opt-in policy compatible with Forge CI qualification is implemented. Until then, use standalone hardware diagnostics. Do not access physical devices during ordinary collection or automated qualification.

```sh
ci/forge quality --profile full --no-fix --plain
.venv-quality/bin/python -m pytest
.venv-quality/bin/python -m pytest --collect-only
```

Run physical diagnostics only on an appropriate target with safe wiring and permissions. Do not configure default pytest marker filtering; Forge CI requires unfiltered qualification. Interactive hardware qualification utilities belong under tools/hardware/ and are not collected by pytest.

## Migration policy

Preserve existing assertions, fixtures, callback semantics, pin numbering and cleanup behavior. Adjust imports and patch targets as needed. Mock hardware dependencies before importing hardware-specific modules when necessary. Keep optional dependencies out of the mandatory runtime requirements. Retain application mappings and application integration tests in OpenRoadCode. Qualify migrated tests and real hardware before removing legacy implementations.

Strict mypy currently targets production source; expanding it to tests requires a separate baseline audit. Forge CI remains the canonical quality runner. Do not introduce a second provisioning or test orchestration system.
