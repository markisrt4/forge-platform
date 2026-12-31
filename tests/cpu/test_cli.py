"""CPU CLI wire contract."""

import json
import sys

import pytest

from forge_platform import cli, cpu


@pytest.mark.parametrize(
    ("command", "api", "report", "fields"),
    [
        (
            "detect",
            "detect",
            cpu.CpuInventory("arm64", None),
            {"architecture": "arm64", "processors": None, "abi": None},
        ),
        (
            "topology",
            "discover_topology",
            cpu.CpuLayout(cpu.CpuTopology(None, None, None, (), ()), (2,), None),
            {
                "affinity": [2],
                "hardware_limits": None,
                "topology": {
                    "online": None,
                    "present": None,
                    "possible": None,
                    "cores": [],
                    "policies": [],
                },
            },
        ),
        ("cache", "discover_cache", cpu.CacheHierarchy(None), {"caches": None}),
        (
            "capabilities",
            "capabilities",
            cpu.Capabilities("unknown", None, None, None),
            {
                "architecture": "unknown",
                "hwcap": None,
                "hwcap2": None,
                "features": None,
                "abi": None,
                "hwcap_source": None,
                "hwcap2_source": None,
            },
        ),
    ],
)
def test_json(
    command: str,
    api: str,
    report: object,
    fields: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cpu, api, lambda: report)
    monkeypatch.setattr(sys, "argv", ["forge-platform", "cpu", command, "--json"])
    assert cli.main() == 0
    assert (
        capsys.readouterr().out
        == json.dumps({"schema_version": 1, "command": command, **fields}, sort_keys=True) + "\n"
    )


def test_detect_legacy_identity_fields(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    processor = cpu.CpuIdentity(
        0,
        "AuthenticAMD",
        "Ryzen",
        None,
        None,
        None,
        None,
        None,
        None,
        family="25",
        model_id="80",
        stepping="0",
    )
    inventory = cpu.CpuInventory("x86_64", (processor,), guest=True)
    monkeypatch.setattr(cpu, "detect", lambda: inventory)
    monkeypatch.setattr(sys, "argv", ["forge-platform", "cpu", "detect", "--json"])
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out) == {
        "schema_version": 1,
        "command": "detect",
        "architecture": "x86_64",
        "abi": None,
        "processors": [
            {
                "cpu": 0,
                "vendor": "AuthenticAMD",
                "model": "Ryzen",
                "implementer": None,
                "architecture": None,
                "variant": None,
                "part": None,
                "revision": None,
                "microarchitecture": None,
            }
        ],
    }
