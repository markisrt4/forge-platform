# CPU comparisons and SDK build profiles

FP-C07 measures the local execution environment. FP-C08 describes a C
compiler target. The observer retains its affinity. Only benchmark children accept an
explicit CPU restriction. Thread counts and governors remain unchanged. A measurement does not select a deployment policy.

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

## Controlling a comparison

Rebuild the native helper before using the new options. The default remains
one vector size, grouped repetitions, inherited affinity and no cooldown.
The text view prints one row per implementation with its median, coefficient
of variation, scalar ratio or skip reason. Use `--json` for full version 1
records. This example selects the first CPU allowed to the calling thread.

```sh
make -C native forge-cpu-benchmark forge-cpu-probe CXX=clang++
allowed=$(python -c 'import os; print(min(os.sched_getaffinity(0)))')
forge-platform cpu benchmark --helper ./native/forge-cpu-benchmark \
  --probe ./native/forge-cpu-probe --cpu "$allowed" --interleaved \
  --sizes 4096 65536 262144 --matrix-sizes 24 64 128 \
  --extended --openblas --cooldown-celsius 70 --cooldown-seconds 30
```

With installed helpers the Python equivalent is

```python
import os
from forge_platform import cpu

report = cpu.benchmark(
    cpu=min(os.sched_getaffinity(0)), interleaved=True,
    sizes=(4096, 65536, 262144), matrix_sizes=(24, 64, 128),
    extended=True, openblas=True, cooldown_celsius=70, cooldown_seconds=30,
)
```

- `--cpu` accepts one logical index in 0..1023. Each native or NumPy child
  checks its inherited mask, narrows its calling thread before loading optional
  libraries and verifies the singleton mask around timing. A rejected pin
  skips only the affected trial. A successful frame must echo `cpu=N`.
  The observer and verification helper retain their own affinity.
  `requested_cpu` describes intent and `child_cpu` records confirmed placement.
  Neither field establishes the residency of library-created threads.
- `--interleaved` rotates the starting implementation by one each repetition
  within a workload and size. For A, B, C the first two rounds are ABC and BCA.
- In both scheduling modes, after cooldown and before each launch, the
  observer rereads the sysfs online
  mask and its effective affinity. A pinned trial skips an offline CPU
  (`cpu_offline`), a CPU outside the allowed mask (`cpu_not_allowed`), or
  unknown effective affinity (`affinity_unavailable`). If sysfs is restricted,
  effective affinity and child checks still apply. Unpinned trials skip known
  disjoint masks (`no_online_allowed_cpu`). A child-side rejection during
  a race reports `affinity_unavailable`. No substitute CPU is selected.
  Later turns recheck placement even after a rejection. Other failures
  retain their existing stop rules. `trial_order` records launched attempts
  by zero-based schedule index. The additive JSON v1 `affinity_failures`
  array records each rejected index, reason, online and effective masks and
  whether the child started. Completed rows keep their rates. Interrupted
  rows retain checked samples and report partial status when any succeeded,
  with no aggregate or speedup. A row with no samples remains unavailable.
  A case's before/after context can span other cases, while its wall time sums only its own trials.
- `--cooldown-celsius` checks the maximum visible thermal reading before
  each trial. Choose a threshold appropriate for the visible sensors.
  `--cooldown-seconds` bounds cumulative polling and waiting across the run
  (default 30, range 0..300). The observer polls at most every half second
  while hot. Zero permits an immediate check. Missing readings or continued
  heat skip the case with `temperature_unavailable` or `cooldown_exhausted`.
  Later cool cases remain eligible. `cooldown_used_seconds` records budget
  consumed outside timed work. No thermal, frequency or scheduler policy changes.
- `--sizes` and `--matrix-sizes` each accept 1..16 distinct multiples of eight
  in input order. They replace their corresponding singular argument.
  Matrix sweeps enable matrix controls independently. The sweeps run separately,
  and the transition control runs once per extended AArch64 comparison.
  Top-level `size` and `matrix_size` retain the first point. Use each row's
  `size` when grouping results. Speedups always use a matching scalar point.
- `--memcpy` (also in `--extended`) adds an indirect native libc memcpy
  call per pass. All copy rows count both input and output bytes.
  `working_set_bytes` counts logical timed arrays. For size N it is 8N for
  copies, 12N for real and interleaved complex FP32, 6N for Q15 and 12N² for
  square FP32 matrices. It excludes scratch, validation and library storage.
  `units_per_pass` gives the numerator before multiplication by timed passes.
  `median_flops_per_second` counts two operations per real element, six per
  complex pair and 2N³ per matrix multiply. Fixed-point, copy and transition
  cases have no floating-point rate.
- For `--openblas`, `thread_environment` lists inherited OPENBLAS_NUM_THREADS,
  GOTO_NUM_THREADS and OMP_NUM_THREADS pairs when present. The native child
  queries `openblas_get_num_threads` after timing. Each `openblas_threads`
  entry records the configured count for a successful trial or null if the
  getter is unavailable. A configured count can exceed the number of active
  workers. Mixed observations suppress aggregate rates with
  `openblas_threads_changed`. No thread setting is changed.

## Measurement protocol

The observer obtains execution evidence once. Explicit SIMD and fused
objects require advertised features and confirmed execution support.
On x86 both common process flags and helper-local CPUID/XGETBV support
must agree. The timed child rechecks AVX state and AVX2 or FMA through
compiler CPU support builtins. ARM rechecks its own Linux HWCAP bits.
Each trial runs in a fresh bounded subprocess. An unpinned child can migrate.
An observation cannot certify other CPUs or remove the need for runtime
checks. No new optimized instructions are injected into existing programs.

| Workload | Implementations | Work unit |
| --- | --- | --- |
| real | scalar, auto, NEON or AVX2 target, fused, optional NumPy | one FP32 x*y+x |
| complex | scalar, auto, NEON or AVX2 target, optional NumPy | one interleaved complex FP32 multiply |
| memory | scalar, auto, optional libc memcpy and NumPy | logical bytes read plus written by a copy |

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

## Extended diagnostics (FP-C16)

Rebuild **both** helpers before opting in. On Termux, from the repository root
with the current package on the Python path, use the following sequence.

```sh
make -C native forge-cpu-probe forge-cpu-benchmark CXX=clang++
forge-platform cpu compiler --extended --cc clang --json
forge-platform cpu verify --json
forge-platform cpu probe --extended --probe ./native/forge-cpu-probe --json
forge-platform cpu benchmark --extended --openblas --matrix-size 64 \
  --helper ./native/forge-cpu-benchmark --probe ./native/forge-cpu-probe --json
```

The Python equivalents use `cpu.compiler("clang", extended=True)`,
`cpu.verify()`, `cpu.probe(extended=True)` and
`cpu.benchmark(extended=True, openblas=True, matrix_size=64)` with installed
helpers. Extended compiler rows use separate ACLE fixtures. Inspect
`instruction` for FCMLA, SVE FADD, SQRDMULH or FMOPA. An assembler may support
the native objects even when the C compiler lacks an ACLE header. These
diagnostics do not change SDK profile flags or qualify an application.

On live AArch64, `verify().vector_lengths` gives the calling Linux
`thread_id`, `sve_bytes` and streaming `sme_bytes` from PR_SVE_GET_VL and
PR_SME_GET_VL. No lengths are set. Restricted or missing observations yield
null. Fixtures never query the live thread. Each scalable child independently
checks its own masks and GET_VL before dispatch. Its `vector_bytes` can differ
from the observer after exec. The extended wire frames append ` vl=N` only
for scalable successes. The observer rejects inconsistent lengths across
repetitions of a case. Separate cases may observe different lengths.

| Workload | Explicit operation | Reference and units |
| --- | --- | --- |
| complex | FCMA with rotations 0 and 90 | Interleaved FP32 product, complex pairs/s |
| real | Predicated SVE multiply and add | FP32 x*y+x, elements/s |
| fixed | SVE2 SQRDMULH | Signed Q15, size elements/pass, elements/s |
| matrix | SME FMOPA into ZA | Row-major A transposed times B, 2N³ FLOP/pass |
| transition | SME SMSTART and SMSTOP | 1024 round trips/pass, calls/s |

FP32 inputs use exact quarters. Matrix parity uses a separate double
dot product for every output. The Q15 reference floors (a*b+16384)/32768
and saturates the positive extreme, including −32768 times −32768.
Both checks run after warmup and timed passes. Scalar and auto controls
also run on supported non-AArch64 targets. The optional `matrix_size`
is the order N, 8 through 256 in steps of eight, default 64. Try 24 and
a vector size of 264 to exercise tails on wider implementations.

SME matrix dispatch requires both SME and HWCAP2_SME_F32F32 (bit 29).
The transition test requires only SME and a readable streaming length.
It reports `median_ns_per_call` including loop, call and register preservation
costs. Compare with the scalar empty-call row. Parity and speedup are null
for these non-arithmetic controls. The matrix timing includes one transition
pair per multiply. The private ZA routines assume a fresh non-streaming
helper without live ZA state and must stay inside that boundary.

`--openblas` enables the matrix controls independently and dynamically
loads libopenblas.so.0 or libopenblas.so in a separate child. It requires
openblas_get_config and standard 32-bit-integer cblas_sgemm. Missing or
ILP64 builds leave the row unavailable. Threading and internal dispatch
remain library defaults, so the comparison can include multiple threads.
No OpenBLAS headers or package are required. Missing optional assembler
support produces a build warning and leaves the corresponding weak entry
unavailable. Successful independent rows survive a skip or failed parity
check. All additions are optional fields or rows within JSON version 1.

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
