"""All package operations use fake APT and dpkg responses."""

import json
import subprocess
from unittest.mock import patch

import pytest

from forge_platform import provision_graphics
from forge_platform.cli import main

MODULE = "forge_platform.provisioning"


@pytest.fixture
def packages(monkeypatch, tmp_path):
    present = {"libegl1", "libgles2"}
    calls = []
    platform = {"os": "linux", "distribution": "debian"}
    monkeypatch.setenv("PREFIX", str(tmp_path))

    def execute(args):
        calls.append(args)
        if args[0] == "dpkg":
            output = "amd64\n"
        elif args[0] == "dpkg-query":
            output = "".join(f"{name}\tamd64\tinstall ok installed\n" for name in present)
            output += "libgl1\tarm64\tinstall ok installed\n"
        elif args[0] == "apt-cache":
            output = f"{args[-1]}:\n  Candidate: 1.0\n"
        else:
            assert args[0] == "apt-get"
            assert {"--no-remove", "--no-upgrade", "--no-install-recommends"} <= set(args)
            names = args[args.index("install") + 1 :]
            assert not present.intersection(names)
            if "--simulate" in args:
                output = "".join(f"Inst {name} (1.0 stable)\n" for name in names)
            else:
                assert "--assume-yes" in args
                present.update(names)
                output = ""
        return subprocess.CompletedProcess(args, 0, output, "")

    with (
        patch(f"{MODULE}.detect_system", return_value=platform),
        patch(f"{MODULE}._run", side_effect=execute),
    ):
        yield platform, present, calls


def test_plan_and_idempotence(packages):
    _, present, calls = packages
    plan = provision_graphics()
    assert plan["status"] == "planned"
    assert plan["missing"] == plan["transaction"] == ["libgl1"]
    assert "libgl1" not in present
    assert provision_graphics(install=True)["status"] == "installed"
    assert provision_graphics(install=True)["status"] == "satisfied"
    assert sum("--assume-yes" in args for args in calls) == 1


def test_groups_and_cli(packages, capsys):
    platform, _, calls = packages
    platform["distribution"] = "ubuntu"
    args = ["forge-platform", "graphics", "provision", "--dry-run", "--json"]
    args.extend(["--group", "development", "--group", "diagnostic"])
    with patch("sys.argv", args):
        assert main() == 0
    report = json.loads(capsys.readouterr().out)
    assert {"g++", "mesa-utils", "vulkan-tools"} <= set(report["missing"])
    assert report["status"] == "planned"
    assert all("--assume-yes" not in args for args in calls)


def test_termux_and_unsupported(packages):
    platform, _, calls = packages
    platform.update(os="android", distribution="termux")
    plan = provision_graphics(("development", "runtime"))
    assert plan["missing"] == ["clang", "make", "mesa"]
    platform.update(os="linux", distribution="fedora")
    calls.clear()
    assert provision_graphics(install=True)["status"] == "unsupported"
    assert not calls


def test_unavailable_and_unauthorized(packages):
    _, _, calls = packages
    with patch(f"{MODULE}._missing_candidates", return_value=["libgl1"]):
        assert provision_graphics(install=True)["status"] == "unavailable"
    with pytest.raises(ValueError):
        provision_graphics(install="yes")
    assert not any(args[0] == "apt-get" for args in calls)


@pytest.mark.parametrize(
    "change",
    ["Remv old", "Inst existing [1] (2 stable)", "Inst ubuntu-desktop (2 stable)", "Conf old (1)"],
)
def test_unsafe_plan(packages, change):
    output = f"Inst libgl1 (1 stable)\n{change}\n"
    with (
        patch(f"{MODULE}._installed", return_value={"libegl1", "libgles2"}),
        patch(f"{MODULE}._missing_candidates", return_value=[]),
        patch(f"{MODULE}._run", return_value=subprocess.CompletedProcess([], 0, output, "")) as run,
    ):
        result = provision_graphics(install=True)
    assert result["status"] == "failed"
    assert "refusing" in result["reason"]
    run.assert_called_once()
    assert "--simulate" in run.call_args.args[0]


@pytest.mark.parametrize("options", [["--inst"], ["--dry-run", "--install"]])
def test_cli_requires_explicit_install(packages, options):
    _, _, calls = packages
    args = ["forge-platform", "graphics", "provision", *options]
    with patch("sys.argv", args), pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert not calls


def test_cli_install(packages, capsys):
    _, _, calls = packages
    args = ["forge-platform", "graphics", "provision", "--install", "--json"]
    with patch("sys.argv", args):
        assert main() == 0
    assert json.loads(capsys.readouterr().out)["status"] == "installed"
    assert sum("--assume-yes" in args for args in calls) == 1
