# forge-platform

Shared platform infrastructure for M.R. TechForge.

- deploy/ and sources/: existing independent hardware deployment and upstream dependencies.
- src/forge_platform/: independently installable runtime platform services.
- docs/: architecture and graphics migration records.

Runtime installation does not require kernel source submodules.

```sh
python -m pip install .
forge-platform system detect --json
forge-platform graphics detect --json
python -m unittest discover -s tests
```

Initial discovery is read-only; graphics APIs and acceleration remain unverified. Use [optional native EGL qualification](docs/graphics/qualification.md) to test rendering independently.

See [architecture](docs/architecture/subsystems.md), [migration inventory](docs/graphics/migration-inventory.md) and [capability contract](docs/graphics/capability-contract.md).

## Graphics integration

- [Dependency planning and optional installation](docs/graphics/provisioning.md)
- [Headless selection and consumer examples](docs/graphics/profiles.md)
- [Snapshot reuse](docs/graphics/snapshots.md)
- [Maintainer qualification matrix](docs/graphics/platform-matrix.md)

## CPU discovery

Use `forge-platform cpu detect --json` for processor identity and
`forge-platform cpu capabilities --json` for advertised ISA evidence.
The [CPU guide](docs/cpu/README.md) covers topology, shared caches, Python
APIs and the limits of detection for dispatch and qualification.

Run `forge-platform cpu verify --json` for explicit execution checks.
ARM uses process-visible kernel masks. Linux x86-64 uses an optional
[CPUID and XGETBV helper](docs/cpu/README.md#execution-verification)
built with `make -C native forge-cpu-probe`.

On ARM Linux or Termux, use [active instruction tests](docs/cpu/README.md#active-arm-instruction-tests)
to check arithmetic results in isolated children. Build for the current
target and explicitly select the trusted helper.

```sh
make -C native forge-cpu-probe
forge-platform cpu probe --probe ./native/forge-cpu-probe --json
```

Inspect a C toolchain with `forge-platform cpu compiler --cc clang --json`
and optional numerical packages with `forge-platform cpu libraries --json`.
The [CPU guide](docs/cpu/README.md#compiler-evidence) explains the target
ABI, generated instructions, dispatch selections and thread-pool reports.

Use [CPU comparisons and SDK profiles](docs/cpu/comparisons.md) to
measure checked arithmetic or generate a target-specific C build plan.

```sh
make -C native forge-cpu-benchmark forge-cpu-probe
forge-platform cpu benchmark --helper ./native/forge-cpu-benchmark --probe ./native/forge-cpu-probe --json
forge-platform cpu profile --profile runtime-dispatch --cc cc --json
```

## Standalone C++17 SDK

Build and consume [ForgePlatform::CPU](docs/cpu/sdk.md) with CMake 3.22+
for thread-local ISA checks, portable fallback and isolated target profiles.
The static library and installed CMake package work without Python.

## Filesystem infrastructure

Use `forge-platform filesystem detect --json` for passive discovery and
`forge-platform filesystem verify --path "${TMPDIR:-/tmp}" --json` for active
path-specific evidence. See the [filesystem guide](docs/filesystem/README.md)
for shared operations, explicit fallback policy and qualification results.
