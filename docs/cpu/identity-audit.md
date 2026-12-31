# CPU-ID01a reuse audit

Branch release/0.4.2 was absent at inspection and starts at origin/main
4f333ff. Repository searches for fingerprint, digest, canonicalization and
SHA-256 found no CPU deployment key. Graphics snapshot.py binds a hash to
changing environment and tool metadata for profiles and qualification.
Release and deployment checksums verify artifacts. Neither fits hardware
matching. Use a versioned canonical string without a new hash dependency.

Extend inventory.py (keep model display text), layout.py's CpuTopology
and CpuCore records and kernel readers. Mirror their procfs and sysfs roots
in the existing C++17 CPU target. Keep native/cpu.cpp eligibility independent.
Reuse tests/cpu/test_inventory.py and the SDK consumer in both install stages.

libMathForge release/0.4.0 at 37800f2, docs/dispatch-policy.md and
src/statistics/scan_policy.hpp require exact deployment equality.
Pass an empty deployment for incomplete evidence. Keep backing storage
alive for string_view. Compiler, version, profile, Highway, workload,
evidence, preference selection and fresh execution checks remain separate.
