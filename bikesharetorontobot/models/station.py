"""
Station data model — merge GBFS info + status into clean dictionaries.
"""

from datetime import datetime, timezone
from typing import Optional

from ..api.gbfs import fetch_station_information, fetch_station_status


def build_station_map(
    info: list[dict], status: list[dict]
) -> dict:
    """
    Merge station information and live status into a single dict keyed by
    station_id.

    Parameters
    ----------
    info : list[dict]
        Station metadata from :func:`~.api.gbfs.fetch_station_information`.
    status : list[dict]
        Live availability from :func:`~.api.gbfs.fetch_station_status`.

    Returns
    -------
    dict[str, dict]
        station_id -> merged station data.
    """
    by_id: dict[str, dict] = {}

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

    for s in status:
        sid = s["station_id"]
        if sid in by_id:
            by_id[sid].update(
                {
                    "num_bikes_available": s.get("num_bikes_available", 0),
                    "num_bikes_disabled": s.get("num_bikes_disabled", 0),
                    "num_docks_available": s.get("num_docks_available", 0),
                    "num_docks_disabled": s.get("num_docks_disabled", 0),
                    "num_mechanical": s.get("num_bikes_available_types", {}).get(
                        "mechanical", 0
                    ),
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
    total_bikes = sum(
        s.get("num_bikes_available", 0) or 0 for s in stations.values()
    )
    total_docks = sum(
        s.get("num_docks_available", 0) or 0 for s in stations.values()
    )
    total_mechanical = sum(
        s.get("num_mechanical", 0) or 0 for s in stations.values()
    )
    total_ebike = sum(s.get("num_ebike", 0) or 0 for s in stations.values())
    total_disabled_bikes = sum(
        s.get("num_bikes_disabled", 0) or 0 for s in stations.values()
    )
    total_disabled_docks = sum(
        s.get("num_docks_disabled", 0) or 0 for s in stations.values()
    )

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
        Station map from :func:`fetch_all_stations` or :func:`build_station_map`.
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
    print(
        f"\n  Station:    {station.get('name', '?')}  "
        f"(ID: {station['station_id']})"
    )
    print(f"  Address:    {station.get('address', 'N/A')}")
    print(f"  Location:   {station.get('lat', '?')}, {station.get('lon', '?')}")
    print(
        f"  Available:  {station.get('num_bikes_available', '?')} bikes"
        f"  ({station.get('num_mechanical', 0)} mech / "
        f"{station.get('num_ebike', 0)} ebike)"
    )
    print(
        f"  Docks:      {station.get('num_docks_available', '?')} free"
        f"  /  {station.get('capacity', '?')} total"
    )
    print(
        f"  Status:     {station.get('status', '?')}  "
        f"(installed={station.get('is_installed')}, "
        f"renting={station.get('is_renting')})"
    )
    print(f"  Groups:     {', '.join(station.get('groups', []))}")
    print(f"  Updated:    {_ts_to_str(station.get('last_reported'))}")
