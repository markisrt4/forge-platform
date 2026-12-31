# Forge Platform CPU SDK

The C++17 SDK ships a position-independent static archive, public headers
and relocatable CMake package. It has no Python, graphics, benchmark or
numerical-library dependency. The native instruction and benchmark helpers
compile the same baseline implementation from `native/cpu.cpp`.

## Build and install

Use CMake 3.22 or newer and a compiler targeting the deployment ABI.
The package follows libMathForge's GNU install directories, named component,
namespace export and same-minor version compatibility.

```sh
cmake -S . -B build/sdk -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON
cmake --build build/sdk
ctest --test-dir build/sdk --output-on-failure
cmake --install build/sdk --prefix "${TMPDIR:-/tmp}/forge-platform-sdk"
```

For a standalone installation use `-DBUILD_TESTING=OFF`. On Termux select
`-DCMAKE_CXX_COMPILER=clang++` and install under a writable prefix.
Move the complete prefix with its relative include and library directories.
Point the downstream build's `CMAKE_PREFIX_PATH` at the new location.
The package test builds independent installed and relocated consumers and
checks component, version and cross-profile rejection. The contract test
evaluates synthetic masks and registers. It does not qualify hardware.

## Downstream dispatch

```cmake
cmake_minimum_required(VERSION 3.22)
project(MyDSP LANGUAGES CXX)
find_package(ForgePlatform 0.4 CONFIG REQUIRED COMPONENTS CPU)
add_library(my_dsp STATIC dispatch.cpp)
target_link_libraries(my_dsp PRIVATE ForgePlatform::CPU)
forge_platform_cpu_profile_v1(my_dsp runtime-dispatch)
forge_platform_cpu_variant_v1(my_dsp avx2 avx2.cpp)
```

```cpp
#include <forge_platform/cpu.hpp>
namespace cpu = forge::platform::cpu;
static int baseline(const int* x) { return x[0] + x[8]; }

#ifdef FORGE_PLATFORM_BUILT_AVX2
extern int accelerated(const int*);
#endif

int evaluate(const int* x) {
#ifdef FORGE_PLATFORM_BUILT_AVX2
    return cpu::select(cpu::Isa::avx2, accelerated, baseline)(x);
#else
    return baseline(x);
#endif
}
```

See `tests/sdk/consumer` for a complete project. Link the SDK publicly if
your public headers require it. Keep all dispatch and initialization in
baseline sources. Give optional functions a common ordinary C++ signature,
avoid static initializers in accelerated objects and always supply a valid
baseline. Do not pass scalable vector types across the baseline boundary.
The caller must guard every extension used by a variant, including any extra
requirements introduced by its own compiler flags.

## Profile contract v1

`ForgePlatform_PROFILE_VERSION` is 1. Apply exactly one profile to a concrete
target. Options are private to C++ compilation. Simply linking the SDK adds
the C++17 requirement and include path. Toolchain baseline flags remain the
consumer's responsibility. Start with portable flags for the intended ABI.

| Profile | Build behavior on GCC or Clang |
| --- | --- |
| portable | Strict FP, O2, no optional objects |
| auto-vectorized | Strict FP, O3 at the compiler target baseline |
| runtime-dispatch | Portable baseline plus requested isolated objects |
| native-local | Dispatch policy restricted to implicit native builds |
| diagnostic | Baseline with debug information and vectorization reports |

The variant helper accepts `neon`, `fma`, `avx2`, `fcma`, `sve`, `sve2` and
`sme`. Use one self-contained C++ source per variant. It checks the target
compiler's architecture and feature macros, then tries to compile the actual
source into a static archive. No target program runs at configure time.
Unsupported options, missing intrinsic headers or rejected source leave
the fallback and emit a configuration message. Inspect verbose CMake output
for compiler diagnostics. FCMA requires an isolated extension option.
Compilers requiring a raised architecture floor may skip it. The macro
`FORGE_PLATFORM_BUILT_<ISA>` indicates a built object only. Diagnostic
assembly probes can still be available independently.

For cross-builds, pass the same target toolchain file to both configurations
and use a separate prefix and clean build tree for each ABI. Select
`runtime-dispatch` for cross-target variants. The compiler checks use no
build-host CPU feature observations. The Python `cpu profile` schema describes
a C driver separately. Its flags and host observations are never imported
into the C++ build. No profile sets global native tuning or fast math.

## Runtime evidence and boundaries

- `detect()` returns a snapshot for the calling thread. A zero Linux ARM
  mask with its validity flag set is a real observation. ARM32 and AArch64
  use separate bit positions. Unknown platforms keep the portable path.
- `supports(snapshot, isa)` evaluates local instruction evidence. On x86-64
  XGETBV requires XSAVE and OSXSAVE. AVX requires XMM/YMM state and
  AVX-512F additionally requires opmask and ZMM state. Isolated benchmarks
  retain local scope. Production `eligible` and `select` require a stable
  singleton x86 affinity across detection for optional paths. A migratable
  thread falls back. The SDK never pins it.
- ARM `neon` and `asimd` are aliases. Use `neon_fp` for FP arithmetic.
  SVE and SME lengths are queried independently on each calling thread.
  Zero bytes means unknown. SVE2 requires SVE. Use `sme_f32f32` for FP32
  matrix operations. The SDK never sets vector length, streaming mode or ZA.
- Check immediately before use. Do not reuse snapshots or selected pointers
  across threads or changes in affinity, CPU availability or vector length.
  A check cannot prevent subsequent external changes. Detection and compiler
  acceptance do not establish numerical parity, utilization or acceleration.

## CPU deployment identity v1

Include `<forge_platform/identity.hpp>` and link ForgePlatform::CPU.
In forge::platform::cpu use `auto inventory = discover_identity();` then
`auto id = deployment_identity(inventory);`. Python offers
`forge_platform.cpu.discover_identity()` or
`deployment_identity(detect(), topology(Path("/sys")))`. Prefer discovery
to include sysfs hypervisor evidence. Both accept synthetic proc and sys
roots and a machine override for discovery.

No processor records means unavailable. Complete requires a supported machine,
all identity fields below, one record and topology entry per present CPU,
package and core IDs and exact reciprocal thread sibling groups. Cluster
IDs must be universally present or universally absent. Other evidence is
partial. Only complete returns a nonempty fingerprint. Never match empty
keys. Keep the owning string alive for downstream views. Recheck eligibility
independently on every dispatch.

ASCII grammar (list means one or more comma-separated children enclosed
in square brackets, sorted lexicographically by their full ASCII encoding
with duplicates retained at every level):

```
key     = "cpu-v1/" machine "/" scope "/" list(package)
package = list(cluster)
cluster = ["?"] list(core)
core    = list(thread)
thread  = vendor "." family "." model_id "." stepping       (x86_64)
        | implementer "." architecture "." part "." variant "." revision
          (aarch64, arm, armv7l, armv8l)
```

Vendor is case-sensitive [A-Za-z0-9_-]+. Numeric identity fields accept
unsigned decimal or 0x/0X hex through 2147483647 and emit shortest decimal.
Group core IDs within clusters within packages. Without cluster metadata
use one ? group per package. Numeric topology labels and processor order
never enter the key. Scope is guest for a cpuinfo hypervisor flag,
Hypervisor vendor field or nonempty sysfs hypervisor/type, physical otherwise.
Physical means no observed guest marker. Hidden virtualization cannot be
ruled out. This describes visible hardware classes, never host attestation.
Exclude serials, device IDs, display names, runtime masks, frequencies,
capacity, affinity, vector lengths and ISA flags other than the guest marker.
Offline CPUs missing from cpuinfo prevent matching rather than shrinking
the deployment. Change the version for incompatible grammar changes.
