"""
Human-readable formatting for the CLI.

Kept out of ``services/`` so the service layer stays presentation-free.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from .models.station import Station


def format_timestamp(ts: Optional[int]) -> str:
    """Convert a Unix timestamp to a readable string."""
    if not ts:
        return "N/A"
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def format_station(station: Station) -> str:
    """Return a human-readable multi-line description of a station."""
    lines = [
        f"\n  Station:    {station.name}  (ID: {station.station_id})",
        f"  Address:    {station.address or 'N/A'}",
        f"  Location:   {station.lat or '?'}, {station.lon or '?'}",
        f"  Available:  {station.num_bikes_available} bikes"
        f"  ({station.num_mechanical} mech / {station.num_ebike} ebike)",
        f"  Docks:      {station.num_docks_available} free"
        f"  /  {station.capacity} total",
        f"  Status:     {station.status}"
        f"  (installed={station.is_installed}, renting={station.is_renting})",
        f"  Groups:     {', '.join(station.groups)}",
        f"  Updated:    {format_timestamp(station.last_reported)}",
    ]
    return "\n".join(lines)


def pretty_print_station(station: Station) -> None:
    """Print a station's details to stdout."""
    print(format_station(station))
