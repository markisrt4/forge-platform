# Shared performance infrastructure

## Scope and ownership

`forge-platform` owns read-only resource discovery, measurement, counter sampling,
benchmark primitives and platform-neutral contracts. Forge CI owns worker allocation,
resource-aware concurrency, execution and release policy, telemetry presentation, and
standalone fallback when this optional dependency is not installed. No adapter-specific
policy belongs in this subsystem. Graphics discovery and Renegade deployment remain
separate; no changes to drivers, kernel, thermal policy, services or system configuration
are required.

Development starts on `feature/performance-infrastructure` independently of the graphics
branch. Initial Linux/Termux support uses Python's standard library and procfs/sysfs.
Other platform backends can implement the same `PerformanceBackend` protocol. This initial
increment does not depend on the unreleased graphics package and CLI scaffold; register
`performance` under the shared `forge-platform` CLI when the common runtime lands.

## Initial API and CLI

```python
from forge_platform.performance import LinuxPerformanceBackend, difference

backend = LinuxPerformanceBackend()
before = backend.snapshot()
# Run or observe a workload, then capture again.
after = backend.snapshot()
metrics = difference(before, after)
```

Run directly from the independent branch without a package install:

```sh
PYTHONPATH=src python -m forge_platform.performance snapshot --json
PYTHONPATH=src python -m forge_platform.performance sample --interval 1 --json
PYTHONPATH=src python -m forge_platform.performance sample --pid $$ --interval 1 --json
PYTHONPATH=src python -m unittest discover -s tests/performance -v
```

Snapshots are immutable typed records with schema version 1, backend identity,
monotonic collection timestamp and collection duration. The standalone CLI returns
JSON for automation. Sections report `available`, `partial` or `unavailable`;
unreadable metrics are `null`, never fabricated zero values. Thermal sensor lists
may be empty when there are no readable sensors. CPU ticks and
memory counters remain host-level. Affinity
reflects the measuring process; PID metrics describe one process, not its descendants.

| Measurement | Source | Units and semantics |
| --- | --- | --- |
| CPU logical count / affinity | Python OS APIs | CPU counts; affinity may be unavailable |
| CPU busy percent | `/proc/stat` deltas | 0–100%; iowait included in idle; guest counters not double-counted |
| Memory and swap | `/proc/meminfo` | Bytes; available memory uses MemAvailable; no guessed fallback |
| Temperatures | `/sys/class/thermal/thermal_zone*` | Degrees Celsius, with kernel sensor name when available |
| Process CPU time | `/proc/PID/stat` | Seconds; 100% of one logical CPU in a delta; may exceed 100% |
| Process memory | `/proc/PID/stat`, `/proc/PID/status` | RSS and peak RSS in bytes |
| Process identity, threads | `/proc/PID/stat` | Start ticks and thread count |

Compare only snapshots from the same host, boot and backend. The process delta
requires matching PID and start time; negative/reset counters and missing values
produce unavailable rates. Time is measured with a monotonic clock rather than an
adjustable wall clock. No subprocess is launched for each sample. No privileged
access is required; restricted Android procfs or sysfs metrics can be unavailable.

## Next increments

- Validate on Linux x86-64/ARM64, Android/Termux and representative SBCs; quantify
  measurement overhead and report restricted metrics faithfully.
- Add process-tree monitoring, repeated
  sampling with bounded retention and peak/aggregate reporting.
- Add benchmark contracts and storage, GPU and power measurements as optional
  platform capabilities; avoid binding core interfaces to any graphics backend.
- Integrate the shared package and CLI, deterministic quality gates and Forge CI
  0.12.6 optional adapter. Forge CI remains functional without `forge-platform`.

## Linux discovery and sampling cost

The default snapshot selects all categories. For frequent samples use
`backend.snapshot(categories=("cpu", "process"))` or repeat
`--category cpu --category process` on either CLI command. Both endpoints of a
sample use the same selection. Omitted collectors perform no reads. The
`categories` tuple records the selection. Original sections retain their
shape with an unavailable status and "Not sampled" reason when omitted.
New sections use null or empty tuples. These additions keep schema 1 and
the original backend protocol and positional constructors.

- `cpu` reads ticks and observer affinity, falling back to Cpus_allowed_list
  when the scheduler API is unavailable. `topology` separately reads possible,
  present and online IDs, per-CPU package, cluster, core and kernel capacity,
  and shared cpufreq policies with scaling frequencies in kHz and governor.
- `cgroup` joins /proc/self/cgroup to /proc/self/mountinfo per controller.
  Legacy controllers take precedence in hybrid mode. Discovery walks from
  membership to the visible mount root, intersecting CPU sets and taking
  the smallest finite quota/period ratio and byte ceilings. Current usage
  belongs to the leaf. v1 memsw combines RAM and swap, whereas v2 swap is
  independent. Null ceilings mean no finite bound was observed. Hidden
  ancestors, denied files and unlimited settings can all produce this result.
  Sibling usage can reduce available resources further.
- Snapshot `cpu.effective_cpus` bounds logical count by the intersection of
  observed affinity, online and cpuset IDs and by fractional quota. Include
  cpu, topology and cgroup together for the fullest estimate. This describes
  the observer even when --pid selects another process. It does not predict
  throughput or account for heterogeneous core performance.
- `load` reports host 1, 5 and 15 minute averages. `psi` retains readable
  some/full rows for CPU, memory and I/O from /proc/pressure, with percentages
  over 10, 60 and 300 seconds and cumulative microseconds. Android access
  restrictions can leave individual rows or whole sources absent.
- `thermal` preserves integer readings with zone, label and classification.
  The isolated Qualcomm classifier excludes -273000, BCL telemetry and
  hardware trip channels from sensors, maximum and arithmetic mean. Zero
  remains valid. Unrecognized labels use standard millidegree semantics.
