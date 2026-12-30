# Product release infrastructure

The product contract targets Forge CI 0.12.10 independent releases.
Keep the release branch until certification is complete and explicitly
review retirement separately.

The contract is a declaration, not publication authorization. Before
integration, implement and qualify every declared workflow, register
dispatchable workflows on main, and enroll the product in a hosted
ecosystem profile. Use forge-release contract and preflight to inspect
the exact candidate. Do not publish until all required gates pass.

The distribution consists of a Python wheel, Python source distribution,
and native SDK source archive. Publication must include SHA256SUMS and
forge-provenance.json plus the correlated Actions provenance artifact.
Certification must download the published bytes and verify their identity
before installing and testing them. Recovery must not blindly retry a
publication with uncertain side effects.

This contract is intentionally not executable until the workflow
implementation is complete. No existing release is affected.
