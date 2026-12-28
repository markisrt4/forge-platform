"""Location command configuration and privacy-conscious reporting."""

import argparse
from dataclasses import asdict

from forge_platform.android.bridge.provider import AndroidLocationProvider

from .acquisition import acquire_location
from .validation import FixPolicy


def add_location_commands(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="command", required=True)
    action = commands.add_parser("acquire", allow_abbrev=False)
    action.add_argument("--json", action="store_true")
    action.add_argument("--include-coordinates", action="store_true")
    action.add_argument("--bridge-url", default="http://127.0.0.1:8766")
    action.add_argument("--provider", choices=("gps", "network", "simulated_drive"),
                        action="append")
    action.add_argument("--max-age-ms", type=int, default=10000)
    action.add_argument("--max-accuracy-m", type=float, default=50.0)
    action.add_argument("--timeout", type=float, default=5.0)


def location_report(args: argparse.Namespace) -> tuple[dict[str, object], int]:
    policy = FixPolicy(
        max_age_ms=args.max_age_ms,
        max_accuracy_m=args.max_accuracy_m,
        allowed_providers=frozenset(args.provider or ["gps"]),
    )
    try:
        fix = acquire_location(
            AndroidLocationProvider(args.bridge_url), policy, timeout_seconds=args.timeout
        )
    except RuntimeError:
        return {"status": "unavailable", "reason": "No qualified location within budget"}, 3
    report: dict[str, object] = asdict(fix)
    if not args.include_coordinates:
        for key in ("latitude_deg", "longitude_deg", "altitude_m"):
            report.pop(key, None)
    report["status"] = "qualified"
    return report, 0
