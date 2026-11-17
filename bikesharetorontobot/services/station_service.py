"""
Station service — orchestrates fetching, merging, searching and summarising stations.

This replaces the old ``models/station.py`` which mixed data structures with
business logic. Now models are pure dataclasses and services handle the logic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from .._config import CACHE_TTL_SECONDS
from ..api.gbfs import fetch_station_information, fetch_station_status
from ..models.station import Station

# ── Simple in-memory cache ──────────────────────────────────────

_CACHE_KEY = "stations"
_cache: dict[str, tuple[dict[str, Station], datetime]] = {}


def _is_cache_valid(key: str, ttl_seconds: Optional[int] = None) -> bool:
    """Check if a cached entry is still within its TTL."""
    if key not in _cache:
        return False
    if ttl_seconds is None:
        ttl_seconds = CACHE_TTL_SECONDS
    _, cached_at = _cache[key]
    elapsed = (datetime.now(timezone.utc) - cached_at).total_seconds()
    return elapsed < ttl_seconds


# ── Core operations ──────────────────────────────────────────────


def build_station_map(
    info: list[dict],
    status: list[dict],
) -> dict[str, Station]:
    """
    Merge station information and live status into a single dict of
    :class:`Station` objects keyed by station_id.

    Parameters
    ----------
    info : list[dict]
        Raw station metadata from :func:`~.api.gbfs.fetch_station_information`.
    status : list[dict]
        Raw live availability from :func:`~.api.gbfs.fetch_station_status`.

    Returns
    -------
    dict[str, Station]
        station_id -> resolved Station.
    """
    by_id: dict[str, Station] = {}

    status_by_id = {
        row["station_id"]: row for row in status if row.get("station_id")
    }

    for s in info:
        sid = s.get("station_id")
        if not sid:
            continue
        by_id[sid] = Station.from_gbfs(s, status_by_id.get(sid))

    return by_id


def fetch_all_stations(use_cache: bool = True) -> dict[str, Station]:
    """
    Convenience: fetch station info + status, merge, and return the map.

    Results are cached in memory for 30 seconds to avoid redundant
    HTTP calls across multiple CLI commands or internal calls.

    Parameters
    ----------
    use_cache : bool
        Whether to use the in-memory cache (default: True).

    Returns
    -------
    dict[str, Station]
        station_id -> Station.
    """
    if use_cache:
        if _is_cache_valid(_CACHE_KEY):
            return _cache[_CACHE_KEY][0]

    info = fetch_station_information()
    status = fetch_station_status()
    stations = build_station_map(info, status)

    if use_cache:
        _cache[_CACHE_KEY] = (stations, datetime.now(timezone.utc))

    return stations


def clear_cache() -> None:
    """Clear the in-memory station cache."""
    _cache.clear()


# ── Summary ──────────────────────────────────────────────────────


class SystemSummary(dict):
    """
    High-level snapshot of the entire Bike Share Toronto system.

    Behaves like a dict for backward compatibility but provides
    attribute access for convenience.

    Notes
    -----
    Attribute access delegates to dict lookup via ``__getattr__``,
    so these class annotations are informational only (they are NOT
    set as real class attributes to avoid shadowing ``__getattr__``).
    """

    def __getattr__(self, name: str):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(f"SystemSummary has no attribute '{name}'")

    # NOTE: These are type annotations ONLY — they are intentionally NOT
    # assigned as class attributes (e.g. ``total_stations: int = 0``)
    # because that would shadow ``__getattr__`` and break attribute access
    # that falls through to the underlying dict storage.
    __annotations__ = {
        "total_stations": int,
        "active_stations": int,
        "total_capacity": int,
        "total_bikes_available": int,
        "total_docks_available": int,
        "mechanical_bikes": int,
        "ebikes": int,
        "disabled_bikes": int,
        "disabled_docks": int,
        "empty_stations": int,
        "full_stations": int,
        "charging_stations": int,
        "utilization_pct": float,
    }


def system_summary() -> SystemSummary:
    """
    Compute a high-level snapshot of the entire Bike Share Toronto system.

    Empty/full counts only include stations that are installed and renting
    (``Station.is_online``); stations with no live status are not called
    "empty" or "full". Capacity and availability totals cover every
    station in the feed.

    Returns
    -------
    SystemSummary
        Dict-like summary with attribute access.
    """
    stations = fetch_all_stations()

    total_capacity = sum(s.capacity for s in stations.values())
    total_bikes = sum(s.num_bikes_available for s in stations.values())
    total_docks = sum(s.num_docks_available for s in stations.values())
    total_mechanical = sum(s.num_mechanical for s in stations.values())
    total_ebike = sum(s.num_ebike for s in stations.values())
    total_disabled_bikes = sum(s.num_bikes_disabled for s in stations.values())
    total_disabled_docks = sum(s.num_docks_disabled for s in stations.values())

    active = [s for s in stations.values() if s.is_online]
    empty_stations = sum(1 for s in active if s.is_empty)
    full_stations = sum(1 for s in active if s.is_full)
    charging_stations = sum(1 for s in stations.values() if s.is_charging_station)

    return SystemSummary(
        total_stations=len(stations),
        active_stations=len(active),
        total_capacity=total_capacity,
        total_bikes_available=total_bikes,
        total_docks_available=total_docks,
        mechanical_bikes=total_mechanical,
        ebikes=total_ebike,
        disabled_bikes=total_disabled_bikes,
        disabled_docks=total_disabled_docks,
        empty_stations=empty_stations,
        full_stations=full_stations,
        charging_stations=charging_stations,
        utilization_pct=round(
            (total_bikes / total_capacity * 100) if total_capacity else 0, 1
        ),
    )


# ── Search ──────────────────────────────────────────────────────


def find_station(
    stations: dict[str, Station],
    query: str,
) -> list[Station]:
    """
    Search stations by name, address, or station ID
    (case-insensitive substring match).

    Parameters
    ----------
    stations : dict[str, Station]
        Station map from :func:`fetch_all_stations` or :func:`build_station_map`.
    query : str
        Search term.

    Returns
    -------
    list[Station]
        Matching Station objects.
    """
    q = query.lower()
    return [
        s
        for s in stations.values()
        if q in s.name.lower()
        or q in s.address.lower()
        or q in s.station_id
    ]


def get_station(
    stations: dict[str, Station],
    station_id: str,
) -> Optional[Station]:
    """
    Get a single station by ID.

    Parameters
    ----------
    stations : dict[str, Station]
        Station map from :func:`fetch_all_stations`.
    station_id : str
        The station ID to look up.

    Returns
    -------
    Station or None
    """
    return stations.get(station_id)
