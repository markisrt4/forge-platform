"""! @brief Explicit APT dependency plans for headless Linux and Termux graphics."""

import os
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, TypedDict

from .system import detect_system

Group = Literal["runtime", "development", "diagnostic"]
GROUPS: tuple[Group, ...] = ("runtime", "development", "diagnostic")
_LINUX: dict[Group, tuple[str, ...]] = {
    "runtime": ("libegl1", "libgl1", "libgles2"),
    "development": ("libegl-dev", "libgles-dev", "g++", "make"),
    "diagnostic": ("mesa-utils", "vulkan-tools"),
}
_TERMUX: dict[Group, tuple[str, ...]] = {
    "runtime": ("mesa",),
    "development": ("mesa", "clang", "make"),
    "diagnostic": ("mesa-demos", "vulkan-tools"),
}


class ProvisioningResult(TypedDict):
    """! @brief Requested packages and verified state after planning or installation."""

    schema_version: Literal[1]
    distribution: str
    status: Literal["unsupported", "unavailable", "failed", "planned", "satisfied", "installed"]
    groups: dict[Group, list[str]]
    installed: list[str]
    missing: list[str]
    unavailable: list[str]
    transaction: list[str]
    reason: str


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    """! @brief Run one package tool with stable diagnostic language and no shell.
    @param args Executable and individual arguments.
    @return Captured command status and output.
    @exception OSError Package tool cannot be started.
    """
    return subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        env={**os.environ, "LC_ALL": "C"},
        check=False,
    )


def _installed() -> set[str]:
    """! @brief Read configured packages for the native architecture.
    @return Installed package names with any architecture suffix removed.
    @exception OSError Unable to query the package database.
    """
    architecture = _run(["dpkg", "--print-architecture"])
    if architecture.returncode or not architecture.stdout.strip():
        raise OSError(architecture.stderr.strip() or "cannot determine package architecture")
    query = _run(["dpkg-query", "-W", "-f=${Package}\\t${Architecture}\\t${Status}\\n"])
    if query.returncode:
        raise OSError(query.stderr.strip() or "dpkg-query failed")
    installed = set()
    for row in query.stdout.splitlines():
        name, arch, status = row.split("\t", 2)
        if arch in ("all", architecture.stdout.strip()) and status.endswith(" ok installed"):
            installed.add(name)
    return installed


def _missing_candidates(names: list[str]) -> list[str]:
    """! @brief Check repository candidates without refreshing package lists.
    @param names Missing direct requirements.
    @return Packages with no installable version in local metadata.
    @exception OSError Unable to read APT metadata.
    """
    unavailable = []
    for name in names:
        policy = _run(["apt-cache", "policy", name])
        if policy.returncode:
            raise OSError(policy.stderr.strip() or "apt-cache policy failed")
        match = re.search(r"^\s*Candidate:\s*(\S+)", policy.stdout, re.MULTILINE)
        if not match or match[1] == "(none)":
            unavailable.append(name)
    return unavailable


def _transaction(output: str, required: list[str]) -> list[str]:
    """! @brief Fail closed on non-additive or desktop and driver transactions.
    @param output English APT simulation output.
    @param required Missing direct package names.
    @return New package names including required transitive dependencies.
    @exception ValueError Unsafe or unrecognized transaction.
    """
    additions: list[str] = []
    for line in output.splitlines():
        if line.startswith(("Remv ", "Purg ")):
            raise ValueError(f"refusing package removal: {line}")
        if line.startswith("Conf ") and line[5:].partition(" ")[0].split(":")[0] not in additions:
            raise ValueError(f"refusing unrelated package configuration: {line}")
        if not line.startswith("Inst "):
            continue
        fields = line.split()
        if len(fields) < 3 or not fields[2].startswith("("):
            raise ValueError(f"refusing upgrade or replacement: {line}")
        name = fields[1].split(":")[0]
        if name.startswith(
            (
                "task-",
                "ubuntu-desktop",
                "gnome-shell",
                "plasma-desktop",
                "xserver-xorg",
                "linux-image",
                "linux-modules",
                "nvidia-driver",
                "firmware-",
                "dkms",
            )
        ):
            raise ValueError(f"refusing desktop, kernel or driver change: {name}")
        additions.append(name)
    if not set(required).issubset(additions):
        raise ValueError("APT simulation did not confirm all missing packages")
    return additions


def provision_graphics(
    groups: Sequence[Group] = ("runtime",), *, install: bool = False
) -> ProvisioningResult:
    """! @brief Plan selected dependencies and optionally install missing packages.
    @param groups Nonempty runtime, development or diagnostic package groups.
    @param install Only literal True authorizes applying a newly simulated plan.
    @return Structured dry run, post-install state or actionable failure reason.
    @exception ValueError Invalid group or authorization arguments.
    """
    if not groups or any(group not in GROUPS for group in groups) or type(install) is not bool:
        raise ValueError("select runtime, development or diagnostic and a boolean install flag")
    system = detect_system()
    distro = system["distribution"]
    result: ProvisioningResult = {
        "schema_version": 1,
        "distribution": distro,
        "status": "unsupported",
        "groups": {},
        "installed": [],
        "missing": [],
        "unavailable": [],
        "transaction": [],
        "reason": f"unsupported graphics provisioning platform: {system['os']}/{distro}",
    }
    if system["os"] == "linux" and distro in ("debian", "ubuntu"):
        packages = _LINUX
    elif system["os"] == "android" and distro == "termux":
        packages = _TERMUX
    else:
        return result
    result["groups"] = {group: list(packages[group]) for group in groups}
    required = sorted({name for group in groups for name in packages[group]})
    try:
        present = _installed()
        result["installed"] = sorted(present.intersection(required))
        missing = sorted(set(required) - present)
        result["missing"] = missing
        if not missing:
            result["status"] = "satisfied"
            result["reason"] = "all requested packages are installed"
            return result
        lib = Path(os.environ.get("PREFIX", "/data/data/com.termux/files/usr")) / "lib"
        if "mesa" in missing and any(
            (lib / name).exists()
            for name in ("libEGL.so", "libGL.so", "libGLESv2.so")
        ):
            result["status"] = "unavailable"
            result["reason"] = "existing GL libraries detected outside the mesa package"
            return result
        result["unavailable"] = _missing_candidates(missing)
        if result["unavailable"]:
            result["status"] = "unavailable"
            result["reason"] = "no APT candidate in configured repositories"
            return result
        command = ["apt-get", "--no-install-recommends", "--no-remove", "--no-upgrade"]
        operation = ["install", *missing]
        simulation = _run([*command, "--simulate", *operation])
        if simulation.returncode:
            result["status"] = "unavailable"
            result["reason"] = simulation.stderr.strip() or "APT plan failed"
            return result
        result["transaction"] = _transaction(simulation.stdout, missing)
        if not install:
            result["status"] = "planned"
            result["reason"] = "dry run, use --install to authorize installation"
            return result
        applied = _run([*command, "--assume-yes", *operation])
        present = _installed()
        result["installed"] = sorted(present.intersection(required))
        result["missing"] = sorted(set(required) - present)
        if applied.returncode or result["missing"]:
            result["status"] = "failed"
            result["reason"] = applied.stderr.strip() or "installation incomplete"
        else:
            result["status"] = "installed"
            result["reason"] = "verified all requested packages"
    except (OSError, ValueError) as error:
        result["status"] = "failed"
        result["reason"] = str(error)
    return result
