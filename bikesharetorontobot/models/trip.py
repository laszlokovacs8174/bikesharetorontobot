"""
Pure data structures for Bike Share Toronto trips.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Trip:
    """A single Bike Share Toronto trip record."""

    trip_id: Optional[int] = None
    trip_duration_seconds: Optional[int] = None
    start_station_id: Optional[int] = None
    start_time: Optional[datetime] = None
    start_station_name: str = ""
    end_station_id: Optional[int] = None
    end_time: Optional[datetime] = None
    end_station_name: str = ""
    bike_id: Optional[int] = None
    user_type: str = ""  # "Member" or "Casual"
    bike_model: str = ""

    @staticmethod
    def from_dict(row: dict) -> Trip:
        """Create a Trip from a dictionary (CSV/XLSX row)."""
        return Trip(
            trip_id=_int_or_none(row.get("Trip_Id") or row.get("trip_id")),
            trip_duration_seconds=_int_or_none(
                row.get("Trip_Duration")
                or row.get("trip_duration_seconds")
                or row.get("trip_duration")
            ),
            start_station_id=_int_or_none(
                row.get("Start_Station_Id") or row.get("start_station_id")
            ),
            start_time=_parse_dt(
                row.get("Start_Time") or row.get("start_time")
            ),
            start_station_name=(
                row.get("Start_Station_Name")
                or row.get("start_station_name")
                or ""
            ),
            end_station_id=_int_or_none(
                row.get("End_Station_Id") or row.get("end_station_id")
            ),
            end_time=_parse_dt(
                row.get("End_Time") or row.get("end_time")
            ),
            end_station_name=(
                row.get("End_Station_Name")
                or row.get("end_station_name")
                or ""
            ),
            bike_id=_int_or_none(row.get("Bike_Id") or row.get("bike_id")),
            user_type=(
                row.get("User_Type") or row.get("user_type") or ""
            ),
            bike_model=(
                row.get("Bike_Model") or row.get("bike_model") or ""
            ),
        )


def _int_or_none(val) -> Optional[int]:
    """Try to convert a value to int; return None on failure."""
    if val is None:
        return None
    try:
        return int(val)
        except (ValueError, TypeError):
        return None


def _parse_dt(val) -> Optional[datetime]:
    """Try to parse a datetime value."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S",
            "%m/%d/%Y %H:%M",
        ):
            try:
                return datetime.strptime(val, fmt)
            except ValueError:
                continue
    return None

