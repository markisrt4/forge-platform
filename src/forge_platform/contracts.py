"""! @brief Version-one graphics evidence and selection contracts."""

from typing import Literal, TypedDict

RendererClass = Literal["hardware", "virtual", "software", "unknown"]
Status = Literal["available", "partial", "unavailable", "unsupported", "failed", "unverified"]


class ProbeOutcome(TypedDict):
    """! @brief Probe state independent of any rendering qualification."""

    status: Status


class ProbeResult(ProbeOutcome, total=False):
    """! @brief Utility termination code or diagnostic when execution was skipped or interrupted."""

    exit_code: int
    reason: str


class EglContext(TypedDict, total=False):
    """! @brief Fields reported for one EGL profile, possibly incomplete."""

    vendor: str
    renderer: str
    version: str
    shading_language_version: str
    renderer_class: RendererClass


class EglPlatform(TypedDict):
    """! @brief Observed EGL platform and contexts."""

    platform: str
    device: str | None
    status: Status
    contexts: dict[Literal["core", "compatibility", "ES"], EglContext]


class EglRecord(EglPlatform, total=False):
    """! @brief Optional EGL version evidence."""

    egl_version: str


RenderingStatus = Literal["not_tested", "qualified", "failed"]


class _RenderingEvidence(TypedDict, total=False):
    """! @brief Optional rendering outcome separate from the original discovery evidence."""

    qualification: RenderingStatus


class Candidate(_RenderingEvidence):
    """! @brief Selectable rendering path, not a qualification result."""

    api: str
    version: str
    renderer: str
    renderer_class: RendererClass
    backend: str
    platform: str | None
    device: str | int | None
    context_profile: str | None
    headless: bool | None
    evidence: Literal["context_observed", "device_enumerated"]


class ProfileSelection(TypedDict):
    """! @brief Profile selection without environment mutation."""

    schema_version: Literal[1]
    profile: str
    api: str
    minimum: str
    status: Literal["available", "unavailable"]
    selected: Candidate | None
    candidates: list[Candidate]
    environment: dict[str, str]
    qualification: RenderingStatus
    reason: str


class EnvironmentProposal(TypedDict):
    """! @brief Process-local environment proposal."""

    schema_version: Literal[1]
    status: Literal["available", "unavailable", "failed", "conflict"]
    settings: dict[str, str]
    conflicts: dict[str, str]
    verification: Literal["not_tested", "failed", "context_observed"]
    candidate: Candidate | None


class EnvironmentResult(EnvironmentProposal, total=False):
    """! @brief Optional environment experiment evidence."""

    reason: str
    probe: ProbeResult
    observed: Candidate | None


class EglResult(ProbeResult):
    """! @brief EGL utility outcome with per-platform initialization evidence."""

    platforms: list[EglRecord]


class VulkanIdentity(TypedDict):
    """! @brief Enumeration index and classification derived from the reported device type."""

    index: int
    renderer_class: RendererClass


class VulkanDevice(VulkanIdentity, total=False):
    """! @brief Optional vulkaninfo summary fields in their original spelling."""

    apiVersion: str
    driverVersion: str
    vendorID: str
    deviceID: str
    deviceType: str
    deviceName: str
    driverID: str
    driverName: str
    driverInfo: str
    conformanceVersion: str


class VulkanSummary(TypedDict):
    """! @brief Instance and enumerated devices without logical device creation."""

    instance_version: str | None
    devices: list[VulkanDevice]


class VulkanResult(ProbeResult, VulkanSummary):
    """! @brief Vulkan utility outcome and enumeration evidence."""


## @brief Optional GLX fields retain the original labels containing spaces.
GlxFields = TypedDict(
    "GlxFields",
    {
        "direct rendering": str,
        "OpenGL renderer string": str,
        "OpenGL core profile version string": str,
        "OpenGL version string": str,
        "OpenGL ES profile version string": str,
        "OpenGL shading language version string": str,
        "OpenGL core profile shading language version string": str,
        "OpenGL ES profile shading language version string": str,
        "renderer_class": RendererClass,
    },
    total=False,
)


class GlxResult(ProbeResult, GlxFields):
    """! @brief GLX outcome with optional glxinfo labels preserved verbatim."""


class VerificationReport(TypedDict):
    """! @brief Independent diagnostic observations for each graphics API."""

    schema_version: Literal[1]
    egl: EglResult
    glx: GlxResult
    vulkan: VulkanResult
    qualification: Literal["not_tested"]


class SystemInfo(TypedDict):
    """! @brief Host identity inferred from OS, kernel and session metadata."""

    os: str
    distribution: str
    architecture: str
    kernel: str
    os_version: str
    session: str


class GraphicsDevice(TypedDict):
    """! @brief Visible node and optional kernel identifiers with process access flags."""

    node: str
    vendor_id: str | None
    device_id: str | None
    kernel_driver: str | None
    read_write_access: bool


class Unverified(TypedDict):
    """! @brief Inventory alone cannot establish API or acceleration support."""

    status: Literal["unverified"]


class Inventory(TypedDict):
    """! @brief Read-only host and device inventory."""

    schema_version: Literal[1]
    system: SystemInfo
    devices: list[GraphicsDevice]
    display: dict[str, str | None]
    tools: dict[str, str | None]
    acceleration: Unverified
    apis: dict[str, Unverified]
    qualification: Literal["not_tested"]


class CapabilitySnapshot(TypedDict):
    """! @brief Time-limited inventory and verification bound to a host environment."""

    schema_version: Literal[1]
    kind: Literal["forge-platform.graphics.snapshot"]
    captured_at: float
    fingerprint: str
    inventory: Inventory
    verification: VerificationReport
