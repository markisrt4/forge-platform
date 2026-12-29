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

Pass `proc=Path(...)` to identity, topology and capability discovery, and
`sys=Path(...)` to topology and cache discovery. Defaults are /proc and /sys.
Identity and capabilities accept `machine=` for fixtures. For capabilities
supply the process ABI. For example, synthetic ARM64 masks can be provided
with `cpu.capabilities(machine="aarch64", reader={16: 3, 26: 0}.get)`.
A reader receives an auxiliary vector tag and returns an integer or None.
Use a fixture proc root too to isolate supplemental evidence.

## JSON version 1

Each successful query returns an object with integer `schema_version` 1,
`command` equal to the subcommand and the following record fields at top
level. Keys are sorted. Tuples become arrays, CPU masks contain ascending
logical IDs and unavailable values become null. Missing evidence is a
successful observation. Lightweight topology retains empty arrays for
unobserved cores and policies for compatibility.

- **detect** returns `architecture` and `processors` in logical CPU order.
  Each row has `cpu`, `vendor`, `model`, `microarchitecture` and raw ARM
  strings `implementer`, `architecture`, `variant`, `part`, `revision`.
  Arm implementer 0x41 with parts 0xd08 and 0xd0b identifies Cortex-A72
  and Cortex-A76 respectively. Unknown pairs retain their identifiers.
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
  about sharing. Incomplete evidence can leave duplicate observations.
- **capabilities** returns process `architecture`, raw ARM `hwcap` and
  `hwcap2` integers and `features` sorted by `name`. Each feature includes
  `source` and five independent nullable booleans.

## Reading feature evidence

`detected` means advertised by the OS or implied by architecture.
`true` records positive evidence. `false` means the relevant process mask
was available and the bit was clear. This describes the process view,
which can differ from physical silicon. A missing mask or absent cpuinfo
token alone leaves support unknown (null).

ARM reads native-word pairs from /proc/self/auxv. Sources `AT_HWCAP`
and `AT_HWCAP2` take precedence independently. AArch64 uses `asimd` for
NEON, `fp16` for vector arithmetic and `fp16_scalar` for scalar arithmetic.
AArch64 `fma` follows FP with source `architecture`. ARM32 uses its own
VFP, NEON and VFPv4 bits. Unmapped extensions stay unknown. A missing
mask permits positive `cpuinfo` evidence from common Features tokens.
On x86, common flags supply `cpuinfo` evidence, including pni for SSE3
and individual AVX-512 subsets. Missing records can limit that view.

`compilable` requires toolchain evidence, `executable` requires instruction
and OS state evidence, `utilized` requires observed workload use and
`qualified` requires independent acceptance evidence. All four remain
null. An AVX flag alone cannot authorize dispatch. FP-C04 can add native
CPUID and XGETBV checks for the required register state.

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
