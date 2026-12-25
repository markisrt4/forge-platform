# Graphics capability contract (draft v1)

`forge-platform graphics detect --json` emits a JSON object with schema_version=1, system, devices, display, tools, acceleration, apis and qualification.

Device identifiers are inventory evidence only. read_write_access is an OS permission check, not proof that a context can be created. Missing identifiers are null. Missing tools are null. An empty device list does not establish absence of a GPU.

API and acceleration status remain unverified until context probes exist. Qualification remains not_tested. Future measured results will distinguish available, unavailable, unsupported, failed and unverified. Consumers must not treat unknown fields or unverified states as successful qualification.

The contract is provisional until FP-G08 acceptance. No consumer migration yet.
