"""
Pure data structures for Bike Share Toronto stations.

Uses dataclasses instead of raw dicts for type safety and clarity.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class StationInfo:
    """Static metadata for a Bike Share Toronto station (from GBFS station_information)."""

    station_id: str
    name: str
    lat: Optional[float] = None
    lon: Optional[float] = None
    address: str = ""
    capacity: int = 0
    physical_configuration: str = ""
    is_charging_station: bool = False
    groups: list[str] = field(default_factory=list)


@dataclass
class StationStatus:
    """Live availability for a Bike Share Toronto station (from GBFS station_status)."""

    station_id: str
    num_bikes_available: int = 0
    num_bikes_disabled: int = 0
    num_docks_available: int = 0
    num_docks_disabled: int = 0
    num_mechanical: int = 0
    num_ebike: int = 0
    status: str = "UNKNOWN"
    is_installed: bool = False
    is_renting: bool = False
    is_returning: bool = False
    last_reported: int = 0  # Unix timestamp


@dataclass
class Station:
    """
    A fully resolved Bike Share Toronto station, combining static metadata
    and live availability.
    """

    station_id: str
    name: str
    lat: Optional[float] = None
    lon: Optional[float] = None
    address: str = ""
    capacity: int = 0
    physical_configuration: str = ""
    is_charging_station: bool = False
    groups: list[str] = field(default_factory=list)

    # Live status fields
    num_bikes_available: int = 0
    num_bikes_disabled: int = 0
    num_docks_available: int = 0
    num_docks_disabled: int = 0
    num_mechanical: int = 0
    num_ebike: int = 0
    status: str = "UNKNOWN"
    is_installed: bool = False
    is_renting: bool = False
    is_returning: bool = False
    last_reported: int = 0  # Unix timestamp

    # ── Computed properties ─────────────────────────────────

    @property
    def is_online(self) -> bool:
        """Station is installed and currently renting bikes."""
        return self.is_installed and self.is_renting

    @property
    def bike_ratio(self) -> float:
        """Ratio of bikes available to total capacity (0.0 – 1.0)."""
        if self.capacity > 0:
            return self.num_bikes_available / self.capacity
        return 0.0

    @property
    def dock_ratio(self) -> float:
        """Ratio of free docks to total capacity (0.0 – 1.0)."""
        if self.capacity > 0:
            return self.num_docks_available / self.capacity
        return 0.0

    @property
    def ebike_ratio(self) -> float:
        """Ratio of e-bikes to total capacity (0.0 – 1.0)."""
        if self.capacity > 0:
            return self.num_ebike / self.capacity
        return 0.0

    @property
    def is_empty(self) -> bool:
        """True if the station has no bikes available."""
        return self.num_bikes_available == 0

    @property
    def is_full(self) -> bool:
        """True if the station has no free docks."""
        return self.num_docks_available == 0

    @property
    def last_reported_dt(self) -> Optional[datetime]:
        """Last reported time as a timezone-aware UTC datetime, or None."""
        if self.last_reported:
            return datetime.fromtimestamp(self.last_reported, tz=timezone.utc)
        return None

    @staticmethod
    def from_dict(data: dict) -> Station:
        """Create a Station from a merged dict (e.g. from build_station_map)."""
        return Station(
            station_id=data.get("station_id", ""),
            name=data.get("name", ""),
            lat=data.get("lat"),
            lon=data.get("lon"),
            address=data.get("address", ""),
            capacity=data.get("capacity", 0) or 0,
            physical_configuration=data.get("physical_configuration", ""),
            is_charging_station=bool(data.get("is_charging_station", False)),
            groups=data.get("groups", []),
            num_bikes_available=data.get("num_bikes_available", 0),
            num_bikes_disabled=data.get("num_bikes_disabled", 0),
            num_docks_available=data.get("num_docks_available", 0),
            num_docks_disabled=data.get("num_docks_disabled", 0),
            num_mechanical=data.get("num_mechanical", 0),
            num_ebike=data.get("num_ebike", 0),
            status=data.get("status", "UNKNOWN"),
            is_installed=bool(data.get("is_installed", False)),
            is_renting=bool(data.get("is_renting", False)),
            is_returning=bool(data.get("is_returning", False)),
            last_reported=data.get("last_reported", 0),
        )

