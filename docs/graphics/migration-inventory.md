# Graphics migration inventory (FP-G01)

Initial audit; not a completed migration.

| Source | Finding | Disposition | Qualification |
|---|---|---|---|
| OpenRoadCode development/termux/configure_graphics.sh | Android properties, KGSL presence, Mesa package planning, Freedreno candidate, Zink recommendation, probe tool discovery | Migrate generic logic after tests; distinguish candidate from verified backend | Pending |
| OpenRoadCode development/termux/README.md | Graphics setup documentation identified by search | Reconcile after source review | Pending |
| deploy/kernels/libre-computer/rk3328/6.12/hardware-report.sh | DRM connector status, loaded modules, video devices, broader acceptance report | Preserve; reuse relevant discovery concepts without invoking privileged diagnostics | Pending |
| libEarthForge, libSDRForge, libAVForge, ForgeMetalWare | Initial glxinfo search returned no matches | Broader source and active branch audit required | Pending |

No consumer code removed. No hardware qualification performed. All target environments remain not yet tested under the shared contract.

Next: complete source audit, define versioned capability schema, implement read-only discovery and deterministic tests before provisioning or consumer migration.
