"""
CLI for live station data.

Usage
-----
    python3 -m bikesharetorontobot stations system
    python3 -m bikesharetorontobot stations search "Union Station"
    python3 -m bikesharetorontobot stations station 7033
"""

from datetime import datetime, timezone

from ..models.station import (
    fetch_all_stations,
    system_summary,
    find_station,
    pretty_print_station,
)


def run(args: list[str]) -> None:
    """Parse and execute the stations subcommand."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Bike Share Toronto Live Station Data (GBFS)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("system", help="Show system-wide summary")

    search = sub.add_parser("search", help="Search stations by name/address")
    search.add_argument("query", type=str, help="Search term")

    station = sub.add_parser(
        "station", help="Show live info for a specific station"
    )
    station.add_argument("station_id", type=str, help="Station ID")

    parsed = parser.parse_args(args)

    if parsed.command == "system":
        summary = system_summary()
        print(
            "\n--- Bike Share Toronto System Snapshot ---"
        )
        print(
            f"  Timestamp:   "
            f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
        for k, v in summary.items():
            print(f"  {k}: {v}")

    elif parsed.command == "search":
        stations = fetch_all_stations()
        results = find_station(stations, parsed.query)
        if not results:
            print(f"No stations matching '{parsed.query}'.")
        else:
            print(
                f"\nFound {len(results)} station(s) matching "
                f"'{parsed.query}':"
            )
            for s in results:
                print(
                    f"  {s['station_id']:>6s}  {s.get('name', '?'):45s}  "
                    f"{s.get('num_bikes_available', '?'):>3s} bikes available"
                    .replace("'", "")
                )
            print()

    elif parsed.command == "station":
        stations = fetch_all_stations()
        s = stations.get(parsed.station_id)
        if s:
            pretty_print_station(s)
        else:
            print(f"Station '{parsed.station_id}' not found.")
