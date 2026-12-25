# Explicit capability snapshots (draft v1)

Capture once with forge-platform graphics snapshot --json and redirect to a caller-owned temporary file. Reuse with forge-platform graphics profile --snapshot PATH --json or graphics status --snapshot PATH --json. No implicit cache or background service. Without a snapshot, commands collect fresh evidence.

The snapshot contains inventory, verification, capture time and SHA-256 environment fingerprint. Loading checks the version, kind, five-minute freshness, current inventory, selected graphics environment variables and diagnostic executable metadata. The fingerprint is a best-effort invalidation mechanism, not a security signature or complete driver/library identity. Use only trusted locally captured files. Device hotplug, library changes and context selection may require recapture. Consumers still verify their own context. Input size is limited to 4 MiB; nested schema validation is provisional.
