"""! @brief Canonical platform command line."""

import argparse
import json
from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path

from . import cpu
from .environment import plan_environment
from .filesystem.discovery import (
    discover_mount,
    read_mounts,
    runtime_capabilities,
    storage_capacity,
)
from .filesystem.verification import verify_filesystem
from .graphics import detect_graphics
from .location.cli import add_location_commands, location_report
from .probes import verify_graphics
from .profiles import APIS, PROFILES, select_profile
from .provisioning import GROUPS, provision_graphics
from .qualification import load_qualification, qualify
from .snapshot import capture, load
from .system import detect_system


def _benchmark_summary(report: cpu.CpuBenchmark) -> None:
    """! @brief Print one line per implementation with comparable rates and skip reasons."""
    policy = "interleaved" if report.interleaved else "grouped"
    placement = report.requested_cpu if report.requested_cpu is not None else "inherited"
    print(
        f"{report.status}  {policy}  cpu={placement}  trials={report.repetitions}  passes={report.passes}"
    )
    print("workload     size     variant     median rate             CV      scalar")
    for row in report.results:
        label = f"{row.workload:<11} {row.size:>8} {row.variant:<11}"
        if row.median_per_second is None:
            if row.affinity_failures:
                reasons = dict.fromkeys([row.reason, *(f.reason for f in row.affinity_failures)])
                print(
                    label,
                    ", ".join(r for r in reasons if r),
                    f"({len(row.elapsed_ns)}/{report.repetitions} completed)",
                )
            else:
                print(label, row.reason or row.status)
            continue
        rate = f"{row.median_per_second:.4g} {row.unit}"
        if row.median_ns_per_call is not None:
            rate = f"{row.median_ns_per_call:.4g} ns/call"
        cv = f"{row.relative_stddev:.1%}" if row.relative_stddev is not None else "-"
        ratio = f"{row.speedup_vs_scalar:.2f}x" if row.speedup_vs_scalar is not None else "-"
        info = ""
        if row.openblas_threads:
            counts = dict.fromkeys(str(n or "?") for n in row.openblas_threads)
            info = " threads=" + ",".join(counts)
        if row.vector_bytes:
            info += f" VL={row.vector_bytes}B"
        print(f"{label} {rate:<22} {cv:>7} {ratio:>8}{info}")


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
        if operation == "probe":
            cpu_action.add_argument("--extended", action="store_true")
        cpu_action.add_argument("--probe", default="forge-cpu-probe")
        cpu_action.add_argument("--timeout", type=float, default=5)
        cpu_action.add_argument("--json", action="store_true")
    for operation in ("compiler", "libraries"):
        cpu_action = cpu_group.add_parser(operation)
        if operation == "compiler":
            cpu_action.add_argument("--extended", action="store_true")
            cpu_action.add_argument("--cc", default="cc")
        cpu_action.add_argument("--timeout", type=float, default=10)
        cpu_action.add_argument("--json", action="store_true")
    bench = cpu_group.add_parser("benchmark")
    bench.add_argument("--helper", default="forge-cpu-benchmark")
    vectors = bench.add_mutually_exclusive_group()
    vectors.add_argument("--size", type=int, default=262144)
    vectors.add_argument("--sizes", type=int, nargs="+", help="ordered vector sizes in elements")
    bench.add_argument("--cpu", type=int, help="pin benchmark children to one allowed CPU")
    bench.add_argument("--interleaved", action="store_true")
    bench.add_argument("--memcpy", action="store_true")
    bench.add_argument("--cooldown-celsius", type=float)
    bench.add_argument("--cooldown-seconds", type=float, default=30, help="shared cooldown budget")
    bench.add_argument("--passes", type=int, default=32)
    bench.add_argument("--warmups", type=int, default=3)
    bench.add_argument("--repetitions", type=int, default=5)
    bench.add_argument("--extended", action="store_true")
    bench.add_argument("--openblas", action="store_true")
    matrices = bench.add_mutually_exclusive_group()
    matrices.add_argument("--matrix-size", type=int, default=64)
    matrices.add_argument("--matrix-sizes", type=int, nargs="+")
    bench.add_argument("--numpy", action="store_true")
    plan_cpu = cpu_group.add_parser("profile")
    plan_cpu.add_argument("--profile", choices=cpu.PROFILE_NAMES, default="portable")
    plan_cpu.add_argument("--cc", default="cc")
    plan_cpu.add_argument("--target")
    for action_cpu in (bench, plan_cpu):
        action_cpu.add_argument("--probe", default="forge-cpu-probe")
        action_cpu.add_argument("--timeout", type=float, default=10)
        action_cpu.add_argument("--json", action="store_true")
    filesystem = groups.add_parser("filesystem").add_subparsers(dest="command", required=True)
    for name in ("detect", "capabilities", "verify"):
        action = filesystem.add_parser(name)
        action.add_argument("--path", type=Path, default=Path.cwd())
        action.add_argument("--json", action="store_true")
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
    add_location_commands(groups.add_parser("location"))
    args = parser.parse_args()
    report: Mapping[str, object]
    exit_code = 0
    try:
        if args.group == "location":
            report, exit_code = location_report(args)
        elif args.group == "cpu" and args.command in (
            "probe",
            "verify",
            "compiler",
            "libraries",
            "benchmark",
            "profile",
        ):
            diagnostic: (
                cpu.InstructionReport
                | cpu.Verification
                | cpu.CompilerReport
                | cpu.LibraryReport
                | cpu.CpuBenchmark
                | cpu.AccelerationProfile
            )
            if args.command == "benchmark":
                diagnostic = cpu.benchmark(
                    helper=args.helper,
                    probe=args.probe,
                    size=args.size,
                    passes=args.passes,
                    warmups=args.warmups,
                    repetitions=args.repetitions,
                    numpy=args.numpy,
                    extended=args.extended,
                    openblas=args.openblas,
                    matrix_size=args.matrix_size,
                    sizes=tuple(args.sizes) if args.sizes else None,
                    matrix_sizes=tuple(args.matrix_sizes) if args.matrix_sizes else None,
                    cpu=args.cpu,
                    interleaved=args.interleaved,
                    memcpy=args.memcpy,
                    cooldown_celsius=args.cooldown_celsius,
                    cooldown_seconds=args.cooldown_seconds,
                    timeout=args.timeout,
                )
                if not args.json:
                    _benchmark_summary(diagnostic)
                    return {"unavailable": 3, "failed": 4}.get(diagnostic.status, 0)
            elif args.command == "profile":
                diagnostic = cpu.profile(
                    args.profile,
                    cc=args.cc,
                    target=args.target,
                    probe=args.probe,
                    timeout=args.timeout,
                )
            elif args.command == "probe":
                diagnostic = cpu.probe(
                    extended=args.extended, helper=args.probe, timeout=args.timeout
                )
            elif args.command == "verify":
                diagnostic = cpu.verify(probe=args.probe, timeout=args.timeout)
            elif args.command == "compiler":
                diagnostic = cpu.compiler(args.cc, extended=args.extended, timeout=args.timeout)
            else:
                diagnostic = cpu.libraries(timeout=args.timeout)
            report = {"schema_version": 1, "command": args.command, **asdict(diagnostic)}
            exit_code = {"unavailable": 3, "failed": 4}.get(diagnostic.status, 0)
        elif args.group == "cpu":
            fields = asdict(cpu_commands[args.command]())
            if args.command == "detect":
                # Preserve the v1 wire contract independently of identity API extensions.
                fields.pop("guest", None)
                for processor in fields.get("processors") or ():
                    for key in ("family", "model_id", "stepping"):
                        processor.pop(key, None)
            report = {"schema_version": 1, "command": args.command, **fields}
        elif args.group == "filesystem":
            path = args.path.resolve(strict=True)
            if not path.is_dir():
                raise ValueError("Filesystem path must be an existing directory")
            mount = discover_mount(path, read_mounts())
            filesystem_report = runtime_capabilities(path).to_dict()
            filesystem_report.update(
                command=args.command,
                mount=asdict(mount) if mount is not None else None,
                storage=storage_capacity(path),
            )
            if args.command == "verify":
                verified = verify_filesystem(path)
                filesystem_report["evidence"] = [
                    asdict(item)
                    for item in (*runtime_capabilities(path).evidence, *verified.evidence)
                ]
                available = any(item.status == "available" for item in verified.evidence)
                complete = all(item.status == "available" for item in verified.evidence)
                filesystem_report["status"] = (
                    "available" if complete else "partial" if available else "failed"
                )
                exit_code = 0 if available else 4
            report = filesystem_report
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
