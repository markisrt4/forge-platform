"""Canonical platform command line."""
import argparse
import json

from .graphics import detect_graphics
from .profiles import APIS, PROFILES, select_profile
from .probes import verify_graphics
from .system import detect_system


def main() -> int:
    parser = argparse.ArgumentParser(prog="forge-platform")
    groups = parser.add_subparsers(dest="group", required=True)
    for name in ("system", "graphics"):
        group = groups.add_parser(name)
        commands = group.add_subparsers(dest="command", required=True)
        names = ("detect", "verify", "profile") if name == "graphics" else ("detect",)
        for command in names:
            action = commands.add_parser(command)
            action.add_argument("--json", action="store_true")
            if command == "profile":
                action.add_argument("--profile", choices=PROFILES, default="auto")
                action.add_argument("--api", choices=APIS, default="opengl")
                action.add_argument("--minimum", default="0.0")
                action.add_argument("--allow-software", action="store_true")
    args = parser.parse_args()
    if args.command == "profile":
        try:
            report = select_profile(verify_graphics(), args.profile, args.api,
                                    args.minimum, args.allow_software)
        except ValueError as error:
            parser.error(str(error))
    elif args.command == "verify":
        report = verify_graphics()
    else:
        report = detect_system() if args.group == "system" else detect_graphics()
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        for key, value in report.items():
            print(f"{key}: {json.dumps(value, sort_keys=True)}")
    return 3 if args.command == "profile" and report["status"] == "unavailable" else 0


if __name__ == "__main__":
    raise SystemExit(main())
