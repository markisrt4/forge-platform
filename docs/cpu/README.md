# CPU discovery

For native consumers see the [standalone C++17 SDK](sdk.md).

Forge applications can query Linux kernel evidence through frozen Python
records or the canonical CLI. Each call takes a fresh, read-only observation.
No call changes affinity, frequency, scheduling or vector length.

## Python and CLI

Import with `from forge_platform import cpu`. Each row gives a complete
command and its Python equivalent. Omit `--json` for labelled output.

| Command | Python | Result |
| --- | --- | --- |
| `forge-platform cpu detect --json` | `cpu.detect()` | `CpuInventory` |
| `forge-platform cpu topology --json` | `cpu.discover_topology()` | `CpuLayout` |
| `forge-platform cpu cache --json` | `cpu.discover_cache()` | `CacheHierarchy` |
| `forge-platform cpu capabilities --json` | `cpu.capabilities()` | `Capabilities` |
| `forge-platform cpu verify --json` | `cpu.verify()` | `Verification` |
| `forge-platform cpu probe --json` | `cpu.probe()` | `InstructionReport` |
| `forge-platform cpu compiler --json` | `cpu.compiler()` | `CompilerReport` |
| `forge-platform cpu libraries --json` | `cpu.libraries()` | `LibraryReport` |
| `forge-platform cpu benchmark --json` | `cpu.benchmark()` | `CpuBenchmark` |
| `forge-platform cpu profile --json` | `cpu.profile()` | `AccelerationProfile` |

See [benchmark controls](comparisons.md#controlling-a-comparison) for child affinity,
interleaving, thermal limits, size sweeps, libc copy and OpenBLAS thread evidence.

For FCMA, SVE, SVE2 and SME use [extended diagnostics](comparisons.md#extended-diagnostics-fp-c16).
The compiler, active probe and benchmark accept `--extended`. Live AArch64
verification reads the observer thread's vector lengths without setting them.

See [comparisons and SDK build profiles](comparisons.md) for native build steps, measurement units and version 1 contracts.

Pass `proc=Path(...)` to identity, topology and capability discovery, and
`sys=Path(...)` to topology and cache discovery. Defaults are /proc and /sys.
Identity and capabilities accept `machine=` for fixtures. For capabilities
supply the process ABI. For example, synthetic ARM64 masks can be provided
with `cpu.capabilities(machine="aarch64", reader={16: 3, 26: 0}.get)`.
A reader receives an auxiliary vector tag and returns an integer or None.
An injected reader replaces both mask mechanisms, including for missing
tags. A custom proc root uses only its own self/exe and self/auxv. An
explicit machine override skips live auxiliary vectors. Use a fixture
proc root too to isolate supplemental cpuinfo evidence.

## JSON version 1

Each successful query returns an object with integer `schema_version` 1,
`command` equal to the subcommand and the following record fields at top
level. Keys are sorted. Tuples become arrays, CPU masks contain ascending
logical IDs and unavailable values become null. Missing evidence is a
successful observation. Lightweight topology retains empty arrays for
unobserved cores and policies for compatibility.

The additive `abi` object on detect and capabilities is also available as
`cpu.process_abi()`. Its `kernel_architecture` is the observer's reported
machine name, even for a fixture. Its `process_architecture`, `pointer_bits`
and `byte_order` describe userspace. Source `elf` reads e_machine,
EI_CLASS and EI_DATA separately from /proc/self/exe. Both AArch64 and
x86-64 can have 32-bit pointers. ARM32 and i386 use their own ISA even
on a 64-bit kernel. Live fallback sources are the interpreter build target
(`interpreter`) and an unambiguous 64-bit machine (`kernel`). Ambiguous
data stays null. Source `override` uses the requested ISA and its usual
word size unless a matching fixture ELF specifies the data model.

- **detect** retains machine `architecture` and `processors` in logical CPU order.
  Each row has `cpu`, `vendor`, `model`, `microarchitecture` and raw ARM
  strings `implementer`, `architecture`, `variant`, `part`, `revision`.
  MIDR implementer values map to Arm (0x41), Broadcom (0x42), Cavium
  (0x43), NVIDIA (0x4e), Qualcomm (0x51), Samsung (0x53), Apple (0x61)
  and Ampere (0xc0). Only Arm parts 0xd03, 0xd05, 0xd08 and 0xd0b map
  to Cortex-A53, A55, A72 and A76 respectively. Unknown values retain
  raw identifiers without assigning a vendor or core from a part alone.
  Names never supply capability evidence.
- **topology** returns `affinity`, `topology` and `hardware_limits`.
  Topology includes `possible`, `present`, `online`, `cores` and `policies`.
  Core rows give `cpu`, `package_id`, `cluster_id`, `core_id`, scheduler
  `capacity` and `thread_siblings`. Policy rows give `name`, `cpus`,
  `current_khz`, `minimum_khz`, `maximum_khz` and `governor`.
  These limits are scaling settings. Join hardware rows by policy `name`
  for cpuinfo `minimum_khz` and `maximum_khz`. Both lists follow policy
  name order. Affinity uses sched_getaffinity first and proc self/status
  as fallback, even when a custom proc root is supplied.
- **cache** returns `caches` ordered by `level`, reporting `cpu` and
  `index`. Each entry also gives `id`, `type`, `size_bytes`, `line_size`
  in bytes, `associativity` in ways, `sets` and `shared_cpus`. Within a
  level and type, kernel ID identifies a cache. Without an ID, identical
  sharing masks identify repeats. The reporting CPU alone says nothing
  about sharing. Matching observations fill absent metadata, preserving
  the first observed values. Conflicting IDs or masks stay separate.
  Ambiguous partial records may remain duplicated. Android may expose
  only level, type and sharing. Missing geometry and IDs remain null.
- **capabilities** returns process `architecture`, raw ARM `hwcap` and
  `hwcap2` integers and `features` sorted by `name`. Each feature includes
  `source` and five independent nullable booleans.

## Reading feature evidence

`detected` means advertised by the OS or implied by architecture.
`true` records positive evidence. `false` means the relevant process mask
was available and the bit was clear. This describes the process view,
which can differ from physical silicon. A missing mask or absent cpuinfo
token alone leaves support unknown (null).

ARM reads AT_HWCAP and AT_HWCAP2 independently. Additive capabilities
fields `hwcap_source` and `hwcap2_source` identify `getauxval`, `procfs`,
`injected` or null. libc getauxval via ctypes takes priority. Zero with
clear errno is a valid mask. For each unavailable tag, /proc/self/auxv
provides a fallback using process word size and byte order. Feature
sources still identify the tag. Both ARM ABIs expose `neon`. AArch64
retains `asimd` with identical evidence, so these two entries represent
one capability. AArch64 uses `fp16` for vector arithmetic and
`fp16_scalar` for scalar arithmetic.
AArch64 `fma` follows FP with source `architecture`. ARM32 uses its own
VFP, NEON and VFPv4 bits. Unmapped extensions stay unknown. A missing
mask permits positive `cpuinfo` evidence from common Features tokens.
On x86, common flags supply `cpuinfo` evidence, including pni for SSE3
and individual AVX-512 subsets. Missing records can limit that view.

`compilable` requires toolchain evidence, `executable` requires instruction
and OS state evidence, `utilized` requires observed workload use and
`qualified` requires independent acceptance evidence. All four remain
null in passive discovery. Only explicit verification can fill `executable`.

## Execution verification

On Linux x86-64, build the optional helper with GCC or Clang and C++17.
Run these commands from the repository root. The last step is optional
when passing the executable path directly.

```sh
make -C native forge-cpu-probe
forge-platform cpu verify --probe ./native/forge-cpu-probe --timeout 5 --json
make -C native install-cpu PREFIX="$HOME/.local"
```

Use a trusted executable on PATH (for example in $HOME/.local/bin) or an
explicit path. No graphics headers or libraries are required. The target
uses baseline x86-64. Keep optional ISA flags out of the build environment.
Python never builds the helper. Discovery and performance sampling never run it.

```python
from forge_platform import cpu

report = cpu.verify(timeout=5)
for feature in report.local_features or report.features or ():
    print(feature.name, feature.executable, feature.execution_source)
```

The version 1 `verify` object contains `architecture`, `hwcap`, `hwcap2`,
`features`, `status`, `reason` and `registers` alongside the common envelope.
Additional fields are `scope`, `local_features`, `contradictions`,
`hwcap_source` and `hwcap2_source`. The latter two preserve mask acquisition
mechanisms independently of the per-feature sources.
Each ExecutionFeature extends the discovery fields with `execution_source`.
True indicates supported execution under the observed ABI and OS state,
false indicates a missing prerequisite, and null means insufficient evidence.
Compiler support, library use and workload qualification remain unknown.

- On Linux x86-64, the helper reads CPUID leaf 1 (ecx1, edx1), leaf 7
  subleaf 0 (ebx7, ecx7, edx7) and subleaf 1 (eax71). Unsupported leaves
  yield zero. It reads XCR0 only with both XSAVE and OSXSAVE. The parent
  validates a fixed-width forge-x86-64-v1 record before using any field.
  The registers object includes these integers and nullable xcr0.
  With scope `helper_local`, read `local_features` for CPUID detection and
  local executable state. The process `features` array preserves common
  cpuinfo flags with unknown execution state. A missing common flag
  remains unknown even if the helper advertises it. A positive common
  flag contradicted by CPUID appears in `contradictions` and makes the
  report partial. Linux x86-64 preserves XMM
  state for SSE. AVX, AVX2 and FMA require their individual bits, AVX
  and XCR0 mask 0x06. AVX-512 subsets also require AVX512F and mask
  0xe6. Execution sources are CPUID and CPUID+XGETBV.
  This is a helper observation without affinity changes. It cannot
  guarantee identical capabilities across heterogeneous cores or after
  migration. It does not run SIMD workloads.
- On Linux ARM and Android/Termux ARM, no helper is required. Kernel
  AT_HWCAP and AT_HWCAP2 describe process-usable extensions. AArch64
  FMA follows FP (AT_HWCAP+architecture). ARM32 uses its separate VFP,
  VFPv4, NEON, ASIMDHP (bit 23) and ASIMDDP (bit 24) definitions.
  Scope is `process_abi`. Unmapped extensions and cpuinfo-only
  evidence leave execution unknown. No vector lengths or modes change.
  The registers object is null outside successful x86-64 observations.

Available and partial reports exit 0. Partial indicates incomplete
execution evidence. Missing tools, unsupported architectures or absent
masks yield unavailable (3). Failed probes exit 4 with a reason such as
`timeout`, `illegal_instruction`, `execution_error`, `output_limit` or
`malformed_output`. Passive evidence survives failures. The shared runner
limits output to one MiB and isolates the child in a separate session.
Timeouts must be positive and at most 60 seconds (default 5). Invalid
arguments exit 2. For synthetic ARM checks, `verify` accepts the same
`proc`, `machine` and `reader` arguments as `capabilities`.

## Active ARM instruction tests

Build on the target with GNU Make, a C++17 GCC or Clang toolchain and
Linux libc headers providing getauxval. Use the command matching the
intended target. A cross-compiler needs its target sysroot.

| Target | Build |
| --- | --- |
| Pi 4 or Pi 5, Linux AArch64 | `make -C native forge-cpu-probe CXX=g++` |
| ARM32 Linux hard float | `make -C native forge-cpu-probe CXX=arm-linux-gnueabihf-g++` |
| AArch64 cross-build | `make -C native forge-cpu-probe CXX=aarch64-linux-gnu-g++` |
| Termux ARM | `make -C native forge-cpu-probe CXX=clang++` |
| Linux x86-64 verification | `make -C native forge-cpu-probe CXX=g++` |

On Linux, install with `make -C native install-cpu PREFIX="$HOME/.local"`.
Repeat any CXX override on installation. Cross-builds can stage with
`DESTDIR=/tmp/forge-stage PREFIX=/usr`. On Termux use
`make -C native install-cpu CXX=clang++ PREFIX="$PREFIX"`.
The CPU target rebuilds for the compiler's -dumpmachine target. The
default graphics build and install are independent. Use clean flags
without host tuning or optional extensions. The dispatcher uses ARMv8-A
or ARMv7-A with VFPv3-D16. Each instruction object has separate flags.
No LTO or fast math is used. Compilation failures print diagnostics and
select a baseline stub for the affected operation. Check the build log
for the cause. Unsupported compiler targets fail the build.

```sh
forge-platform cpu probe --probe ./native/forge-cpu-probe --timeout 5 --json
```

```python
from forge_platform import cpu

report = cpu.probe(helper="./native/forge-cpu-probe", timeout=5)
for test in report.tests:
    print(test.name, test.status, test.reason, test.expected, test.observed)
```

Use only a trusted executable. The parent requires process mask evidence
for each prerequisite. Supplemental cpuinfo alone cannot launch a test.
A fresh child rechecks its own AT_HWCAP before invoking one operation.
The timeout applies separately to each child. No process affinity changes
are made. x86-64 supports verify only. Active probe returns unavailable there.

The v1 probe JSON envelope includes `status`, `reason`, passive `evidence`,
`helper`, `protocol` (forge-arm-v1), `scope` (helper_local) and ordered
`tests`. Each row has `name`, `requires`, `status`, `reason`, `exit_code`,
`expected` and `observed`. The last two are concatenated hexadecimal
lane bits in lane order. Observed data is null without a valid frame.
The frame identifies the helper ABI and test. Python independently checks
all 128 bits. Each result concerns one operation in one child, with no
workload qualification or guarantee about migration to other CPUs.

| Operation | Reference per lane |
| --- | --- |
| fp32, fp64, fp16 | 1.5 + 2.25 = 3.75 |
| fma32, fma64 | (1+d)(1-d) − 1 = −d² for d = 2⁻¹³ or 2⁻²⁷ respectively |
| integer | 17 + 25 = 42 |
| dotprod | 1 + 4 × 2 × (−3) = −23 |

Separate rounding would yield zero for each FMA. Register barriers keep
inputs opaque and force vector outputs. FP64 requires AArch64. FP16
and dot product are optional and independent of baseline Pi 4 support.

- Passed tests retain their results even if a sibling fails or is skipped.
- Unsupported rows indicate a clear feature bit or an incompatible ABI.
- Unavailable rows distinguish missing evidence, tool_missing, uncompiled,
  no_mask (child lookup failed) and rejected (child mask differs).
- Failed rows distinguish execution_error, timeout, output_limit,
  illegal_instruction, malformed_output and numerical_mismatch.
- Exit 0 indicates at least one pass and no failures. Unavailable siblings
  make this partial. Exit 2 indicates invalid arguments, 3 no observations
  and 4 any test failure. Inspect individual rows for coverage.

## Compiler evidence

```sh
forge-platform cpu compiler --cc clang --timeout 10 --json
forge-platform cpu compiler --cc aarch64-linux-gnu-gcc --json
```

```python
from forge_platform import cpu

report = cpu.compiler("gcc", timeout=10)
for loop in report.auto_vectorization:
    print(loop.precision, loop.vectorized, loop.instruction, loop.remark)
for case in report.tests:
    print(case.feature.name, case.feature.compilable, case.instruction, case.vectorization)
```

Pass a trusted C driver name or path, default `cc`. Use a cross-driver
with an appropriate sysroot for another target. The v1 report includes
`compiler`, `family`, `version`, `target` from -dumpmachine,
`architecture`, `pointer_bits`, `byte_order`, `data_model`, ARM32
`float_abi`, `predefined_isa` and `tests`. Scope is `compiler_target`.
Compiler version strings omit surrounding quotes and whitespace.
Preprocessor macros describe the default translation environment. Clang
is recognized before its GCC compatibility macros. ARM base PCS identifies
the calling convention and does not rule out hardware arithmetic.

Each row records `feature`, `flags`, `flags_accepted`, `instruction`,
`vectorization` and `reason`. A syntax-only flag check precedes the
intrinsic fixture. The compiler translates temporary C input to assembly on
stdout with strict floating-point semantics. Generated code is never
linked or executed. The driver and its headers must be installed separately.

| Target | Integer SIMD fixture | Fused FP32 fixture |
| --- | --- | --- |
| ARM32 | NEON with -mfpu=neon | -mfpu=neon-vfpv4 |
| AArch64 | NEON with -march=armv8-a | -march=armv8-a |
| x86-64 | AVX2 with -mavx2 | -mavx -mfma |

ARM32 and AArch64 also have independent `fp16` and `dotprod` rows. The
first uses -march=armv8.2-a+fp16 to compile a vector half-precision add.
The second uses -march=armv8.2-a+dotprod for signed integer dot product.
ARM32 also specifies -mfpu=neon-fp-armv8 on those rows. Neither extension
is required by the portable baseline.

Flags apply only to the individual fixture. A rejected flag or source sets
`compilable` false for that exact invocation. Missing headers can cause a
source rejection. Transport errors leave the result unknown. A recognized
vector mnemonic in forge_simd is independent of a GCC or Clang positive
vectorization remark for a separate unsigned addition loop. Missing
remarks or unfamiliar assembler syntax leave those fields null. Neither
the host ISA nor processor execution safety follows from cross-compilation.

The additive v1 `auto_vectorization` array reports `fp32` and `fp64` in
separate translation units without per-ISA overrides. Each contains a
single elementwise addition loop at -O3 with fast math disabled. Fields
are `precision`, `compiled`, `vectorized`, `instruction`, `remark` and
`reason`. A positive loop remark or recognized packed addition sets
`vectorized` true. Scalar code alone leaves it null. This is common for
strict ARM32 builds. A missing confirmation yields a partial report and
does not invalidate other results. The original per-intrinsic
`vectorization` field remains the unsigned loop remark.

## Numerical library evidence

```sh
forge-platform cpu libraries --timeout 10 --json
```

```python
report = cpu.libraries(timeout=10)
for item in report.libraries:
    if item.evidence:
        print(item.feature.name, item.evidence["blas_build"], item.evidence["pools"])
```

Scope is `isolated_interpreter`. The v1 response records `interpreter`,
`thread_environment` and `libraries` in NumPy, SciPy, pyFFTW order.
Each optional package imports in a separate child using the current
Python executable. A top-level package missing from that interpreter
sets `feature.detected` false and appears in `absent_packages`. Missing
optional packages alone do not downgrade successful observations. If
all are absent, status is unavailable. Failed inspections alongside
successful imports yield partial. Broken imports, invalid worker JSON and
timeouts leave detection unknown. Sibling results survive. Only inspect
trusted Python environments. A subprocess limits failure propagation
but still runs package initialization code.

Each successful row has a versioned `evidence` record. Metadata is
best-effort and varies with library versions and OS permissions.

- `name` and `version` identify the package. `blas_build` and
  `lapack_build` come from package build metadata. `blas_provider`
  identifies the SciPy double GEMM wrapper when available.
- `baseline`, `dispatch` and `cpu_features` reflect NumPy's own
  declarations. The worker explicitly imports `numpy.lib.introspect`.
  `selected` maps each reported function/signature to its current target
  from opt_func_info. An empty result differs from unavailable data (null).
- `fft_module` describes a visible FFT implementation or entry point.
  Its legacy meaning is unchanged. `fft_frontend` names the API package,
  `fft_backend` identifies an available implementation and
  `fft_backend_source` names the supporting module. For example, SciPy
  may expose scipy.fft._basic while scipy.fft._pocketfft supplies PocketFFT.
  The worker checks the package-specific provider, without attributing
  a NumPy dependency to SciPy. `fft_workers` reports the SciPy or pyFFTW
  setting. Actual dispatch in the caller remains unknown.
- `loaded` contains relevant shared object names observed in child
  procfs maps. Dependencies can load additional libraries. `pools`
  contains threadpoolctl observations when installed, including backend,
  API, version, architecture, threading layer and configured thread count.
  Pool `source` identifies threadpoolctl or openblas_getters. When no
  OpenBLAS pool is reported, the child checks executable OpenBLAS mappings
  in its own procfs maps. It requires RTLD_NOLOAD and uses only the
  configuration and thread-count getters, including known symbol suffixes.
  Fallback records include `library` (basename) and nullable `configuration`.
  No library search or thread setters are used. Restricted maps, missing
  getter symbols or unsupported loader flags can leave fields unavailable.
  Environment settings are requests and may differ from pool settings.
  An empty observed list and unavailable metadata (null) are distinct.

Neither command measures throughput, calls numerical workloads, changes
thread counts or infers utilization or workload qualification. Both
include `status` and `reason`. Available and partial reports exit 0,
invalid arguments 2, unavailable tools or packages 3 and failed
diagnostics 4. Timeout is per child, positive and at most 60 seconds,
default 10. Each child has the shared one MiB output limit.

## Integration and qualification

`cpu.topology(sys)` and `cpu.observer_affinity(proc)` are the lightweight
sampling APIs. Performance re-exports CpuCore, CpuTopology and
FrequencyPolicy and retains its version 1 snapshot shape. Ordinary sampling
skips processor identity, hardware frequency limits, cache and ISA discovery.

Prioritize physical Raspberry Pi 4 and Pi 5 on Linux ARM64, then Linux
x86-64 and Android/Termux visibility checks. Android access controls,
virtualization, offline CPUs and hotplug can hide or change observations.
Snapshots across files are non-atomic. Synthetic fixtures exercise parsing
and compatibility only. Hardware qualification and phone-specific tuning
remain outside this increment.
