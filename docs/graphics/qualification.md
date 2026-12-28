# Native EGL rendering qualification v1

The optional `forge-egl-probe` executable tests one process, one EGL display
and one context. Python installation and ordinary graphics commands require
neither the binary nor graphics libraries. No driver or environment changes
are made. The executable is independent of renderer frameworks.

## Build from the repository root

Use GNU Make, a C++17 compiler, and recent Khronos EGL and GLES3 headers
(`EGL/egl.h`, `EGL/eglext.h`, `GLES3/gl3.h` and their platform headers).
The headers must expose EGL device extensions. Only the dynamic loader is
linked explicitly. EGL and GL entry points are resolved at runtime.

On Linux with development headers available, run

```sh
make -C native CXX=c++
```

On Termux with Clang and headers available, run

```sh
make -C native CXX=clang++
```

Use `CPPFLAGS=-I/path/to/include` as a Make argument for staged headers.
The binary can be passed directly via `--probe`. Optional provisioning uses
`make -C native install PREFIX="$HOME/.local"` on Linux or
`make -C native install CXX=clang++ PREFIX="$PREFIX"` on Termux.
The default lookup uses PATH. Only run a trusted executable.

## Independent Termux hardware checks

From the checkout, use the current Python source without reinstalling it.
Run each command independently. These checks are outside the unit suite.

```bash
probe="$PWD/native/forge-egl-probe"
for api in opengl gles; do
  PYTHONPATH=src python -m forge_platform.cli graphics qualify --probe "$probe" \
    --api "$api" --platform device --device 0 --timeout 30 --measure --json
  PYTHONPATH=src python -m forge_platform.cli graphics qualify --probe "$probe" \
    --api "$api" --platform surfaceless --timeout 30 --measure --json
done
```

Device zero is a trial selection. Inspect `evidence.devices`, `observed_device`,
`device_identity`, `renderer`, `version` and the top-level `renderer_class`
on **each** invocation. Device labels use DRM paths, EGL names and software
markers when available. An unknown label is possible. Indices are local to
one enumeration and have no correspondence to Vulkan indices. A device
display must return the same EGL device handle that was selected. There is
no alternate device or display retry. Surfaceless uses the driver's default
surfaceless implementation and carries no device index.

For the target configuration, check for Zink with Adreno 840 on the hardware
route and llvmpipe on the software route. The actual result depends on the
installed stack. A software pass qualifies software rendering only. GL text
cannot independently prove the Vulkan driver identity. No Mesa override is
required by the probe.

## Consumer interface

```python
from forge_platform import qualify

result = qualify(api="gles", platform="device", device=0, timeout=30, measure=True)
if result["status"] == "qualified":
    print(result["renderer_class"], result["evidence"])
else:
    print(result["failure_stage"], result["reason"])
```

The Python function returns `forge_platform.qualification.Qualification`.
It raises `ValueError` for invalid arguments. A missing executable yields
`unavailable`. Use `executable=` to override the default search.
The CLI accepts 0 < timeout <= 300 seconds and bounds stdout to one MiB.
Driver stderr is excluded from JSON. Timeouts and malformed reports fail
closed. Argument parsing errors go to stderr.

| CLI exit | Meaning |
| --- | --- |
| 0 | All stages passed |
| 2 | Invalid arguments or out-of-range device in this enumeration |
| 3 | Unavailable executable, library, device or unsupported capability |
| 4 | Probe execution, protocol, initialization, rendering or cleanup failure |

## Native protocol and scope

The lower-level invocation is `forge-egl-probe opengl device 0` or
`forge-egl-probe gles surfaceless -1`. Both APIs work with either platform.
Use the wrapper for timeout enforcement. The binary returns zero for a
delivered JSON record, including reported failures. Invalid syntax returns
two. Native `--measure` waits up to two seconds after emitting the line for
the parent to close stdin. The wrapper adds classification using the shared
renderer heuristic, transport diagnostics and optional measurements.

The ordered `passed` array lists completed stages. `failure_stage` records
the first unsuccessful stage and `reason` includes available EGL/GL error
codes, shader or link logs, framebuffer status or pixel diagnostics. Later
workload stages are skipped. Cleanup runs even on failure. Only interpret
observations after their producing stage ran.

Both paths require EXT platform dispatch and KHR surfaceless contexts.
The device route requires device enumeration and query support. The
surfaceless display requires EGL_MESA_platform_surfaceless. Version one
requests desktop OpenGL 3.3 core or ES 3.0 and records observed major/minor
and driver strings. Higher compatible versions are accepted.

The probe compiles and links shaders, allocates an RGBA8 texture, checks
framebuffer completeness, clears to transparent black and draws a triangle.
Synchronous readback at (2,2) in a 4×4 target must match [64,128,191,255]
within two levels per channel. The wrapper rechecks this evidence.
Success covers this workload only. Presentation, consumer shaders, sustained
performance and other devices remain untested. Existing version-one snapshots
and profile selection never acquire a rendering qualification implicitly.

Initialization and rendering durations use a monotonic clock in milliseconds.
Initialization includes library loading through GL identity discovery.
Rendering includes shader compilation through readback validation. Cleanup
is separate. With `--measure`, the released Linux performance backend reads
child CPU seconds and peak RSS bytes immediately before exit and host thermal
zones afterward. Missing counters are null and missing temperatures yield
an empty mapping. No GPU memory, GPU utilization or GPU-specific temperature
is inferred.
