# Changelog

## Unreleased

- Graphics inventory, API verification and reusable version-one snapshots.
- Optional native EGL rendering qualification and qualification-aware profiles.
- Explicit graphics package plans for Debian, Ubuntu and Termux.
- [Maintainer platform evidence and limitations](docs/graphics/platform-matrix.md).

## 0.1.0

Initial versioned Python runtime release.

- Read-only Linux and Android resource discovery: CPU topology and frequency,
  memory, swap, thermal sensors, cgroup limits, load and pressure.
- Process and visible process-tree snapshots, counter deltas and resource bounds.
- Periodic sampling, utilization summaries, resource extrema and workload benchmarks.
- Typed Python API and schema-versioned JSON reporting via the performance module CLI.
- Regression coverage, strict typing and Forge CI 0.12.6 quality provisioning.

Measurements are best-effort and may be partial under restricted kernel access.
Scheduling and resource allocation remain adapter responsibilities. Graphics
infrastructure and Renegade deployment releases remain independent.

See [performance architecture and API](docs/performance/architecture.md).
