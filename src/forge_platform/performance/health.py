"""! @brief Interactive read-only platform health monitor."""

import argparse
import curses
import json
import math
import locale
import sys
import time
from collections import deque
from dataclasses import asdict
from pathlib import Path

from .linux import LinuxPerformanceBackend
from .models import PerformanceSnapshot
from .sampling import difference


def _unicode() -> bool:
    return "utf" in locale.getpreferredencoding(False).lower()


def _bar(percent: float) -> str:
    filled = round(max(0.0, min(100.0, percent)) / 10)
    full, empty = ("█", "░") if _unicode() else ("#", "-")
    return "[" + full * filled + empty * (10 - filled) + "]"


def _lines(snapshot: PerformanceSnapshot, busy: float | None, peak: float | None) -> list[str]:
    def temperature(value: float | None) -> str:
        return "Unavailable" if value is None else f"{value:.1f} C"

    memory = snapshot.memory
    total, available = memory.total_bytes, memory.available_bytes
    usage = "Unavailable"
    if total is not None and available is not None and total > 0:
        usage = f"{100 * (total - available) / total:.1f}%"
    rows = [
        "FORGE PLATFORM | HEALTH",
        "CPU busy: " + ("Unavailable" if busy is None else f"{busy:.1f}%"),
        f"Memory used: {usage}",
        f"Hottest thermal zone: {temperature(snapshot.thermal.maximum_celsius)}",
        f"Session peak: {temperature(peak)}",
    ]
    if total is not None and available is not None and total > 0:
        rows[2] += " " + _bar(100 * (total - available) / total)
    if memory.swap_total_bytes and memory.swap_free_bytes is not None:
        swap = 100 * (1 - memory.swap_free_bytes / memory.swap_total_bytes)
        rows.append(f"Swap: {swap:.1f}% {_bar(swap)}")
    if snapshot.load:
        load = snapshot.load
        rows.append(f"Load: {load.one:.2f} / {load.five:.2f} / {load.fifteen:.2f}")
    for pressure in snapshot.psi:
        rows.append(f"PSI {pressure.resource} {pressure.scope}: {pressure.avg10:.2f}%")
    if snapshot.topology:
        for policy in snapshot.topology.policies:
            rate = policy.current_khz
            cpus = ",".join(str(cpu) for cpu in policy.cpus)
            frequency = "Unavailable" if rate is None else f"{rate / 1000:.0f} MHz"
            if rate is not None and policy.maximum_khz:
                frequency += " " + _bar(100 * rate / policy.maximum_khz)
            rows.append(f"CPU {cpus}: {frequency}")
    groups: dict[str, list[float]] = {}
    for sensor in snapshot.thermal.sensors:
        name = sensor.name or ""
        group = "Other"
        if name.startswith(("cpu-0-", "cpullc-0-")):
            group = "CPU cluster 0"
        elif name.startswith(("cpu-1-", "cpullc-1-")):
            group = "CPU cluster 1"
        elif name.startswith("gpuss"):
            group = "GPU"
        elif name == "ddr":
            group = "DDR"
        elif name == "battery":
            group = "Battery"
        elif name.startswith(("cpu", "coretemp", "k10temp")):
            group = "CPU"
        groups.setdefault(group, []).append(sensor.temperature_celsius)
    for group, values in sorted(groups.items()):
        rows.append(f"{group}: {max(values):.1f} C peak ({len(values)} sensors)")
    rows.append("THERMAL SENSORS")
    for sensor in sorted(
        snapshot.thermal.sensors,
        key=lambda item: (
            int(item.zone.removeprefix("thermal_zone"))
            if item.zone.removeprefix("thermal_zone").isdigit() else 0,
            item.zone,
        ),
    ):
        rows.append(f"{sensor.zone} {sensor.name or '?'}: {temperature(sensor.temperature_celsius)}")
    if not snapshot.thermal.sensors:
        rows.append(snapshot.thermal.reason or "Unavailable")
    return rows


def _monitor(
    screen: curses.window, interval: float, record: Path | None, warning: float, hot: float
) -> None:
    backend = LinuxPerformanceBackend()
    previous = None
    peak = None
    offset = 0
    details = False
    paused = False
    minimum = None
    total_peak = 0.0
    count = 0
    history: deque[float] = deque(maxlen=max(1, math.ceil(300 / interval)))
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    peak_label = ""
    if curses.has_colors():
        curses.start_color()
        curses.init_pair(1, curses.COLOR_CYAN, curses.COLOR_BLACK)
        curses.init_pair(2, curses.COLOR_GREEN, curses.COLOR_BLACK)
        curses.init_pair(3, curses.COLOR_YELLOW, curses.COLOR_BLACK)
        curses.init_pair(4, curses.COLOR_RED, curses.COLOR_BLACK)
    screen.keypad(True)
    screen.timeout(max(1, int(interval * 1000)))
    stream = record.open("x", encoding="utf-8") if record else None
    try:
        while True:
            if not paused or previous is None:
                snapshot = backend.snapshot(categories=("cpu", "memory", "thermal", "topology", "load", "psi"))
                busy = difference(previous, snapshot).cpu_busy_percent if previous else None
                previous = snapshot
                maximum = snapshot.thermal.maximum_celsius
                if maximum is not None:
                    if peak is None or maximum > peak:
                        peak = maximum
                        sensor = max(snapshot.thermal.sensors, key=lambda item: item.temperature_celsius)
                        peak_label = f"{sensor.name or sensor.zone} {time.strftime('%H:%M:%S')}"
                    history.append(maximum)
                if maximum is not None:
                    minimum = maximum if minimum is None else min(minimum, maximum)
                    total_peak += maximum
                    count += 1
                if stream:
                    stream.write(json.dumps({"unix_ns": time.time_ns(), "cpu_busy_percent": busy,
                                             "snapshot": asdict(snapshot)}, allow_nan=False) + "\n")
                    stream.flush()
            rows = _lines(snapshot, busy, peak)
            if not details:
                rows = rows[:rows.index("THERMAL SENSORS")]
            if minimum is not None and count:
                rows.insert(5, f"Peak min/avg: {minimum:.1f}/{total_peak / count:.1f} C")
            if peak_label:
                rows.insert(5, "Peak at: " + peak_label)
            if history:
                symbols = "▁▂▃▄▅▆▇█" if _unicode() else "._:-=+*#"
                width = screen.getmaxyx()[1]
                samples = list(history)[-max(1, width - 14):]
                graph = "".join(
                    symbols[max(0, min(7, int((value - 30) / 10)))] for value in samples
                )
                rows.insert(5, "Recent max: " + graph)
                if not details:
                    chart_width = max(1, min(60, width - 7))
                    values = list(history)
                    buckets = [
                        max(values[i:i + math.ceil(len(values) / chart_width)])
                        for i in range(0, len(values), math.ceil(len(values) / chart_width))
                    ]
                    for level in (90, 80, 70, 60, 50, 40, 30):
                        glyph = "█" if _unicode() else "#"
                        plot = "".join(glyph if value >= level else " " for value in buckets)
                        rows.append(f"{level:2d} C |{plot}")
                    rows.append("       Older -> now (up to 5 min)")
            if paused:
                rows[0] += " [PAUSED]"
            height, width = screen.getmaxyx()
            visible = max(0, height - 2)
            offset = min(offset, max(0, len(rows) - visible))
            screen.erase()
            if width > 1:
                for index, row in enumerate(rows[offset:offset + visible]):
                    attr = curses.A_NORMAL
                    if curses.has_colors():
                        if index + offset == 0:
                            attr = curses.color_pair(1) | curses.A_BOLD
                        elif row.startswith("Recent max:"):
                            attr = curses.color_pair(1)
                        elif " C" in row:
                            attr = curses.color_pair(2)
                            try:
                                value = float(row.split(" C", 1)[0].rsplit(" ", 1)[-1])
                            except ValueError:
                                pass
                            else:
                                if value >= hot:
                                    attr = curses.color_pair(4)
                                elif value >= warning:
                                    attr = curses.color_pair(3)
                        if " C |" in row:
                            level = float(row.split(" C |", 1)[0])
                            attr = curses.color_pair(4 if level >= hot else 3 if level >= warning else 2)
                    screen.addnstr(index, 0, row, width - 1, attr)
                if height >= 2:
                    screen.addnstr(height - 2, 0, "Q quit S sensors P pause R reset M mark", width - 1)
            screen.refresh()
            key = screen.getch()
            if key in (ord("q"), ord("Q"), 27):
                return
            if key == curses.KEY_DOWN:
                offset += 1
            elif key == curses.KEY_UP:
                offset = max(0, offset - 1)
            elif key in (ord("r"), ord("R")):
                peak = None
                minimum = None
                total_peak = 0.0
                count = 0
                history.clear()
                peak_label = ""
            elif key in (ord("s"), ord("S")):
                details = not details
                offset = 0
            elif key in (ord("p"), ord("P")):
                paused = not paused
            elif key in (ord("m"), ord("M")) and stream:
                stream.write(json.dumps({
                    "event": "marker", "unix_ns": time.time_ns(),
                    "monotonic_ns": time.monotonic_ns(),
                }) + "\n")
                stream.flush()
    finally:
        if stream:
            stream.close()


def _plain(interval: float, record: Path | None) -> None:
    backend = LinuxPerformanceBackend()
    previous = None
    peak = None
    stream = record.open("x", encoding="utf-8") if record else None
    try:
        while True:
            snapshot = backend.snapshot(
                categories=("cpu", "memory", "thermal", "topology", "load", "psi")
            )
            busy = difference(previous, snapshot).cpu_busy_percent if previous else None
            previous = snapshot
            maximum = snapshot.thermal.maximum_celsius
            if maximum is not None:
                peak = maximum if peak is None else max(peak, maximum)
            rows = _lines(snapshot, busy, peak)
            print(time.strftime("%H:%M:%S"), flush=True)
            for row in rows[:rows.index("THERMAL SENSORS")]:
                print(row, flush=True)
            if stream:
                stream.write(json.dumps({
                    "unix_ns": time.time_ns(),
                    "cpu_busy_percent": busy,
                    "snapshot": asdict(snapshot),
                }, allow_nan=False) + "\n")
                stream.flush()
            time.sleep(interval)
    finally:
        if stream:
            stream.close()


def main() -> int:
    """! @brief Run the health monitor or emit one JSON snapshot.
    @return Command exit status.
    """
    parser = argparse.ArgumentParser(prog="forge-platform-health")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--plain", action="store_true")
    parser.add_argument("--warning-celsius", type=float, default=70.0)
    parser.add_argument("--hot-celsius", type=float, default=85.0)
    args = parser.parse_args()
    if not math.isfinite(args.interval) or not 0.1 <= args.interval <= 60:
        parser.error("Interval must be between 0.1 and 60 seconds")
    if not (
        math.isfinite(args.warning_celsius)
        and math.isfinite(args.hot_celsius)
        and args.warning_celsius < args.hot_celsius
    ):
        parser.error("Temperature thresholds must be finite and ordered")
    try:
        if args.json:
            print(json.dumps(asdict(LinuxPerformanceBackend().snapshot()), allow_nan=False))
        elif args.plain or not (sys.stdin.isatty() and sys.stdout.isatty()):
            _plain(args.interval, args.record)
        else:
            curses.wrapper(
                _monitor, args.interval, args.record, args.warning_celsius, args.hot_celsius
            )
    except KeyboardInterrupt:
        return 0
    except (OSError, curses.error, ValueError) as error:
        parser.exit(4, f"Health monitor: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
