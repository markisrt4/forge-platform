# Subsystem boundaries

## Hardware deployment

Preserve deploy/, sources/, the kernel submodule revision, and existing hardware workflows. Existing Renegade kernel builds, external modules, rollback and acceptance procedures retain their current interfaces and release lifecycle.

## Runtime platform services

Introduce a separately installable Python package under src/forge_platform with a canonical forge-platform CLI. Add system discovery, provisioning and graphics modules incrementally. Keep optional native probes independent of kernel builds. Runtime tests must run without physical GPUs or initialized kernel submodules.

Use separate runtime quality, graphics qualification and package release workflows. Scope triggers to relevant paths. Forge CI orchestrates qualification; forge-platform owns discovery and environment management. Consumer libraries own rendering contexts, domain shaders and rendering policy.

## Preservation gate

Before merging feature/graphics-infrastructure, compare against base commit 1a32946d15dedf1a2fa75ab6712402fab7c15f43:

```sh
git diff --exit-code 1a32946d15dedf1a2fa75ab6712402fab7c15f43 HEAD -- deploy sources .gitmodules .github/workflows/external-mpp.yml .github/workflows/renegade-kernel.yml .github/workflows/renegade-rtl8852cu.yml .github/workflows/rk3328-artifact-regression.yml
```

Any intentional exception requires separate approval. Do not migrate existing deployment commands in this feature.

## Graphics discovery and reuse

The [Python interface](../graphics/capability-contract.md) and CLI share the
same discovery functions. Inventory reads host metadata independently of
diagnostic execution. Snapshot capture combines both and checks for changes.
Loading checks nested records against the same typed contracts used by
producers, then checks the current environment. Selection and environment
planning consume existing evidence. Only explicit proposal verification can
run an additional diagnostic. Consumers retain responsibility for creating
and qualifying their own rendering contexts.

[Rendering qualification](../graphics/qualification.md) runs a separately
provisioned native executable through the bounded diagnostic runner. The
Python boundary validates the evidence and optionally observes the child
through the existing performance backend. Neither snapshots nor selection
launch the native workload.

## CPU discovery and performance

[CPU discovery](../cpu/README.md) owns identity, layout, cache and ISA
contracts. CPU and performance share internal kernel readers. Performance
imports the CPU layout records and calls only lightweight topology and
affinity discovery. Its schema v1 and resource-bound calculations stay
independent of extended inventory. CPU discovery has no performance
imports. Consumers own workload selection, dispatch and CI allocation.

Explicit `cpu.verify()` consumes passive evidence. ARM relies on the kernel
process ABI. On x86-64 the shared bounded probe runner isolates CPUID and
guarded XGETBV in an optional executable. Python validates the register
record and applies ISA prerequisites. The separate native build target
leaves the graphics build and installation defaults unchanged. Execution
evidence does not establish numerical library use or workload qualification.

The subsystem-independent `forge_platform.runner` owns bounded transport,
process-group cleanup and observation. Graphics re-exports its existing
symbols. CPU verification keeps x86 helper observations separate from
process-visible flags. Explicit `cpu.probe()` runs isolated ARM instruction checks.
The baseline helper dispatches a single mask-authorized operation per
child. Python checks every lane against an independent reference.

Compiler and library diagnostics are opt-in CPU operations. Both use
the bounded runner. Compiler evidence belongs to the selected target,
independently of the observer ABI. Numerical packages load only in
short-lived diagnostic interpreters. Dispatch and thread-pool metadata
describe those children. Workload utilization and acceptance require
separate evidence from the application.

Only the explicit [CPU comparison API](../cpu/comparisons.md) imports
performance measurement services lazily. The performance benchmark
schedules independent trials, and the bounded runner transports checked
child timings. CPU discovery and ordinary performance sampling have no
dependency on the benchmark executable. Acceleration profiles describe
C target and per-object options for SDK consumers. The consuming project
owns runtime dispatch and any acceptance thresholds.

The [C++17 CPU SDK](../cpu/sdk.md) owns baseline native capability checks
in `native/cpu.cpp`. The CPU helpers reuse that implementation. The SDK
has no dependency on Python or the helper executables. Installed CMake
profiles check compiler-target support separately from runtime eligibility.

## Filesystem services

The [filesystem subsystem](../filesystem/README.md) owns path-scoped discovery,
explicit verification and shared filesystem operation mechanisms. Passive
inventory never creates probe files. Active verification uses private staging
beneath the requested path. Consumers retain content validation, transaction
policy and authorization. Forge CI bootstrap remains independent.
