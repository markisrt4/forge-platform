"""Canonical platform command line."""
import argparse
import json

from .graphics import detect_graphics
from .probes import verify_graphics
from .system import detect_system


def main() -> int:
    parser = argparse.ArgumentParser(prog="forge-platform")
    groups = parser.add_subparsers(dest="group", required=True)
    for name in ("system", "graphics"):
        group = groups.add_parser(name)
        commands = group.add_subparsers(dest="command", required=True)
        for command in (("detect", "verify") if name == "graphics" else ("detect",)):
            action = commands.add_parser(command)
            action.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.command == "verify":
        report = verify_graphics()
    else:
        report = detect_system() if args.group == "system" else detect_graphics()
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        for key, value in report.items():
            print(f"{key}: {json.dumps(value, sort_keys=True)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
