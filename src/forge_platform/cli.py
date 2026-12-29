"""! @brief Canonical platform command line."""

import argparse
import json
from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path

from . import cpu
from .environment import plan_environment
from .graphics import detect_graphics
from .probes import verify_graphics
from .profiles import APIS, PROFILES, select_profile
from .provisioning import GROUPS, provision_graphics
from .qualification import load_qualification, qualify
from .snapshot import capture, load
from .system import detect_system


def main() -> int:
    """! @brief Dispatch a platform command and print JSON or labelled fields.
    @return Zero on success, two for invalid input, three for unavailable, four for failure.
    @exception SystemExit Argument, snapshot or input errors reported by argparse.
    """
    parser = argparse.ArgumentParser(prog="forge-platform")
    groups = parser.add_subparsers(dest="group", required=True)
    cpu_group = groups.add_parser("cpu").add_subparsers(dest="command", required=True)
    cpu_commands: dict[
        str, Callable[[], cpu.CpuInventory | cpu.CpuLayout | cpu.CacheHierarchy | cpu.Capabilities]
    ] = {
        "detect": cpu.detect,
        "topology": cpu.discover_topology,
        "cache": cpu.discover_cache,
        "capabilities": cpu.capabilities,
    }
    for name in cpu_commands:
        cpu_group.add_parser(name).add_argument("--json", action="store_true")
    for operation in ("verify", "probe"):
        cpu_action = cpu_group.add_parser(operation)
        cpu_action.add_argument("--probe", default="forge-cpu-probe")
        cpu_action.add_argument("--timeout", type=float, default=5)
        cpu_action.add_argument("--json", action="store_true")
    for operation in ("compiler", "libraries"):
        cpu_action = cpu_group.add_parser(operation)
        if operation == "compiler":
            cpu_action.add_argument("--cc", default="cc")
        cpu_action.add_argument("--timeout", type=float, default=10)
        cpu_action.add_argument("--json", action="store_true")
    for name in ("system", "graphics"):
        group = groups.add_parser(name)
        commands = group.add_subparsers(dest="command", required=True)
        names = (
            ("detect", "verify", "profile", "snapshot", "status", "env", "qualify", "provision")
            if name == "graphics"
            else ("detect",)
        )
        for command in names:
            action = commands.add_parser(command)
            action.add_argument("--json", action="store_true")
            if command in ("profile", "status", "env"):
                action.add_argument("--snapshot", type=Path)
            if command in ("profile", "env"):
                action.add_argument("--profile", choices=PROFILES, default="auto")
                action.add_argument("--api", choices=APIS, default="opengl")
                action.add_argument("--minimum", default="0.0")
                action.add_argument("--allow-software", action="store_true")
                action.add_argument("--qualification", type=Path, action="append", default=[])
            if command == "provision":
                action.allow_abbrev = False
                action.add_argument("--group", dest="groups", choices=GROUPS, action="append")
                mode = action.add_mutually_exclusive_group()
                mode.add_argument("--dry-run", action="store_true", help="plan only (default)")
                mode.add_argument("--install", action="store_true", help="authorize APT install")
            if command == "qualify":
                action.add_argument("--api", choices=("opengl", "gles"), default="opengl")
                action.add_argument(
                    "--platform", choices=("surfaceless", "device"), default="surfaceless"
                )
                action.add_argument("--device", type=int)
                action.add_argument("--timeout", type=float, default=20)
                action.add_argument("--measure", action="store_true")
                action.add_argument("--probe", default="forge-egl-probe")
            if command == "env":
                action.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    report: Mapping[str, object]
    exit_code = 0
    try:
        if args.group == "cpu" and args.command in ("probe", "verify", "compiler", "libraries"):
            diagnostic: (
                cpu.InstructionReport | cpu.Verification | cpu.CompilerReport | cpu.LibraryReport
            )
            if args.command == "probe":
                diagnostic = cpu.probe(helper=args.probe, timeout=args.timeout)
            elif args.command == "verify":
                diagnostic = cpu.verify(probe=args.probe, timeout=args.timeout)
            elif args.command == "compiler":
                diagnostic = cpu.compiler(args.cc, timeout=args.timeout)
            else:
                diagnostic = cpu.libraries(timeout=args.timeout)
            report = {"schema_version": 1, "command": args.command, **asdict(diagnostic)}
            exit_code = {"unavailable": 3, "failed": 4}.get(diagnostic.status, 0)
        elif args.group == "cpu":
            report = {
                "schema_version": 1,
                "command": args.command,
                **asdict(cpu_commands[args.command]()),
            }
        elif args.command in ("profile", "env"):
            evidence = load(args.snapshot)["verification"] if args.snapshot else verify_graphics()
            selection = select_profile(
                evidence,
                args.profile,
                args.api,
                args.minimum,
                args.allow_software,
                qualifications=[load_qualification(path) for path in args.qualification],
            )
            if args.command == "env":
                proposal = plan_environment(selection, verify=args.verify)
                report = proposal
                if proposal["status"] in ("unavailable", "conflict", "failed"):
                    exit_code = 3
            else:
                report = selection
                if selection["status"] == "unavailable":
                    exit_code = 3
        elif args.command == "provision":
            plan = provision_graphics(args.groups or ("runtime",), install=args.install)
            report = plan
            if plan["status"] in ("unsupported", "unavailable"):
                exit_code = 3
            elif plan["status"] == "failed":
                exit_code = 4
        elif args.command == "qualify":
            result = qualify(
                args.api, args.platform, args.device, args.timeout, args.measure, args.probe
            )
            report = result
            exit_code = {
                "qualified": 0,
                "invalid": 2,
                "unsupported": 3,
                "unavailable": 3,
                "failed": 4,
            }[result["status"]]
        elif args.command == "snapshot":
            report = capture()
        elif args.command == "status":
            report = load(args.snapshot) if args.snapshot else capture()
        elif args.command == "verify":
            report = verify_graphics()
        else:
            report = detect_system() if args.group == "system" else detect_graphics()
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        for key, value in report.items():
            print(f"{key}: {json.dumps(value, sort_keys=True)}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
