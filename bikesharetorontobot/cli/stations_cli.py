"""
CLI for live station data.

Usage
-----
    python3 -m bikesharetorontobot stations system
    python3 -m bikesharetorontobot stations search "Union Station"
    python3 -m bikesharetorontobot stations station 7033
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from ..formatting import pretty_print_station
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

    stations = fetch_all_stations()
    station_obj = get_station(stations, args.station_id)
    if station_obj:
        pretty_print_station(station_obj)
    else:
        print(f"Station '{args.station_id}' not found.")
    return 0
