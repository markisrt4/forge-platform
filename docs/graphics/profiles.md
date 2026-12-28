# Qualification-aware graphics profiles

Use `select_profile` to filter existing evidence. With no supplied
qualifications this retains the original v1 behavior and JSON shape.
Selection never launches a rendering probe. The CLI runs utility verification
when no snapshot is supplied.

## Headless example

A headless path needs an EGL device or surfaceless context. No X server is
needed. This example assumes a provisioned native executable and a machine
with a working software surfaceless implementation.

```bash
dir=$(mktemp -d)
forge-platform graphics snapshot --json > "$dir/snapshot.json"
forge-platform graphics qualify --platform surfaceless --api opengl --json > "$dir/gl.json"
forge-platform graphics profile --snapshot "$dir/snapshot.json" \
  --qualification "$dir/gl.json" --api opengl --profile software --json
```

For hardware, qualify `--platform device --device 0` and inspect the actual
renderer. Use `--profile hardware` only after identifying a hardware route.
The number is a trial index. Repeat `--qualification PATH` to supply additional
results to `graphics profile` or `graphics env`. Use trusted local files.
A profile exit of zero indicates matches. Exit 3 means no matches and
exit 2 indicates invalid arguments or rejected evidence.

## Consumer policy

```python
from pathlib import Path

from forge_platform import load, load_qualification, select_profile

snapshot = load(Path("snapshot.json"))
result = load_qualification(Path("device.json"))
choice = select_profile(
    snapshot["verification"], "hardware", "opengl", "4.3", qualifications=[result]
)
candidate = choice["selected"]
if candidate is None or choice["qualification"] != "qualified":
    raise RuntimeError("A qualified hardware context is required")
print(candidate["renderer"], candidate["platform"], candidate["device"])
```

* Discovery evidence remains `context_observed` for EGL/GLX and
  `device_enumerated` for Vulkan. With supplied evidence, each matching
  candidate also carries `qualification` of `qualified`, `failed` or
  `not_tested`. The top-level value describes the selected route, or
  `failed` when a matching failure prevented selection.
* Auto ranks hardware before virtual before permitted software. Within a
  class, qualified paths precede untested paths, then higher versions and
  core contexts win. Hardware, virtual and software profiles restrict the
  class. Auto and headless exclude software unless `--allow-software` is
  explicit. Diagnostic includes unknown and failed routes and selects none.
* Failed paths with established renderer identity are excluded from normal
  selection. Early failures, unavailable tools and unsupported results cannot
  identify a tested renderer and are rejected as selection inputs.
* Selection checks the qualification timestamp against a 300-second lifetime
  and compares its fingerprint to fresh inventory. It validates native stages,
  requested API, device, EGL platform, profile, renderer text and class, and
  observed major/minor version. An index alone cannot prove device identity.
  Ambiguous same-renderer devices are rejected. The newest matching record
  wins and a failure wins a timestamp tie.
* A raw verification report has no timestamp. Use `load` to validate saved
  snapshots. Recapture on driver or environment changes. Consumers must
  still verify their own context, especially after any child override.
