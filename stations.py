# -*- coding: utf-8 -*-
"""
Bike Share Toronto Live Station Data (GBFS).

Fetches real-time station information and availability from the
City of Toronto's GBFS (General Bikeshare Feed Specification) feed.

Data source: https://open.toronto.ca/dataset/bike-share-toronto/
"""

from datetime import datetime, timezone
from typing import Optional

import requests

# --- GBFS endpoint URLs ---

GBFS_JSON = (
    "https://ckan0.cf.opendata.inter.prod-toronto.ca"
    "/dataset/2b44db0d-eea9-442d-b038-79335368ad5a"
    "/resource/b69873a1-c180-4ccd-a970-514e434b4971"
    "/download/bike-share-gbfs-general-bikeshare-feed-specification.json"
)

_STATION_INFO_URL = "https://tor.publicbikesystem.net/ube/gbfs/v1/en/station_information"
_STATION_STATUS_URL = "https://tor.publicbikesystem.net/ube/gbfs/v1/en/station_status"


def fetch_station_information() -> list[dict]:
    """
    Fetch all Bike Share Toronto station metadata.

    Returns a list of station dicts with fields: station_id, name, lat, lon,
    capacity, address, physical_configuration, is_charging_station, groups, etc.
    """
    resp = requests.get(_STATION_INFO_URL, timeout=15)
    resp.raise_for_status()
    return resp.json()["data"]["stations"]


def fetch_station_status() -> list[dict]:
    """
    Fetch real-time availability for all stations.

    Returns a list of status dicts with fields: station_id,
    num_bikes_available, num_docks_available, num_bikes_available_types,
    is_installed, is_renting, is_returning, last_reported, etc.
    """
    resp = requests.get(_STATION_STATUS_URL, timeout=15)
    resp.raise_for_status()
    return resp.json()["data"]["stations"]


def build_station_map(
    info: list[dict], status: list[dict]
) -> dict:
    """
    Merge station information and live status into a single dict keyed by
    station_id.

    Parameters
    ----------
    info : list[dict]
        Station metadata from fetch_station_information().
    status : list[dict]
        Live availability from fetch_station_status().

    Returns
    -------
    dict[str, dict]
        station_id -> merged station data.
    """
    by_id: dict[str, dict] = {}

    # Index by station_id
    for s in info:
        sid = s["station_id"]
        by_id[sid] = {
            "station_id": sid,
            "name": s.get("name", ""),
            "lat": s.get("lat"),
            "lon": s.get("lon"),
            "address": s.get("address", ""),
            "capacity": s.get("capacity", 0),
            "physical_configuration": s.get("physical_configuration", ""),
            "is_charging_station": s.get("is_charging_station", False),
            "groups": s.get("groups", []),
        }

    # Merge live status
    for s in status:
        sid = s["station_id"]
        if sid in by_id:
            by_id[sid].update(
                {
                    "num_bikes_available": s.get("num_bikes_available", 0),
                    "num_bikes_disabled": s.get("num_bikes_disabled", 0),
                    "num_docks_available": s.get("num_docks_available", 0),
                    "num_docks_disabled": s.get("num_docks_disabled", 0),
                    "num_mechanical": s.get("num_bikes_available_types", {}).get("mechanical", 0),
                    "num_ebike": s.get("num_bikes_available_types", {}).get("ebike", 0),
                    "status": s.get("status", "UNKNOWN"),
                    "is_installed": bool(s.get("is_installed", 0)),
                    "is_renting": bool(s.get("is_renting", 0)),
                    "is_returning": bool(s.get("is_returning", 0)),
                    "last_reported": s.get("last_reported", 0),
                }
            )

    return by_id


def fetch_all_stations() -> dict:
    """
    Convenience: fetch station info + status, merge, and return the map.
    """
    info = fetch_station_information()
    status = fetch_station_status()
    return build_station_map(info, status)


def system_summary() -> dict:
    """
    Compute a high-level snapshot of the entire Bike Share Toronto system.
    """
    stations = fetch_all_stations()

    total_stations = len(stations)
    total_capacity = sum(s.get("capacity", 0) or 0 for s in stations.values())
    total_bikes = sum(s.get("num_bikes_available", 0) or 0 for s in stations.values())
    total_docks = sum(s.get("num_docks_available", 0) or 0 for s in stations.values())
    total_mechanical = sum(s.get("num_mechanical", 0) or 0 for s in stations.values())
    total_ebike = sum(s.get("num_ebike", 0) or 0 for s in stations.values())
    total_disabled_bikes = sum(
        s.get("num_bikes_disabled", 0) or 0 for s in stations.values()
    )
    total_disabled_docks = sum(
        s.get("num_docks_disabled", 0) or 0 for s in stations.values()
    )

    # Stations with no bikes / no docks
    empty_stations = sum(
        1 for s in stations.values() if s.get("num_bikes_available", 0) == 0
    )
    full_stations = sum(
        1 for s in stations.values() if s.get("num_docks_available", 0) == 0
    )
    charging_stations = sum(
        1 for s in stations.values() if s.get("is_charging_station")
    )

    return {
        "total_stations": total_stations,
        "total_capacity": total_capacity,
        "total_bikes_available": total_bikes,
        "total_docks_available": total_docks,
        "mechanical_bikes": total_mechanical,
        "ebikes": total_ebike,
        "disabled_bikes": total_disabled_bikes,
        "disabled_docks": total_disabled_docks,
        "empty_stations": empty_stations,
        "full_stations": full_stations,
        "charging_stations": charging_stations,
        "utilization_pct": round(
            (total_bikes / total_capacity * 100) if total_capacity else 0, 1
        ),
    }


def find_station(stations: dict, query: str) -> list[dict]:
    """
    Search stations by name (case-insensitive substring match).

    Parameters
    ----------
    stations : dict
        Station map from fetch_all_stations() or build_station_map().
    query : str
        Search term.

    Returns
    -------
    list[dict]
        Matching station entries.
    """
    q = query.lower()
    results = []
    for s in stations.values():
        name = s.get("name", "").lower()
        address = s.get("address", "").lower()
        sid = s.get("station_id", "")
        if q in name or q in address or q in sid:
            results.append(s)
    return results


def _ts_to_str(ts: Optional[int]) -> str:
    """Convert a Unix timestamp to a readable string."""
    if not ts:
        return "N/A"
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def pretty_print_station(station: dict) -> None:
    """Print a station's info in a human-readable format."""
    print(f"\n  Station:    {station.get('name', '?')}  (ID: {station['station_id']})")
    print(f"  Address:    {station.get('address', 'N/A')}")
    print(f"  Location:   {station.get('lat', '?')}, {station.get('lon', '?')}")
    print(f"  Available:  {station.get('num_bikes_available', '?')} bikes"
          f"  ({station.get('num_mechanical', 0)} mech / {station.get('num_ebike', 0)} ebike)")
    print(f"  Docks:      {station.get('num_docks_available', '?')} free"
          f"  /  {station.get('capacity', '?')} total")
    print(f"  Status:     {station.get('status', '?')}  "
          f"(installed={station.get('is_installed')}, "
          f"renting={station.get('is_renting')})")
    print(f"  Groups:     {', '.join(station.get('groups', []))}")
    print(f"  Updated:    {_ts_to_str(station.get('last_reported'))}")


# ---------------------------- CLI ----------------------------

def main():
    """CLI entry point for the live station data tool."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Bike Share Toronto Live Station Data (GBFS)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # system
    sub.add_parser("system", help="Show system-wide summary")

    # search
    search = sub.add_parser("search", help="Search stations by name/address")
    search.add_argument("query", type=str, help="Search term")

    # station
    station = sub.add_parser("station", help="Show live info for a specific station")
    station.add_argument("station_id", type=str, help="Station ID")

    args = parser.parse_args()

    if args.command == "system":
        summary = system_summary()
        print("\n--- Bike Share Toronto System Snapshot ---")
        print(f"  Timestamp:   {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
        for k, v in summary.items():
            print(f"  {k}: {v}")

    elif args.command == "search":
        stations = fetch_all_stations()
        results = find_station(stations, args.query)
        if not results:
            print(f"No stations matching '{args.query}'.")
        else:
            print(f"\nFound {len(results)} station(s) matching '{args.query}':")
            for s in results:
                print(f"  {s['station_id']:>6s}  {s.get('name', '?'):45s}  "
                      f"{s.get('num_bikes_available', '?'):>3s} bikes available"
                      .replace("'", ""))
            print()

    elif args.command == "station":
        stations = fetch_all_stations()
        s = stations.get(args.station_id)
        if s:
            pretty_print_station(s)
        else:
            print(f"Station '{args.station_id}' not found.")


if __name__ == "__main__":
    main()
