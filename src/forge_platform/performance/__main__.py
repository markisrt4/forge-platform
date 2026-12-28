"""! @brief Standalone performance diagnostics pending integration into the runtime CLI."""

import argparse
import json
import math
import subprocess
import time
from dataclasses import asdict

from .benchmark import BenchmarkConfig, benchmark
from .capacity import resource_bounds
from .linux import LinuxPerformanceBackend
from .models import ALL_CATEGORIES, CATEGORIES, SCHEMA_VERSION, PerformanceSnapshot
from .periodic import SamplingConfig, sample_periodically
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
    """! @brief Execute the performance reporting CLI.
    @return Command exit status.
    """
    parser = argparse.ArgumentParser(prog="forge-platform performance")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("capacity", "snapshot", "sample", "monitor", "benchmark"):
        action = commands.add_parser(command)
        if command != "benchmark":
            action.add_argument("--pid", type=_positive_pid)
        action.add_argument("--category", choices=ALL_CATEGORIES, action="append")
        action.add_argument("--json", action="store_true", help="Emit compact versioned JSON")
        if command == "sample":
            action.add_argument("--interval", type=_interval, default=1.0)
        if command == "monitor":
            action.add_argument("--interval", type=float, default=1.0)
            action.add_argument("--count", type=int, default=10)
            action.add_argument("--history", type=int, default=100)
        if command == "benchmark":
            action.add_argument("--interval", type=float, default=0.1)
            action.add_argument("--warmups", type=int, default=0)
            action.add_argument("--repetitions", type=int, default=1)
            action.add_argument("--units", type=float, default=1.0)
            action.add_argument("--name")
            action.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    backend = LinuxPerformanceBackend()
    result: dict[str, object] = {"schema_version": SCHEMA_VERSION}
    failed = False

    def capture() -> PerformanceSnapshot:
        return backend.snapshot(args.pid, categories=args.category or CATEGORIES)

    try:
        if args.command == "benchmark":
            argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
            config = BenchmarkConfig(
                args.warmups,
                args.repetitions,
                args.units,
                args.interval,
                tuple(args.category or ("process", "tree")),
            )
            report = benchmark(argv, config, name=args.name, backend=backend)
            result["benchmark"] = asdict(report)
            failed = any(trial.returncode for trial in report.trials)
        elif args.command == "monitor":
            options = SamplingConfig(args.interval, args.count, args.history)
            result["monitor"] = asdict(sample_periodically(capture, options))
        else:
            first = capture()
            if args.command == "capacity":
                result["capacity"] = asdict(resource_bounds(first))
            elif args.command == "sample":
                time.sleep(args.interval)
                second = capture()
                result.update(snapshot=asdict(second), delta=asdict(difference(first, second)))
            else:
                result["snapshot"] = asdict(first)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True, indent=None if args.json else 2, allow_nan=False))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
