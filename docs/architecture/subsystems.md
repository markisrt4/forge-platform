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
