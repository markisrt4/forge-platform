# Platform qualification for v0.2.0

These are maintainer-supplied historical observations. They cannot be
loaded as current profile qualification evidence.

## Validated rendering routes

Final functional validation was performed at revision `21800e8`.

| Platform | Renderer | Classification | EGL route | OpenGL | GLES |
| --- | --- | --- | --- | --- | --- |
| Samsung S26 Ultra, Termux, ARM64 | Adreno 840, Zink/Turnip | Hardware | Device 0 | 4.6 | 3.2 |
| Samsung S26 Ultra, Termux, ARM64 | llvmpipe | Software | Surfaceless | 4.6 | 3.2 |
| Ubuntu 24.04 VM, x86-64 | VMware SVGA3D | Virtual | Device 0 | 4.3 | 3.1 |
| Ubuntu 24.04 VM, x86-64 | VMware SVGA3D | Virtual | Surfaceless | 4.3 | 3.1 |
| Debian 13.8 VPS, x86-64, KVM | llvmpipe | Software | Surfaceless | 4.5 | 3.2 |

All listed routes passed native rendering qualification.

## Graphics stacks

- Termux: Mesa 26.3.1, LLVM 21.1.8.
- Ubuntu: Mesa 25.2.8, LLVM 20.1.2 for llvmpipe.
- Debian: Mesa 25.0.7, LLVM 19.1.7.

Renderer classification is based on observed rendering evidence rather
than the EGL device label or the presence of virtual GPU hardware.

## Cumulative rendering results

| Environment | Renderer class | Passed | Failed |
| --- | --- | ---: | ---: |
| Termux Adreno 840 | Hardware | 42 | 0 |
| Termux llvmpipe | Software | 42 | 0 |
| Ubuntu VMware SVGA3D | Virtual | 6 | 0 |
| Debian VPS llvmpipe | Software | 4 | 0 |
| Total | | 94 | 0 |

These counts span multiple development revisions. The Termux results
include 80 repeatability runs and four final qualification runs.

All final native rendering checks passed all 15 qualification stages.
Termux and Debian returned exact expected RGBA values. Ubuntu returned
RGBA values within the permitted pixel tolerance.

## Functional and quality validation

| Capability | Ubuntu | Debian VPS | Termux |
| --- | --- | --- | --- |
| Native compilation | Passed | Passed | Passed |
| Rendering qualification | Passed | Passed | Passed |
| Provisioning dry-run | Passed | Passed | Passed |
| Satisfied-state install path | Passed | Passed | Not tested |
| Qualification-aware profiles | Passed | Passed | Passed |
| Full Forge CI quality | 15/15 | Not run | 15/15 |
| Deployment boundary | Passed | Passed | Passed |

Ubuntu and Debian reported nine installed graphics dependencies.
Termux reported five installed dependencies. All provisioning plans
reported zero missing packages, zero unavailable packages and empty
transactions.

Qualification-aware selection preserved renderer policy and did not
apply unsolicited environment overrides.

## Limitations

- Actual installation of missing graphics packages was not exercised
  through the final provisioning CLI.
- Independent runtime rejection of stale or mismatched qualification
  evidence was not exercised during final platform validation.
- Native Vulkan rendering and windowed presentation are not qualified.
- Debian virtual GPU acceleration remains unverified.
- Rendering measurements are bounded diagnostic observations, not
  sustained GPU performance benchmarks.
- Thermal observations are host sensor readings, not necessarily GPU
  temperatures.
- Raspberry Pi, Orange Pi, Renegade and other physical deployment
  targets require separate qualification.
- Downstream application and library integration requires independent
  consumer workload validation.
- Windows graphics support is not qualified.

Historical qualification does not guarantee equivalent behavior after
driver, hardware, environment or dependency changes.
