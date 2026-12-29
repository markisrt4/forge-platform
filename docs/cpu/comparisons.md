# CPU comparisons and SDK build profiles

FP-C07 measures the local execution environment. FP-C08 describes a C
compiler target. Neither operation changes affinity, scheduling, thread
counts or governors. A measurement does not select a deployment policy.

## Build and run

Use a trusted GCC or Clang C++17 compiler. Both helpers are optional and
independent of the graphics build. For Termux set CXX=clang++ on make.
The register helper supplies additional local x86-64 execution evidence.
ARM verification uses the process masks directly.

```sh
make -C native forge-cpu-benchmark forge-cpu-probe CXX=clang++
forge-platform cpu benchmark --helper ./native/forge-cpu-benchmark \
  --probe ./native/forge-cpu-probe --size 262144 --passes 32 \
  --warmups 3 --repetitions 5 --numpy --json
```

Use `make -C native install-cpu-benchmark install-cpu PREFIX="$HOME/.local"`
to install both. Repeat the compiler override as needed. On Termux use
`PREFIX="$PREFIX"`. With installed helpers on PATH the equivalent Python
call is `cpu.benchmark(numpy=True)` after `from forge_platform import cpu`.
Omit NumPy to avoid importing it. No code builds automatically. Use
a matching toolchain and ABI on each deployment target.

## Measurement protocol

The observer obtains execution evidence once. Explicit SIMD and fused
objects require advertised features and confirmed execution support.
On x86 both common process flags and helper-local CPUID/XGETBV support
must agree. The timed child rechecks AVX state and AVX2 or FMA through
compiler CPU support builtins. ARM rechecks its own Linux HWCAP bits.
Each trial runs in a fresh bounded subprocess. A child can migrate.
An observation cannot certify other CPUs or remove the need for runtime
checks. No new optimized instructions are injected into existing programs.

| Workload | Implementations | Work unit |
| --- | --- | --- |
| real | scalar, auto, NEON or AVX2 target, fused, optional NumPy | one FP32 x*y+x |
| complex | scalar, auto, NEON or AVX2 target, optional NumPy | one interleaved complex FP32 multiply |
| memory | scalar, auto, optional NumPy | logical bytes read plus written by a copy |

Scalar and automatic objects use the compiler target baseline with
contraction disabled. Scalar loop and SLP vectorization are disabled,
and scalar copy uses volatile destination writes. Automatic optimization
may vectorize or lower a copy to libc. The auto label identifies a build
mode. It does not guarantee SIMD code generation. The x86 vector object
targets AVX2 even when the arithmetic needs only AVX. Fused multiply-add
uses explicit intrinsics. Optional objects are separate and LTO is off.
NumPy uses preallocated outputs and two ufunc passes for real arithmetic.
NumPy timings include its call overhead. No thread tuning is performed.

Inputs are small signed integer multiples of one quarter. Independent
integer reference expressions give exact sixteenth-unit results including
for fused arithmetic. Each trial checks every lane after warming and
again after measurement. The output buffer is invalidated before timing.
No rate or speedup is reported for a case with a failed or missing trial.
These exact fixtures check parity on the benchmark data. For separate
rounding-sensitive FMA checks use the ARM instruction probe.

`size` is the number of FP32 words (8 through 8388608, multiple of 8).
Each child warms up for 1–16 passes and times 1–256 passes together using
a monotonic clock. The performance benchmark API schedules 2–30 independent
trials per case. Defaults are shown above. The per-child timeout defaults
to 10 seconds (positive, maximum 60). Startup, allocation, warmups and
checks are outside the kernel timer. The thermal sampler runs concurrently.

## Benchmark JSON v1

The CLI adds `command=benchmark` to the Python record. Both expose
`schema_version`, `status`, `reason`, `helper`, `protocol` (forge-bench-v1),
`scope` (helper_local), `evidence` (the verification record), `size`,
`passes`, `warmups`, `repetitions` and ordered `results`.

Each row has workload, variant, status, reason, parity and unit. For each
elapsed_ns sample the rate is passes times work per pass divided by
elapsed seconds. Work per pass is size real elements, size/2 complex
elements or 8*size copy bytes. `median_per_second` is the median rate,
`relative_stddev` the sample standard deviation of rates divided by
their mean and `speedup_vs_scalar` the median rate divided by the scalar
median for the same workload. `wall_seconds` sums outer trial durations.
`before` and `after` contain observer monotonic timestamps, allowed CPUs,
frequency policies in kHz and thermal snapshots. `peak_celsius` is the
sampled thermal maximum. Unknown data stays null. The affinity mask
describes eligibility, not residency. Frequency snapshots and thermal
samples can miss short events. Copy throughput can reflect cache reuse
and is not a measurement of DRAM bus traffic. Try several working sets.

## CMake-facing profile JSON v1

```sh
forge-platform cpu profile --profile portable --json
forge-platform cpu profile --profile native-local --cc clang --json
forge-platform cpu profile --profile runtime-dispatch \
  --cc aarch64-linux-gnu-gcc --target aarch64-linux-gnu --json
```

The Python API is `cpu.profile("runtime-dispatch", cc="aarch64-linux-gnu-gcc",
target="aarch64-linux-gnu")`. The optional target is an exact expected
-dumpmachine triple. It checks the chosen driver and never retargets it.
Explicit targets disable host execution evidence. Host metadata remains
separate even when the host and compiler ISA names match.

| Name | Build policy |
| --- | --- |
| portable | Default. Strict baseline at -O2, no optional ISA switches. |
| auto-vectorized | Strict -O3, partial if either FP32 or FP64 baseline loop lacks positive evidence. |
| runtime-dispatch | Portable fallback plus guarded, independently compiled target variants. |
| native-local | As above, filtered by matching local process ISA, width, endian, OS family and verified host features. Explicit targets are rejected. |
| diagnostic | Baseline with debug information and GCC or Clang vectorization diagnostics. |

The CLI adds `command=profile`. Consume only schema_version 1 and
language C. Validate the target triple and the embedded compiler facts
against the SDK toolchain, including its ABI and sysroot. The `host`
record describes the observer, and `host_execution` is only populated
for native-local. This evidence is insufficient to prove toolchain
link compatibility. No profile enables native tuning or fast math.

Use `baseline_options` as a list for target_compile_options with PRIVATE
visibility. Retain a portable implementation and baseline dispatcher.
For each `variants` row create a separate object target with that row's
complete `compile_options`. Disable interprocedural optimization across
the dispatch boundary. Do not append optional options to global flags.
Only positively compiled fixtures with matching generated instructions
are included. At runtime require every feature in `requires` and any
`minimum_isa` before calling the variant. All rows set `runtime_guard`
true. If a check is missing, use `fallback` (portable). ARM FP16 and
DotProd fixtures require the Armv8.2-A floor, so native-local omits them
when only individual capability bits are available. A cross-target plan
never assumes the build host will run a variant.

For both commands, exit 0 means available or partial. Check row reasons
and profile status before use. Exit 2 means invalid arguments, 3 means
unavailable and 4 means diagnostic failure. Partial or failed comparisons
retain independent successful rows. Profiles never execute benchmarks,
write build files or install dispatch rules.

### SDK consumption example

For CMake 3.19 or newer, the following illustrates the baseline step
after the SDK has checked that a trusted profile matches the toolchain.
The project supplies the path and the existing C target. Treat options
as separate arguments. Handle variant objects only where a runtime
dispatcher is available.

```cmake
file(READ "${FORGE_CPU_PROFILE}" plan)
string(JSON version GET "${plan}" schema_version)
string(JSON status GET "${plan}" status)
string(JSON language GET "${plan}" language)
if(NOT version EQUAL 1 OR NOT language STREQUAL "C" OR
   NOT status MATCHES "^(available|partial)$")
  message(FATAL_ERROR "Unsupported CPU build plan")
endif()
string(JSON count LENGTH "${plan}" baseline_options)
if(count GREATER 0)
  math(EXPR last "${count} - 1")
  foreach(index RANGE 0 ${last})
    string(JSON option GET "${plan}" baseline_options ${index})
    target_compile_options(forge_baseline PRIVATE "$<$<COMPILE_LANGUAGE:C>:${option}>")
  endforeach()
endif()
```
