"""Version-one graphics evidence and selection contracts."""

from typing import TypedDict


class EglPlatform(TypedDict):
    """Observed EGL platform and contexts."""

    platform: str
    device: str | None
    status: str
    contexts: dict[str, dict[str, str]]


class EglRecord(EglPlatform, total=False):
    """Optional EGL version evidence."""

    egl_version: str


class Candidate(TypedDict):
    """Selectable rendering path, not a qualification result."""

    api: str
    version: str
    renderer: str
    renderer_class: str
    backend: str
    platform: str | None
    device: str | int | None
    context_profile: str | None
    headless: bool | None
    evidence: str


class ProfileSelection(TypedDict):
    """Profile selection without environment mutation."""

    schema_version: int
    profile: str
    api: str
    minimum: str
    status: str
    selected: Candidate | None
    candidates: list[Candidate]
    environment: dict[str, str]
    qualification: str
    reason: str


class EnvironmentProposal(TypedDict):
    """Process-local environment proposal."""

    schema_version: int
    status: str
    settings: dict[str, str]
    conflicts: dict[str, str]
    verification: str
    candidate: Candidate | None


class EnvironmentResult(EnvironmentProposal, total=False):
    """Optional environment experiment evidence."""

    reason: str
    probe: dict[str, object]
    observed: Candidate | None


class Inventory(TypedDict):
    """Read-only host and device inventory."""

    schema_version: int
    system: dict[str, str]
    devices: list[dict[str, object]]
    display: dict[str, str | None]
    tools: dict[str, str | None]
    acceleration: dict[str, str]
    apis: dict[str, dict[str, str]]
    qualification: str
