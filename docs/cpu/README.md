# CPU discovery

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
Python never builds the helper. Other CPU commands and sampling never run it.

```python
from forge_platform import cpu

report = cpu.verify(timeout=5)
for feature in report.features or ():
    print(feature.name, feature.executable, feature.execution_source)
```

The version 1 `verify` object contains `architecture`, `hwcap`, `hwcap2`,
`features`, `status`, `reason` and `registers` alongside the common envelope.
Each ExecutionFeature extends the discovery fields with `execution_source`.
True indicates supported execution under the observed ABI and OS state,
false indicates a missing prerequisite, and null means insufficient evidence.
Compiler support, library use and workload qualification remain unknown.

- On Linux x86-64, the helper reads CPUID leaf 1 (ecx1, edx1), leaf 7
  subleaf 0 (ebx7, ecx7, edx7) and subleaf 1 (eax71). Unsupported leaves
  yield zero. It reads XCR0 only with both XSAVE and OSXSAVE. The parent
  validates a fixed-width forge-x86-64-v1 record before using any field.
  The registers object includes these integers and nullable xcr0.
  CPUID fills missing detection evidence. Linux x86-64 preserves XMM
  state for SSE. AVX, AVX2 and FMA require their individual bits, AVX
  and XCR0 mask 0x06. AVX-512 subsets also require AVX512F and mask
  0xe6. Execution sources are CPUID and CPUID+XGETBV.
  This is a helper observation without affinity changes. It cannot
  guarantee identical capabilities across heterogeneous cores or after
  migration. It does not run SIMD workloads.
- On Linux ARM and Android/Termux ARM, no helper is required. Kernel
  AT_HWCAP and AT_HWCAP2 describe process-usable extensions. AArch64
  FMA follows FP (AT_HWCAP+architecture). ARM32 uses its separate VFP,
  VFPv4 and NEON definitions. Unmapped extensions and cpuinfo-only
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
