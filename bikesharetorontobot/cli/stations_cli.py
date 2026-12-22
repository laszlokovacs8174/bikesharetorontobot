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
    python3 -m bikesharetorontobot stations import-history snapshots:station_status
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from typing import Optional

from .._config import DATA_DIR
from ..formatting import pretty_print_station
from ..services.geo_service import (
    nearest_stations,
    stations_to_geojson,
    write_geojson,
)
from ..services.history_service import record_station_history
from ..services.import_service import import_sources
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

    import_history = commands.add_parser(
        "import-history",
        help="Import external station-availability archives into the history store",
        description=(
            "Convert community GBFS snapshot archives into the local hourly "
            "history format used by `capacity`. Sources are kind:path — "
            "parquet:<file>, snapshots:<dir>, csv:<file>, jsonl:<file> — "
            "merged with one owning source per hour (highest precedence wins; "
            "locally recorded hours are never overwritten)."
        ),
    )
    import_history.add_argument(
        "sources",
        nargs="+",
        metavar="SOURCE",
        help="One or more kind:path specs, e.g. snapshots:station_status, "
        "csv:obs.csv or parquet:https://…/snapshots.parquet (parquet also "
        "accepts a local file path)",
    )
    import_history.add_argument(
        "-o",
        "--out",
        default=None,
        help="History directory (default: data/station_history)",
    )
    import_history.add_argument(
        "--since",
        default=None,
        metavar="YYYY-MM-DD",
        help="Import observations from this Toronto-local date (inclusive)",
    )
    import_history.add_argument(
        "--until",
        default=None,
        metavar="YYYY-MM-DD",
        help="Import observations up to this Toronto-local date (inclusive)",
    )
    import_history.add_argument(
        "--force",
        action="store_true",
        help="Refresh hours that already belong to the same source",
    )
    import_history.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse and report coverage without writing anything",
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

    if args.stations_command == "import-history":
        return _run_import_history(args)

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


def _parse_iso_date(value: Optional[str], flag: str) -> Optional[date]:
    """Parse a ``YYYY-MM-DD`` CLI value, raising ValueError on bad input."""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(
            f"{flag} must be an ISO date (YYYY-MM-DD), got {value!r}"
        ) from exc


def _run_import_history(args: argparse.Namespace) -> int:
    """Import external availability archives into the history store."""
    since = _parse_iso_date(args.since, "--since")
    until = _parse_iso_date(args.until, "--until")
    try:
        results = import_sources(
            args.sources,
            out_dir=args.out,
            since=since,
            until=until,
            force=args.force,
            dry_run=args.dry_run,
        )
    except RuntimeError as exc:
        print(f"[ERROR] {exc}")
        return 2

    total_accepted = 0
    total_skipped = 0
    for stats in results:
        total_accepted += stats.accepted_hours
        total_skipped += stats.skipped_hours
        window = ""
        if stats.first_date and stats.last_date:
            window = (
                f"  ({stats.first_date.isoformat()} → "
                f"{stats.last_date.isoformat()})"
            )
        print(
            f"[INFO] {stats.source}: {stats.observations:,} observations, "
            f"{stats.accepted_hours:,} hour(s) accepted, "
            f"{stats.skipped_hours:,} skipped by precedence, "
            f"{stats.skipped_rows:,} unusable row(s){window}"
        )
    verb = "Would store" if args.dry_run else "Stored"
    print(
        f"[INFO] {verb} {total_accepted:,} hour(s) from {len(results)} source(s); "
        f"{total_skipped:,} hour(s) already covered by a higher-precedence source"
    )
    if args.dry_run:
        print("[INFO] Dry run — nothing written.")
    return 0
