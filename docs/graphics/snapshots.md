# Explicit capability snapshots (v1)

Capture once with forge-platform graphics snapshot --json and redirect to a caller-owned temporary file. Reuse with forge-platform graphics profile --snapshot PATH --json or graphics status --snapshot PATH --json. No implicit cache or background service. Without a snapshot, commands collect fresh evidence.

The snapshot contains inventory, verification, capture time and SHA-256 environment fingerprint. Loading checks the version, kind, five-minute freshness, current inventory, selected graphics environment variables and diagnostic executable metadata. The fingerprint is a best-effort invalidation mechanism, not a security signature or complete driver/library identity. Use only trusted locally captured files. Device hotplug, library changes and context selection may require recapture. Consumers still verify their own context. Input size is limited to 4 MiB.

The loader validates the envelope, inventory and verification schema versions,
required fields, scalar types, status values and nested records. Timestamps
are Unix seconds. Future and expired captures are rejected. Missing optional
utility observations remain absent. Additive report fields survive loading.
The stored inventory must match current discovery. A rejected file never
triggers an automatic retry or probe. Recapture explicitly when appropriate.

Keep [native qualification](qualification.md) files separate. A version-one
snapshot needs no new fields. The native wrapper now records its own
`captured_at` and `fingerprint`. Older unbound qualifications remain readable
but cannot be reused for [selection](profiles.md). Loading a snapshot does
not run native qualification or install packages. After provisioning, capture
fresh evidence because utility paths or metadata may have changed.
