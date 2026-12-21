"""
CLI for historical ridership data.

Usage
-----
    python3 -m bikesharetorontobot ridership download 2025
    python3 -m bikesharetorontobot ridership summary 2025
    python3 -m bikesharetorontobot ridership summary 2025 --sample 5000
    python3 -m bikesharetorontobot ridership viz
    python3 -m bikesharetorontobot ridership viz --years 2022 2023 2024
    python3 -m bikesharetorontobot ridership viz --sample 10000
    python3 -m bikesharetorontobot ridership od 2025 --top 25
    python3 -m bikesharetorontobot ridership od 2025 --sample 20000 --geojson flows.geojson
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from .._config import DATA_DIR, STATION_COORDS
from ..api.ridership import download_ridership_data
from ..services.geo_service import (
    coordinate_index,
    load_coordinate_index,
    od_flows,
    od_flows_to_geojson,
    station_name_index,
    write_geojson,
)
from ..services.station_service import fetch_all_stations
from ..services.trip_service import iter_ridership, load_ridership, ridership_summary


def add_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    """Register the ``ridership`` command."""
    parser = subparsers.add_parser(
        "ridership", help="Historical ridership data and charts"
    )
    commands = parser.add_subparsers(dest="ridership_command", required=True)

    download = commands.add_parser("download", help="Download data for a given year")
    download.add_argument("year", type=int, help="Year to download (2014–2026)")

    summary = commands.add_parser("summary", help="Show a quick summary for a year")
    summary.add_argument("year", type=int, help="Year to summarise")
    summary.add_argument(
        "--sample",
        type=int,
        default=None,
        help="Cap the number of trips, spread across the year's files",
    )

    viz = commands.add_parser(
        "viz",
        help="Generate interactive ridership charts by year",
        description=(
            "Generate an interactive HTML page with ridership charts across years"
        ),
    )
    viz.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=None,
        help="Years to include (e.g. 2022 2023 2024). Defaults to all years.",
    )
    viz.add_argument(
        "--sample",
        type=int,
        default=5000,
        help="Number of trips to sample per year, spread across the year's "
        "monthly/quarterly files (default: 5000, use 0 to read every row)",
    )
    viz.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output HTML file path (default: data/ridership_charts_TIMESTAMP.html)",
    )
    viz.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the charts in the browser automatically",
    )

    od = commands.add_parser(
        "od",
        help="Rank origin -> destination station pairs (optional GeoJSON export)",
        description=(
            "Count trips per origin -> destination station pair for a year. "
            "Trips are streamed, so a full year can be processed without "
            "holding every trip in memory."
        ),
    )
    od.add_argument("year", type=int, help="Year to analyse")
    od.add_argument(
        "--top", type=int, default=100, help="Number of flows to show (default: 100)"
    )
    od.add_argument(
        "--sample",
        type=int,
        default=None,
        help="Cap the number of trips read, spread across the year's files "
        "(default: read every row)",
    )
    od.add_argument(
        "--min-trips",
        type=int,
        default=1,
        help="Drop flows with fewer trips than this (default: 1)",
    )
    od.add_argument(
        "--coords",
        default=None,
        metavar="PATH",
        help="Station GeoJSON (from 'stations export') used to resolve station "
        "IDs instead of live GBFS (or BST_STATION_COORDS)",
    )
    od.add_argument(
        "--geojson",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Also write the flows as GeoJSON (bare flag: "
        "data/od_flows_YEAR_TIMESTAMP.geojson)",
    )

    parser.set_defaults(func=run)
    return parser


def run(args: argparse.Namespace) -> int:
    """Execute the ridership subcommand."""
    if args.ridership_command == "download":
        path = download_ridership_data(args.year)
        if path:
            print(f"Downloaded -> {path}")
            return 0
        print("Download failed.")
        return 1

    if args.ridership_command == "summary":
        rows = load_ridership(args.year, max_rows=args.sample)
        summary = ridership_summary(rows)
        print(f"\n--- {args.year} Ridership Summary ---")
        for key, value in summary.items():
            print(f"  {key}: {value}")
        return 0

    if args.ridership_command == "od":
        return _run_od(args)

    from ..viz.ridership_viz import generate_ridership_charts

    sample = args.sample if args.sample else None
    generate_ridership_charts(
        years=args.years,
        sample_size=sample,
        output_path=args.output,
        open_in_browser=not args.no_browser,
    )
    return 0


def _run_od(args: argparse.Namespace) -> int:
    """Rank origin -> destination station pairs for a year."""
    if args.top < 1:
        raise ValueError("--top must be at least 1")
    if args.min_trips < 1:
        raise ValueError("--min-trips must be at least 1")

    coords_path = args.coords or STATION_COORDS
    name_index = None
    if coords_path:
        index = load_coordinate_index(coords_path)
        if not index:
            print(f"[ERROR] No station coordinates found in {coords_path}")
            return 1
        print(
            f"[INFO] Using station coordinates from {coords_path} "
            f"({len(index)} stations)"
        )
    else:
        # Live GBFS only knows current stations; retired IDs fall back to name.
        stations = fetch_all_stations()
        index = coordinate_index(stations)
        name_index = station_name_index(stations)

    result = od_flows(
        iter_ridership(args.year, max_rows=args.sample if args.sample else None),
        index,
        top=args.top,
        min_trips=args.min_trips,
        name_index=name_index,
    )

    print(f"\n--- {args.year} Origin-Destination Flows ---")
    print(
        f"  Trips read: {result.total_trips:,}  |  "
        f"resolved: {result.resolved_trips:,}  |  "
        f"skipped (no coordinates): {result.skipped_trips:,}  |  "
        f"same-station: {result.same_station_trips:,}"
    )
    if not result.flows:
        print("  No flows to show.")
    for rank, flow in enumerate(result.flows, start=1):
        print(
            f"  {rank:>3d}.  {flow.trips:>6,}  "
            f"{flow.start_name or flow.start_id} → "
            f"{flow.end_name or flow.end_id}  "
            f"({flow.distance_m / 1000:.1f} km)"
        )

    if args.geojson is not None:
        path = args.geojson
        if not path:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = str(DATA_DIR / f"od_flows_{args.year}_{ts}.geojson")
        collection = od_flows_to_geojson(
            result,
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        written = write_geojson(collection, path)
        print(f"[INFO] Wrote {len(collection['features'])} flows → {written}")
    print()
    return 0
