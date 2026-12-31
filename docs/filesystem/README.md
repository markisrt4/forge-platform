# Filesystem infrastructure

Shared Python filesystem services for Linux and Android/Termux, without
mandatory third-party runtime dependencies or compiled extensions.

## Discovery and verification

```sh
forge-platform filesystem detect --path "${TMPDIR:-/tmp}" --json
forge-platform filesystem capabilities --path "${TMPDIR:-/tmp}" --json
forge-platform filesystem verify --path "${TMPDIR:-/tmp}" --json
```

All commands accept an existing directory and default to the current working
directory. Detect and capabilities are passive and currently return equivalent
inventory and runtime evidence. Verify creates isolated temporary directories
beneath the selected path and exercises operations there.

Schema version 1 separates runtime API availability from active probe evidence.
Records identify operation, source, status, mechanism, reason, errno and detail.
Mount discovery uses Linux mountinfo and device identity; storage capacity uses
statvfs. Missing mount or capacity information is represented by null.
Evidence applies to the tested path and process, not every mount or user.

Verification returns exit 0 for available or partial results, 4 when no probe
succeeds, and 2 for invalid CLI input. Consumers must inspect the individual
operations they require rather than treating exit 0 as universal support.

## Python operations

| Module | API | Contract |
| --- | --- | --- |
| temporary | private_directory, destination_stage | Private staging and identity-aware cleanup |
| writes | exclusive_create | Refuse existing entries; partial content may remain on write failure |
| writes | atomic_write | Stage beside destination and replace atomically |
| publication | publish_no_replace | Native renameat2 with RENAME_NOREPLACE; no unsafe fallback |
| copying | independent_copy | Independent file content, staged no-replace publication |
| copying | link_or_copy | Copy fallback only with explicit authorization; return actual method |
| locking | advisory_lock | Bounded shared or exclusive POSIX advisory lock on an existing entry |

Import these functions from their respective forge_platform.filesystem modules.
Use trusted source files and parent directories. The operations are not a
sandbox for hostile concurrent path manipulation. Locks require cooperating
processes and stable entry identity. Independent copies do not preserve inode
identity or guarantee metadata preservation. Native publication requires
same-filesystem staging and an available renameat2 implementation.

Atomic visibility is distinct from crash durability. The write APIs offer
optional synchronization; an error after publication does not imply rollback.
Exclusive creation is not atomic publication of complete content. Callers own
content validation, application-level transactions and fallback policy.

## Qualification

Both Termux and Debian passed all 15 quality gates and 385 tests at
revision 4dbafdbaea95a58f8e452cb19d9757e218512b52, with no warnings,
failures or skips. Debian 13.8 (trixie), x86_64, Python 3.13.5, ext4
private temporary storage, passed all ten active operation probes, including
Python hard links and native no-replace publication. The Debian wheel built
and installed successfully in an isolated environment outside the checkout;
all ten installed CLI probes passed. Termux tests took 2.90 seconds and
Debian tests took 5.25 seconds at this revision.

Termux evidence at revision 0d958197899d0d5223ffe7a1b9acb9bad4f0874a:
Android AArch64, kernel 6.12.69, Python 3.14.10, private F2FS temporary storage.
All 15 quality gates and 385 tests passed without warnings or skips.
The source distribution and wheel built successfully; isolated wheel
installation and CLI verification also succeeded.

| Operation | Termux result |
| --- | --- |
| Hard link | Python API absent; native libc link denied (EACCES, errno 13) |
| Symbolic link | Available |
| Exclusive creation | Available |
| Atomic replacement | Available |
| Atomic no-replace publication | Available |
| Independent copying | Available |
| Case sensitivity | Available |
| File locking | Available |
| Directory locking | Available |
| Permission control | Available |

The expected aggregate result is partial. Native link denial does not establish
that F2FS itself lacks hard-link support. No Android security bypass is used.
Permission verification checks mode readback, not all access-control rules.
The replacement probe observes successful replacement, not crash durability.
Cross-process contention and termination recovery are covered by regression tests.

Debian provides the initial conventional Linux qualification evidence.
Ubuntu-specific, Raspberry Pi and other SBC qualification, non-POSIX backends,
advanced materialization and consumer migrations are deferred.

## Consumer boundaries

Forge-platform owns filesystem evidence and reusable operation mechanisms.
Consumers own artifact integrity, authorization, retention and transaction policy.
Forge CI must retain independently bootstrappable filesystem mechanisms until
a compatible integration is explicitly designed and qualified.
