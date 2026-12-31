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
ci/forge quality --profile full --display advanced
```

Snapshots are immutable typed records with schema version 1, backend identity,
monotonic collection timestamp and collection duration. The standalone CLI returns
JSON for automation. Sections report `available`, `partial` or `unavailable`;
unreadable metrics are `null`, never fabricated zero values. Thermal sensor lists
may be empty when there are no readable sensors. CPU ticks and
memory counters remain host-level. Affinity
reflects the measuring process; PID metrics describe one process; select tree explicitly for descendants.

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
- Add storage, GPU and power measurements as optional
  platform capabilities; avoid binding core interfaces to any graphics backend.
- Integrate the shared CLI and optional Forge DevCore adapter. Forge CI remains functional without `forge-platform`.

## Linux discovery and sampling cost

The default snapshot selects the original CATEGORIES. Tree discovery is opt-in. For frequent samples use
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

## FP-P06 · Visible process trees

Select `tree` explicitly, use `ALL_CATEGORIES`, or call
`backend.process_tree(pid)`. The backend scans numeric procfs entries for
parent links and reads full counters only for the root and reachable children.
Parent links and start ticks are checked again around the reads. Collection
is non-atomic. Permission failures, disappearing entries and missing counters
can produce partial results. Completely hidden processes cannot be detected.

Tree totals sum known member values independently. Missing contributions
make the tree partial and an entirely missing metric remains null.
**Summed RSS can count the same shared physical pages multiple times.**
Summed VmHWM also combines peaks reached at different times. The monitor's
tree RSS peak instead tracks the largest simultaneous sampled sum. None of
these values measures unique physical memory.

Tree deltas require the same root PID and start ticks. Each CPU or storage
I/O increment uses only matching members with nondecreasing counters.
Appeared and disappeared counts describe visibility changes, including PID
reuse. Exited children have no final observed increment. Kernel /proc/PID/io
accounting can include waited-for children. Treat partial rates as observations
of comparable counters only. A full CPU corresponds to 100 percent.

## FP-P07 · Periodic observation

```python
from forge_platform.performance import LinuxPerformanceBackend, SamplingConfig, sample_periodically

backend = LinuxPerformanceBackend()
report = sample_periodically(
    lambda: backend.snapshot(categories=("cpu", "process", "tree")),
    SamplingConfig(interval_seconds=0.25, count=20, history_limit=4),
)
```

The first capture is immediate. Absolute monotonic deadlines skip missed
slots after overruns. Pass a threading.Event as `cancel` to interrupt waits
or stop before the next capture. A count of None requires a cancellation
source. Capture itself runs to completion. A zero history limit retains only
summaries. Peaks and utilization cover all samples, including evicted ones.
Each CPU mean weights valid intervals by actual elapsed seconds and exposes
its own denominator. Partial tree intervals are counted separately. Missing
rates do not contribute elapsed time. Use the same categories for every capture.

## FP-P08 · Workload measurement

```python
from forge_platform.performance import BenchmarkConfig, benchmark

config = BenchmarkConfig(warmups=1, repetitions=3, units_per_run=1000)
report = benchmark(lambda: sum(range(1000)), config, name="sum-1000")
```

Pass a sequence of argv strings to measure a subprocess without a shell.
The caller supplies the workload, units, timing and repetition counts.
No worker allocation, tuning, retries or performance thresholds are applied.
Warmups are excluded. Callable exceptions, launch failures and failed
subprocess warmups propagate. Measured nonzero exits retain their code and
suppress trial and combined throughput. Overall throughput divides total work
by summed measured seconds. Zero elapsed time leaves the rate unavailable.

Callable timing surrounds invocation. Resources cover the interpreter,
including observer overhead and any other descendants when tree is enabled.
Subprocess timing includes launch through wait. Standard output is discarded
to protect JSON and stderr is inherited. A background observer targets the
child PID. Short runs can yield no samples and polling can miss transient
peaks. Resource summaries retain no snapshot history. Environment metadata
records OS, release, architecture, Python, observer capacity, memory limit
and clock resolution once per benchmark, independent of trial categories.
Use a descriptive name and retain workload inputs and revision externally.
Reports omit full argv and environment variables to avoid exposing secrets.

All CLI envelopes include schema_version 1. Existing snapshot and sample
keys remain available. Monitor returns a sampling report and benchmark
returns configuration, environment, measured trials and totals.

```sh
PYTHONPATH=src python -m forge_platform.performance sample --category tree --pid $$ --json
PYTHONPATH=src python -m forge_platform.performance monitor --count 20 --history 4 --interval 0.25 --category process --category tree --json
PYTHONPATH=src python -m forge_platform.performance benchmark --warmups 1 --repetitions 3 --units 1000 --json -- python -c 'sum(range(1000))'
```

### Resource bounds and peaks

Use `python -m forge_platform.performance capacity --json` or call
`resource_bounds(LinuxPerformanceBackend().snapshot())` from
`forge_platform.performance`. CPU capacity includes fractional quotas.
Physical cores use visible thread-sibling masks when available, falling back to package/cluster/core identifiers. Available bytes reflect host
availability and the tightest observed ancestor headroom, including shared
cgroup usage. Missing measurements are null.

For a running process use `monitor --pid PID --category tree --category cpu
--category memory --category cgroup --category thermal --count 30 --history 0`.
Add load and psi categories for load and pressure peaks. Monitor and benchmark
reports retain extrema even with no history. Tree RSS can count shared pages
multiple times. Short-lived descendants can escape sampling.

## FP-P09 · Comparative benchmark primitives

The shared `performance.scheduling.schedule_trials` function preserves case
identifiers and supports sequential or rotating interleaved trial order.
The CPU comparison implementation reuses this scheduler.

`performance.conditions.capture_context` captures a monotonic timestamp,
observer affinity, frequency policies and thermal evidence at trial boundaries.
Missing topology yields an empty policy tuple. Observer affinity is not proof
of child placement. Frequency observations do not by themselves establish
throttling or invalidate a trial.

`performance.conditions.Cooldown` maintains one elapsed monotonic wait budget
across cases and sizes. A disabled threshold performs no sampling. An observed
temperature at or below the threshold permits execution even with no remaining
wait budget. Missing or nonfinite temperatures return `temperature_unavailable`;
a hot observation with no remaining budget returns `cooldown_exhausted`.
Polling waits at most half a second or the remaining budget, whichever is less.
Sampling time also consumes the budget. Optional clock and sleep functions
support deterministic tests. No governor, affinity or thermal policy is changed.

### External comparative workloads

```python
from forge_platform.performance import BenchmarkConfig
from forge_platform.performance.adapters import WorkloadAdapter
from forge_platform.performance.comparative import compare_workloads

values = tuple(range(4096))
expected = 8386560
config = BenchmarkConfig(warmups=1, units_per_run=len(values),
                         categories=("process", "thermal"))
adapters = (
    WorkloadAdapter("sum", "builtin", "items", config,
                    lambda: sum(values), lambda: sum(values) == expected),
    WorkloadAdapter("sum", "generator", "items", config,
                    lambda: sum(x for x in values),
                    lambda: sum(x for x in values) == expected),
)
report = compare_workloads(adapters, repetitions=5, max_retries=2)
```

The caller owns workload preparation, cleanup, equivalent work units and
numerical checks. Checks run before measurement, not after; callers must
provide any additional post-execution validation their workload requires.
Each scheduled attempt uses one measured repetition and the configured
warmups. Variants must share workload identity, units, configuration,
execution form and requested CPU. The adapter does not pin any thread.
A requested CPU requires a caller-supplied confirmation callback reporting
placement for that attempt, not a cached observation. Boundary affinity
does not establish continuous residency.

Comparative report schema 2 retains ordered accepted and rejected attempts.
Only rows with a null reason are accepted. The first accepted observer
affinity becomes the comparison reference. Optional replacement attempts
are appended to the schedule for transient affinity and online-mask
rejections, within one shared max_retries budget (default zero).
Numerical mismatches, execution failures and unconfirmed placement are
not retried. Cooldown rejections are not retried; their false parity field
means no successful check was recorded, not a demonstrated mismatch.
Complete means every variant has the requested accepted sample count.
Consumers must not calculate qualified speedups from incomplete reports.
The report does not calculate aggregate rates. Unexpected callback
exceptions and failed subprocess warmups can propagate to the caller.
The existing CPU benchmark JSON v1 and its recovery semantics are unchanged.

## Installation and adapter contract

Install the package with `python -m pip install .` using Python 3.10 or later.
The runtime has no third-party Python dependencies. Linux and Android/Termux
are the implemented measurement platforms. Other platforms are not certified.

```python
from dataclasses import asdict
import json
from forge_platform.performance import LinuxPerformanceBackend, resource_bounds

backend = LinuxPerformanceBackend()
snapshot = backend.snapshot(categories=("cpu", "topology", "memory", "cgroup"))
bounds = resource_bounds(snapshot)
print(json.dumps(asdict(bounds)))
```

Schema version 1 permits additive fields; readers should tolerate unknown keys.
Unavailable values must not be interpreted as zero. Resource bounds are estimates
from visible counters, not reservations or scheduling recommendations. Snapshot
timestamps mark collection start; individual counters are not sampled atomically.
Short intervals can amplify kernel tick quantization and collection timing noise.

## Development qualification

Use Python 3.11 or later for Forge CI tooling. From the repository root:

```sh
bash scripts/install_forge_ci.sh
ci/forge quality --profile full --display advanced
```

The installer pins the qualified Forge CI 0.12.12 release. Local quality
runs enable automatic corrections; hosted checks are read-only. Deployment files
are outside the managed runtime scope.
