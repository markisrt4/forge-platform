# forge-platform

Shared platform infrastructure for M.R. TechForge.

## Independent subsystems

- `deploy/`: existing kernel, external driver, hardware acceptance and deployment infrastructure.
- `sources/`: upstream source dependencies for hardware deployment.
- `src/forge_platform/`: planned independently installable runtime platform services, beginning with graphics.
- `docs/architecture/`: subsystem boundaries and migration records.

Hardware deployment remains independent of runtime services. Existing commands, artifacts and workflows are preserved. Runtime installation and testing must not require kernel source submodules.

See [architecture](docs/architecture/subsystems.md) and [graphics migration inventory](docs/graphics/migration-inventory.md).

The runtime CLI is not yet implemented.
