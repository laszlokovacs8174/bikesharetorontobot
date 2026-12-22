"""
CLI for the capacity-need analysis — which stations need more docks?

Usage
-----
    python3 -m bikesharetorontobot capacity 2026
    python3 -m bikesharetorontobot capacity 2026 --top 25
    python3 -m bikesharetorontobot capacity 2026 --from 2026-06-01 --to 2026-09-30
    python3 -m bikesharetorontobot capacity 2026 --sample 300000
    python3 -m bikesharetorontobot capacity 2026 --geojson capacity.geojson
    python3 -m bikesharetorontobot capacity 2026 --html capacity.html
    python3 -m bikesharetorontobot capacity 2026 --stations stations.geojson
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

from .._config import DATA_DIR, STATION_HISTORY_DIR
from ..services.capacity_service import (
    BOTTLENECK_SHARE,
    CapacityReport,
    analyse_capacity,
)
from ..services.geo_service import load_stations_from_geojson, write_geojson
from ..services.history_service import load_history
from ..services.station_service import fetch_all_stations
from ..services.trip_service import iter_ridership
from ..viz.capacity_viz import capacity_to_geojson, generate_capacity_map


def add_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    """Register the ``capacity`` command."""
    parser = subparsers.add_parser(
        "capacity",
        help="Rank stations by how much they need more docks",
        description=(
            "Combine historical trip demand with station capacity to rank "
            "stations that would benefit most from extra docks. Optional "
            "GeoJSON and interactive map outputs."
        ),
    )
    parser.add_argument("year", type=int, help="Ridership year to analyse (2014–2026)")
    parser.add_argument(
        "--top", type=int, default=20, help="Rows to show in the table (default: 20)"
    )
    parser.add_argument(
        "--from",
        dest="start",
        default=None,
        metavar="YYYY-MM-DD",
        help="Only count trips on or after this date",
    )
    parser.add_argument(
        "--to",
        dest="end",
        default=None,
        metavar="YYYY-MM-DD",
        help="Only count trips on or before this date",
    )
    parser.add_argument(
        "--sample",
        type=int,
        default=None,
        help="Cap the number of trips read, spread across the year's files "
        "(default: read every row)",
    )
    parser.add_argument(
        "--min-trips",
        type=int,
        default=50,
        help="Exclude stations with fewer starts+ends in the window (default: 50)",
    )
    parser.add_argument(
        "--focus",
        choices=["all", "docks", "bikes"],
        default="all",
        help="Emphasise one observed failure mode: 'docks' ranks by Full%% "
        "(docks filling up), 'bikes' by Empty%% (bikes running out); "
        "default: all",
    )
    parser.add_argument(
        "--stations",
        default=None,
        metavar="PATH",
        help="Stations export GeoJSON used instead of live GBFS "
        "(offline; includes stations captured in the snapshot)",
    )
    parser.add_argument(
        "--geojson",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Write all scored stations as GeoJSON "
        "(bare flag: data/capacity_YEAR_TIMESTAMP.geojson)",
    )
    parser.add_argument(
        "--html",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Write an interactive capacity map "
        "(bare flag: data/capacity_YEAR_TIMESTAMP.html)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the HTML map in the browser automatically",
    )
    parser.add_argument(
        "--history",
        default=None,
        metavar="DIR",
        help="Recorded station history directory (default: data/station_history)",
    )
    parser.add_argument(
        "--no-history",
        action="store_true",
        help="Ignore recorded station history even if present",
    )
    parser.set_defaults(func=run)
    return parser


def _parse_date(value: Optional[str], flag: str) -> Optional[date]:
    """Parse a ``YYYY-MM-DD`` CLI value, raising ValueError on bad input."""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(
            f"{flag} must be an ISO date (YYYY-MM-DD), got {value!r}"
        ) from exc


def run(args: argparse.Namespace) -> int:
    """Execute the ``capacity`` command."""
    if args.top < 1:
        raise ValueError("--top must be at least 1")
    if args.min_trips < 1:
        raise ValueError("--min-trips must be at least 1")
    start = _parse_date(args.start, "--from")
    end = _parse_date(args.end, "--to")
    if start is not None and end is not None and start > end:
        raise ValueError("--from must not be after --to")

    if args.stations:
        stations = load_stations_from_geojson(args.stations)
        if not stations:
            print(f"[ERROR] No stations found in {args.stations}")
            return 1
        print(f"[INFO] Using stations from {args.stations} ({len(stations)} stations)")
    else:
        stations = fetch_all_stations()

    history = None
    if not args.no_history:
        history_dir = Path(args.history) if args.history else STATION_HISTORY_DIR
        summary = load_history(history_dir, start=start, end=end)
        if summary.stations:
            history = summary
            print(
                f"[INFO] Using recorded station history from {history_dir} "
                f"({summary.days_with_data} day(s))"
            )

    report = analyse_capacity(
        iter_ridership(args.year, max_rows=args.sample if args.sample else None),
        stations,
        start=start,
        end=end,
        min_trips=args.min_trips,
        history=history,
        focus=args.focus,
    )
    print(_format_report(report, args.year, top=args.top))

    if args.geojson is not None:
        path = args.geojson
        if not path:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = str(DATA_DIR / f"capacity_{args.year}_{ts}.geojson")
        collection = capacity_to_geojson(
            report,
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        written = write_geojson(collection, path)
        print(f"[INFO] Wrote {len(collection['features'])} stations → {written}")

    if args.html is not None:
        path = args.html
        if not path:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = str(DATA_DIR / f"capacity_{args.year}_{ts}.html")
        title = f"Capacity need — {args.year}"
        if args.focus != "all":
            title += f" (focus: {args.focus})"
        generate_capacity_map(
            report,
            title=title,
            output_path=path,
            open_in_browser=not args.no_browser,
        )
    return 0


def _window_label(report: CapacityReport) -> str:
    """Human-readable date window covered by the analysis."""
    if report.first_date and report.last_date:
        return f"{report.first_date.isoformat()} → {report.last_date.isoformat()}"
    return "no trips in window"


def _format_report(report: CapacityReport, year: int, top: int) -> str:
    """Render the ranked capacity-need table for the terminal."""
    lines = [f"\n--- {year} Capacity Need ---"]
    lines.append(
        f"  Window: {_window_label(report)}  ({report.days} days: "
        f"{report.weekday_days} weekday / {report.weekend_days} weekend)"
    )
    lines.append(
        f"  Trips read: {report.total_trips:,}  |  "
        f"in window: {report.trips_in_window:,}"
    )
    lines.append(
        f"  Stations scored: {len(report.station_pressures)}  |  "
        f"no capacity: {report.excluded_no_capacity}  |  "
        f"unknown IDs: {report.excluded_unknown_station}  |  "
        f"below min trips: {report.excluded_below_min_trips}"
    )
    if report.history_days:
        lines.append(
            f"  Recorded history: {report.history_days} day(s), "
            f"{report.history_stations} station(s) — observed saturation included"
        )
    if report.focus != "all":
        emphasis = (
            "observed Full% (docks filling up)"
            if report.focus == "docks"
            else "observed Empty% (bikes running out)"
        )
        lines.append(f"  Focus: {report.focus} — score emphasises {emphasis}")
    lines.append("")

    if not report.station_pressures:
        lines.append("  No stations scored.")
        lines.append("")
        return "\n".join(lines)

    has_history = any(
        pressure.observed_samples for pressure in report.station_pressures
    )
    header = (
        f"  {'#':>3}  {'Station':<38} {'ID':>5} {'Docks':>5} "
        f"{'Trips/dock/day':>14} {'Swing':>6} {'Swing/docks':>11} "
        f"{'Net/day':>9} {'Est.+':>5} {'Score':>5} {'Bottleneck':>10}"
    )
    if has_history:
        header += f" {'Full%':>6} {'Empty%':>6}"
    lines.append(header)

    for rank, pressure in enumerate(report.station_pressures[:top], start=1):
        name = (pressure.name or pressure.station_id)[:38]
        row = (
            f"  {rank:>3}. {name:<38} {pressure.station_id:>5} "
            f"{pressure.capacity:>5d} "
            f"{pressure.trips_per_dock_day:>14.2f} "
            f"{pressure.daily_swing_bikes:>6.1f} "
            f"{pressure.swing_ratio:>11.2f} "
            f"{pressure.net_daily:>+9.1f} "
            f"{pressure.est_docks_to_add:>5d} {pressure.score:>5.1f} "
            f"{pressure.bottleneck:>10}"
        )
        if has_history:
            full = (
                f"{pressure.observed_full_pct:>6.1f}"
                if pressure.observed_full_pct is not None
                else "     —"
            )
            empty = (
                f"{pressure.observed_empty_pct:>6.1f}"
                if pressure.observed_empty_pct is not None
                else "     —"
            )
            row += f" {full} {empty}"
        lines.append(row)

    lines.append("")
    lines.append(
        "  Swing = typical weekday/weekend cumulative net-flow range (bikes); "
        "Swing/docks >= 1"
    )
    lines.append(
        "  means a normal day cannot fit without hitting full or empty. "
        "Est.+ is a heuristic (1.25x swing)."
    )
    share_pct = int(round(BOTTLENECK_SHARE * 100))
    lines.append(
        f"  Bottleneck: docks = full% >= {share_pct}% of observed saturation; "
        f"bikes = empty% >= {share_pct}%; both = mixed; none = rarely saturated"
    )
    lines.append("")
    return "\n".join(lines)
