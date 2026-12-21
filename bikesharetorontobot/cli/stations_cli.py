"""
CLI for live station data.

Usage
-----
    python3 -m bikesharetorontobot stations system
    python3 -m bikesharetorontobot stations search "Union Station"
    python3 -m bikesharetorontobot stations station 7033
    python3 -m bikesharetorontobot stations near --lat 43.6453 --lon -79.3806
    python3 -m bikesharetorontobot stations export -o stations.geojson
    python3 -m bikesharetorontobot stations record --interval 60
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from .._config import DATA_DIR
from ..formatting import pretty_print_station
from ..services.geo_service import (
    nearest_stations,
    stations_to_geojson,
    write_geojson,
)
from ..services.history_service import record_station_history
from ..services.station_service import (
    fetch_all_stations,
    find_station,
    get_station,
    system_summary,
)


def add_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    """Register the ``stations`` command."""
    parser = subparsers.add_parser("stations", help="Live station data (GBFS)")
    commands = parser.add_subparsers(dest="stations_command", required=True)

    commands.add_parser("system", help="Show system-wide summary")

    search = commands.add_parser("search", help="Search stations by name/address")
    search.add_argument("query", help="Search term")

    station = commands.add_parser(
        "station", help="Show live info for a specific station"
    )
    station.add_argument("station_id", help="Station ID")

    near = commands.add_parser(
        "near", help="Find the stations nearest a latitude/longitude"
    )
    near.add_argument("--lat", type=float, required=True, help="Latitude (WGS84)")
    near.add_argument("--lon", type=float, required=True, help="Longitude (WGS84)")
    near.add_argument(
        "--limit", type=int, default=5, help="How many stations to show (default: 5)"
    )
    near.add_argument(
        "--radius",
        type=float,
        default=None,
        metavar="METRES",
        help="Only include stations within this many metres",
    )
    near.add_argument(
        "--online-only",
        action="store_true",
        help="Only include stations that are installed and renting",
    )

    export = commands.add_parser(
        "export", help="Export live stations as GeoJSON (RFC 7946)"
    )
    export.add_argument(
        "--format",
        choices=["geojson"],
        default="geojson",
        help="Output format (default: geojson)",
    )
    export.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output file path (default: data/stations_TIMESTAMP.geojson)",
    )

    record = commands.add_parser(
        "record", help="Record GBFS snapshots over time (feeds `capacity`)"
    )
    record.add_argument(
        "--interval",
        type=int,
        default=60,
        help="Seconds between snapshots (default: 60, minimum: 5)",
    )
    record.add_argument(
        "-o",
        "--out",
        default=None,
        help="Output directory (default: data/station_history)",
    )

    parser.set_defaults(func=run)
    return parser


def run(args: argparse.Namespace) -> int:
    """Execute the stations subcommand."""
    if args.stations_command == "system":
        summary = system_summary()
        print("\n--- Bike Share Toronto System Snapshot ---")
        print(
            f"  Timestamp:   "
            f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
        for key, value in summary.items():
            print(f"  {key}: {value}")
        return 0

    if args.stations_command == "search":
        stations = fetch_all_stations()
        results = find_station(stations, args.query)
        if not results:
            print(f"No stations matching '{args.query}'.")
            return 0
        print(f"\nFound {len(results)} station(s) matching '{args.query}':")
        for s in results:
            print(
                f"  {s.station_id:>6s}  {s.name:45s}  "
                f"{s.num_bikes_available:>3d} bikes available"
            )
        print()
        return 0

    if args.stations_command == "near":
        return _run_near(args)

    if args.stations_command == "export":
        return _run_export(args)

    if args.stations_command == "record":
        if args.interval < 5:
            raise ValueError("--interval must be at least 5 seconds")
        record_station_history(interval_seconds=args.interval, out_dir=args.out)
        return 0

    stations = fetch_all_stations()
    station_obj = get_station(stations, args.station_id)
    if station_obj:
        pretty_print_station(station_obj)
    else:
        print(f"Station '{args.station_id}' not found.")
    return 0


def _run_near(args: argparse.Namespace) -> int:
    """Show the stations closest to ``--lat``/``--lon``."""
    if not -90.0 <= args.lat <= 90.0:
        raise ValueError("--lat must be between -90 and 90")
    if not -180.0 <= args.lon <= 180.0:
        raise ValueError("--lon must be between -180 and 180")
    if args.limit < 1:
        raise ValueError("--limit must be at least 1")
    if args.radius is not None and args.radius <= 0:
        raise ValueError("--radius must be greater than 0")

    stations = fetch_all_stations()
    results = nearest_stations(
        stations,
        args.lat,
        args.lon,
        limit=args.limit,
        max_radius_m=args.radius,
        online_only=args.online_only,
    )
    radius_note = f" within {args.radius:,.0f} m" if args.radius is not None else ""
    print(f"\nStations near {args.lat:.4f}, {args.lon:.4f}{radius_note}:")
    if not results:
        print("  No stations found.")
        print()
        return 0
    for rank, (station, distance) in enumerate(results, start=1):
        print(
            f"  {rank:>2d}.  {distance:>6.0f} m  "
            f"{station.name or '?'} ({station.station_id}) — "
            f"{station.num_bikes_available} bikes / "
            f"{station.num_docks_available} docks"
        )
    print()
    return 0


def _run_export(args: argparse.Namespace) -> int:
    """Write the live stations as a GeoJSON FeatureCollection."""
    stations = fetch_all_stations()
    collection = stations_to_geojson(stations)

    output_path = args.output
    if output_path is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = str(DATA_DIR / f"stations_{ts}.geojson")

    written = write_geojson(collection, output_path)
    print(f"[INFO] Wrote {len(collection['features'])} stations → {written}")
    return 0
