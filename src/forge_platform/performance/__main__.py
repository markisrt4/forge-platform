"""Standalone performance diagnostics pending integration into the runtime CLI."""

import argparse
import json
import math
import time
from dataclasses import asdict

from .linux import LinuxPerformanceBackend
from .models import CATEGORIES
from .sampling import difference


def _positive_pid(value: str) -> int:
    pid = int(value)
    if pid <= 0:
        raise argparse.ArgumentTypeError("PID must be positive")
    return pid


def _interval(value: str) -> float:
    seconds = float(value)
    if not math.isfinite(seconds) or not 0.05 <= seconds <= 60:
        raise argparse.ArgumentTypeError("Interval must be between 0.05 and 60 seconds")
    return seconds


def main() -> int:
    parser = argparse.ArgumentParser(prog="forge-platform performance")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("snapshot", "sample"):
        action = commands.add_parser(command)
        action.add_argument("--pid", type=_positive_pid)
        action.add_argument("--category", choices=CATEGORIES, action="append")
        action.add_argument("--json", action="store_true", help="Emit compact versioned JSON")
        if command == "sample":
            action.add_argument("--interval", type=_interval, default=1.0)
    args = parser.parse_args()
    backend = LinuxPerformanceBackend()
    first = backend.snapshot(args.pid, categories=args.category or CATEGORIES)
    if args.command == "sample":
        time.sleep(args.interval)
        second = backend.snapshot(args.pid, categories=args.category or CATEGORIES)
        result = {"snapshot": asdict(second), "delta": asdict(difference(first, second))}
    else:
        result = {"snapshot": asdict(first)}
    print(json.dumps(result, sort_keys=True, indent=None if args.json else 2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
