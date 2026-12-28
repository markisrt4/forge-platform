"""! @brief Canonical platform command line."""

import argparse
import json
from collections.abc import Mapping
from pathlib import Path

from .environment import plan_environment
from .graphics import detect_graphics
from .probes import verify_graphics
from .profiles import APIS, PROFILES, select_profile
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
    for name in ("system", "graphics"):
        group = groups.add_parser(name)
        commands = group.add_subparsers(dest="command", required=True)
        names = (
            ("detect", "verify", "profile", "snapshot", "status", "env", "qualify")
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
        if args.command in ("profile", "env"):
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
