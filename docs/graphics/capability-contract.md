# Graphics capability contract v1

Import the public functions from `forge_platform`. Results are ordinary
JSON-compatible dictionaries. Core types live in `forge_platform.contracts`
with native and package results in `qualification` and `provisioning`.
Treat returned records as read-only. No import starts discovery.

| Function | Result | Work performed |
| --- | --- | --- |
| `detect_system()` | `SystemInfo` | Read host and session metadata |
| `detect_graphics()` | `Inventory` | Include system, DRM/KGSL nodes, display variables and tool paths |
| `verify_graphics()` | `VerificationReport` | Run bounded diagnostics once |
| `capture()` | `CapabilitySnapshot` | Verify once and compare environment fingerprints before and after |
| `load(path, max_age=300)` | `CapabilitySnapshot` | Validate JSON and refresh inventory without running diagnostics |
| `select_profile(report, profile="auto", api="opengl", minimum="0.0", allow_software=False, *, qualifications=())` | `ProfileSelection` | Rank existing evidence |
| `plan_environment(selection, verify=False)` | `EnvironmentResult` | Propose child settings and identify conflicts |
| `qualify(api="opengl", platform="surfaceless")` | `Qualification` | Run an isolated [native workload](qualification.md) |
| `load_qualification(path)` | `Qualification` | Decode a result for validation at [selection](profiles.md) |
| `provision_graphics(groups=("runtime",), install=False)` | `ProvisioningResult` | [Plan or explicitly install](provisioning.md) missing packages |

## Reusing one observation

```python
import json
from pathlib import Path

from forge_platform import capture, load, plan_environment, select_profile

path = Path("graphics.json")
snapshot = capture()
path.write_text(json.dumps(snapshot), encoding="utf-8")

# A later process can load the same evidence.
cached = load(path)
inventory = cached["inventory"]
report = cached["verification"]
desktop = select_profile(report, "hardware", "opengl", "4.3")
vulkan = select_profile(report, api="vulkan")
proposal = plan_environment(desktop)
```

Within one process use the captured dictionary directly. Check `selected` for
None, including in diagnostic mode. A proposal never mutates the parent.
Only use settings for a child after checking its status and conflicts.
Explicit `verify=True` can run another EGL diagnostic for a conflict-free
Zink proposal. Invalid selection arguments and rejected snapshots raise
`ValueError`. File access failures can raise `OSError`.

## Evidence and status

Inventory reports API and acceleration status as `unverified`. Node access
reflects process permissions. Missing identifiers and tools are null. An
empty list can reflect restricted visibility.

| Status | Interpretation |
| --- | --- |
| `unavailable` | A prerequisite such as a utility or X11 display was absent |
| `unsupported` | Explicit lack of support, reserved for producers with that evidence |
| `failed` | Execution or initialization failed |
| `unverified` | No usable observation was established |
| `partial` | EGL initialization succeeded somewhere despite a nonzero utility exit |
| `available` | Evidence exists at the level of the specific record |

EGL availability describes initialization. A version and renderer in an EGL
profile or GLX report support a `context_observed` candidate. Vulkan
`device_enumerated` identifies a physical device and advertised version.
Renderer classes are heuristic. Unknown results are diagnostic-only.
Inventory and verification snapshots retain `qualification: not_tested`.
[Native EGL qualification](qualification.md) returns separate evidence for
an explicit rendering workload.

See [snapshot validation](snapshots.md) and [probe limits](probes.md).
