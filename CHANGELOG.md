# Changelog

## 0.4.2 — Native CPU identity (unreleased)

- Added read-only processor and topology discovery to ForgePlatform::CPU.
- Added Python x86 identifiers and shared cpu-v1 deployment fingerprints.
- Added shared synthetic vectors and installed and relocated SDK consumer coverage.

## 0.4.1 — Shared comparative benchmarking

- Commonized trial scheduling, placement validation, thermal cooldown and boundary evidence.
- Added external workload adapters and interleaved comparative measurements.
- Added bounded recovery for transient affinity failures, retaining rejected attempts.
- Preserved existing CPU benchmark interfaces and native CPU profile v1 contract.
- Qualified 418 regression tests and all 15 quality stages on Termux at the feature baseline.
- Qualified native CPU benchmark regression and ten accepted external callable trials on Termux.
- Cross-platform and downstream MathForge qualification remain pending.

## 0.4.0 — Filesystem infrastructure

### Filesystem infrastructure

- Added path-specific mount, storage and runtime capability discovery.
- Added isolated filesystem verification with mechanism and errno evidence.
- Added shared private staging, exclusive creation, atomic replacement,
  no-replace publication, explicit link/copy fallback and advisory locking.
- Added filesystem CLI commands and contention and recovery regression tests.
- Qualified Termux private F2FS storage, including isolated wheel installation.
- Qualified Debian 13.8 ext4 storage and isolated wheel installation; all ten
  filesystem operations available. Both platforms passed 385 tests and all
  15 quality gates before release version preparation.
- Updated the native SDK package version to 0.4.0, retaining same-minor
  compatibility and the CPU profile v1 contract.

See the [filesystem guide](docs/filesystem/README.md).

## 0.3.0 — Release preparation

### CPU infrastructure (MAR-149)

- Consolidated CPU inventory, topology, cache and process ABI discovery.
  Legacy performance imports and schema v1 snapshots remain compatible.
- Added ISA discovery, execution verification, isolated instruction probes,
  compiler diagnostics and optional numerical-library introspection.
- Added comparative CPU benchmarks with numerical checks, working-set and
  matrix sweeps, interleaved trials and per-trial affinity checks.
- Added the standalone C++17 `ForgePlatform::CPU` SDK with thread-specific
  SVE and SME lengths, portable dispatch fallback and CMake profile v1.

### Packaging and compatibility

- The Python source distribution includes the native build inputs, SDK,
  documentation and nested tests. The wheel remains Python-only.
- The relocatable SDK installs its license, changelog and integration guide.
  Consumers should request `find_package(ForgePlatform 0.3 CONFIG REQUIRED COMPONENTS CPU)`.
  The same-minor compatibility policy remains in effect.
- Separated benchmark planning from measurement without changing the Python
  API, CLI, JSON schemas or ISA guards. Runtime dependencies remain empty.

Maintainer qualification is pending.

## 0.2.0

Initial shared graphics infrastructure release (MAR-144).

### Added

- Read-only graphics hardware, driver, device and display discovery.
- Bounded EGL, GLX and Vulkan capability verification.
- Explicit hardware, virtual, software, headless and diagnostic profiles.
- Qualification-aware OpenGL and OpenGL ES renderer selection.
- Versioned Python contracts and JSON CLI reporting.
- Reusable capability snapshots with freshness and environment validation.
- Process-local graphics environment proposals and optional verification.
- Explicit graphics dependency planning for Debian, Ubuntu and Termux.
- Authorized additive package installation and satisfied-state detection.
- Optional native EGL device and surfaceless rendering qualification.
- Shader, texture, framebuffer, draw and pixel-readback validation.
- Optional process resource and thermal observations during qualification.
- Consolidated Forge CI runtime quality and deployment boundary checks.

### Validation

- Hardware rendering on Samsung S26 Ultra with Adreno 840,
  Mesa Zink and Turnip.
- Virtual rendering on Ubuntu with VMware SVGA3D.
- Software rendering on Termux and Debian VPS with llvmpipe.
- 94 cumulative successful native rendering qualifications.
- Full 15-stage quality validation on Ubuntu and Termux.
- Qualification-aware profile selection on all three environments.

### Compatibility and safeguards

- Existing performance APIs remain available.
- No mandatory third-party Python runtime dependencies.
- Native rendering qualification remains optional.
- No automatic driver replacement or kernel modification.
- Software rendering requires explicit selection or permission.
- Existing hardware deployment infrastructure remains independent.

See the [platform qualification matrix](docs/graphics/platform-matrix.md)
for evidence, tested revisions and limitations.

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
