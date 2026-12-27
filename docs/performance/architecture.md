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
may be empty when there are no readable sensors. These are host-level CPU and
memory counters, not cgroup quota or effective memory-limit reports. Affinity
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
- Add effective CPU quotas/cgroup memory limits, process-tree monitoring, repeated
  sampling with bounded retention and peak/aggregate reporting.
- Add benchmark contracts and storage, GPU and power measurements as optional
  platform capabilities; avoid binding core interfaces to any graphics backend.
- Integrate the shared package and CLI, deterministic quality gates and Forge CI
  0.12.6 optional adapter. Forge CI remains functional without `forge-platform`.
