# Platform qualification for the v0.2.0 target

These are maintainer-supplied results for the listed systems. They are
historical observations and cannot be loaded as current profile evidence.

| Platform | Stack and route | Observed outcome |
| --- | --- | --- |
| Samsung S26 Ultra, Termux, ARM64 | Mesa 26.3.1, EGL Device, Adreno 840 through Zink/Turnip | Hardware rendering qualified |
| Samsung S26 Ultra, Termux, ARM64 | Mesa 26.3.1, surfaceless EGL, llvmpipe | Software rendering independently qualified |
| Debian 13.8 VPS, x86-64, KVM, revision `b9ed503` | Mesa 25.0.7, surfaceless llvmpipe, LLVM 19.1.7 | OpenGL 4.5 Core passed all 15 stages with exact expected RGBA |
| Same Debian VPS and revision | Same surfaceless software renderer | OpenGL ES 3.2 passed all 15 stages with exact expected RGBA |

The Samsung run reported OpenGL 4.6 and OpenGL ES 3.2, with **80/80**
repeatability qualifications passed in aggregate. No per-route counts or
source revision were supplied.

On Debian the native probe compiled with Clang and the working tree stayed
clean. GLX was unavailable without X11. Vulkan verification failed. Virtual
GPU acceleration remains unverified. KVM hosting alone establishes no
virtual renderer capability.

No qualification is recorded here for Ubuntu, other devices, windowed
presentation, native Vulkan rendering, deployment targets or consumer
workloads. These observations predate the new selection and provisioning
changes. Repeat checks on the release candidate before certification.
