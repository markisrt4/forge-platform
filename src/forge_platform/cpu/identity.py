"""! @brief Canonical CPU deployment keys independent of execution eligibility."""

import re
from dataclasses import dataclass
from pathlib import Path

from .._kernel import _read
from .inventory import CpuIdentity, CpuInventory, IdentityState, detect
from .layout import topology
from .models import CpuTopology


@dataclass(frozen=True)
class DeploymentIdentity:
    """! @brief Only complete evidence has a nonempty fingerprint."""

    state: IdentityState
    fingerprint: str = ""


def _number(raw: str | None) -> str:
    if not raw or not re.fullmatch(r"[0-9]+|0[xX][0-9a-fA-F]+", raw):
        raise ValueError
    value = int(raw, 16 if raw.lower().startswith("0x") else 10)
    if value > 2147483647:
        raise ValueError
    return str(value)


def _processor(row: CpuIdentity, arch: str) -> str:
    if arch == "x86_64":
        if not row.vendor or not re.fullmatch(r"[A-Za-z0-9_-]+", row.vendor):
            raise ValueError
        return ".".join(
            (row.vendor, _number(row.family), _number(row.model_id), _number(row.stepping))
        )
    if arch in ("aarch64", "arm", "armv7l", "armv8l"):
        return ".".join(
            map(_number, (row.implementer, row.architecture, row.part, row.variant, row.revision))
        )
    raise ValueError


def _group(children: list[str]) -> str:
    return "[" + ",".join(sorted(children)) + "]"


def _packages(inventory: CpuInventory, layout: CpuTopology) -> str:
    rows = inventory.processors or ()
    present = set(layout.present or ())
    processors = {r.cpu: _processor(r, inventory.architecture or "") for r in rows}
    cores = {c.cpu: c for c in layout.cores}
    if not present or present != processors.keys() or present != cores.keys():
        raise ValueError
    if len(rows) != len(present) or len(layout.cores) != len(present):
        raise ValueError
    if len({c.cluster_id is None for c in layout.cores}) != 1:
        raise ValueError

    groups: dict[tuple[int, int | None, int], list[int]] = {}
    for c in layout.cores:
        if c.package_id is None or c.core_id is None or min(c.cpu, c.package_id, c.core_id) < 0:
            raise ValueError
        if c.cluster_id is not None and c.cluster_id < 0:
            raise ValueError
        groups.setdefault((c.package_id, c.cluster_id, c.core_id), []).append(c.cpu)

    packages: dict[int, dict[int | None, list[str]]] = {}
    for (package, cluster, _), ids in groups.items():
        members = set(ids)
        if any(set(cores[i].thread_siblings or ()) != members for i in ids):
            raise ValueError
        threads = _group([processors[i] for i in ids])
        packages.setdefault(package, {}).setdefault(cluster, []).append(threads)
    return _group(
        [
            _group([("?" if k is None else "") + _group(v) for k, v in clusters.items()])
            for clusters in packages.values()
        ]
    )


def deployment_identity(inventory: CpuInventory, layout: CpuTopology) -> DeploymentIdentity:
    """! @brief Canonicalize inventory joined to the full present CPU topology.
    @param inventory Kernel-visible processor inventory and guest evidence.
    @param layout CPU topology including all present processors.
    @return Deployment identity with a fingerprint only for complete evidence.
    """
    if not inventory.processors:
        return DeploymentIdentity(IdentityState.UNAVAILABLE)
    try:
        packages = _packages(inventory, layout)
    except ValueError:
        return DeploymentIdentity(IdentityState.PARTIAL)
    scope = "guest" if inventory.guest else "physical"
    key = f"cpu-v1/{inventory.architecture}/{scope}/{packages}"
    return DeploymentIdentity(IdentityState.COMPLETE, key)


def discover_identity(
    proc: Path = Path("/proc"), sys: Path = Path("/sys"), *, machine: str | None = None
) -> DeploymentIdentity:
    """! @brief Read kernel-visible evidence without sampling instruction support.
    @param proc Procfs root directory.
    @param sys Sysfs root directory.
    @param machine Optional machine architecture override.
    @return Deployment identity with completeness state and canonical fingerprint.
    """
    inventory = detect(proc, machine=machine)
    if (_read(sys / "hypervisor/type") or "").strip():
        inventory = CpuInventory(inventory.architecture, inventory.processors, inventory.abi, True)
    return deployment_identity(inventory, topology(sys))
