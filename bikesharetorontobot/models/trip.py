"""
Pure data structures for Bike Share Toronto trips.

The open data portal has shipped several column layouts over the years
(PascalCase, snake_case, legacy ``from_station_name`` / ``trip_start_time``
columns, and headers with stray double spaces). ``Trip.from_dict``
normalises keys before reading them so callers can pass any of them.

Timestamps are mostly ISO-style, but 2014–2017 files use day-first
``D/M/YYYY`` strings while 2018+ use month-first ``M/D/YYYY``; pass
``day_first=True`` for the former.
"""

from __future__ import annotations

import re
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
    user_type: str = ""  # "Member" / "Annual Member" / "Casual" / "Casual Member"
    bike_model: str = ""

    @staticmethod
    def from_dict(
        row: dict,
        day_first: bool = False,
        month_range: Optional[range] = None,
    ) -> Trip:
        """
        Create a Trip from a dictionary (CSV/XLSX row).

        Parameters
        ----------
        row : dict
            Raw row. Keys are normalised (whitespace → ``_``, lowercased)
            and legacy 2016–2018 column names are aliased.
        day_first : bool
            Preferred interpretation for ambiguous slash-separated dates
            (``D/M/YYYY`` instead of ``M/D/YYYY``).
        month_range : range or None
            Months covered by the source file, used to disambiguate dates
            such as ``10/01/17`` (October 1st vs 10th January).
        """
        data = _normalise_row(row)
        return Trip(
            trip_id=_int_or_none(data.get("trip_id")),
            trip_duration_seconds=_int_or_none(data.get("trip_duration_seconds")),
            start_station_id=_int_or_none(data.get("start_station_id")),
            start_time=_parse_dt(
                data.get("start_time"), day_first=day_first, month_range=month_range
            ),
            start_station_name=data.get("start_station_name") or "",
            end_station_id=_int_or_none(data.get("end_station_id")),
            end_time=_parse_dt(
                data.get("end_time"), day_first=day_first, month_range=month_range
            ),
            end_station_name=data.get("end_station_name") or "",
            bike_id=_int_or_none(data.get("bike_id")),
            user_type=data.get("user_type") or "",
            bike_model=data.get("bike_model") or "",
        )


# Legacy column names (2016–2018 exports) -> canonical names.
_KEY_ALIASES = {
    "trip_start_time": "start_time",
    "trip_stop_time": "end_time",
    "trip_end_time": "end_time",
    "from_station_id": "start_station_id",
    "from_station_name": "start_station_name",
    "to_station_id": "end_station_id",
    "to_station_name": "end_station_name",
    "trip_duration": "trip_duration_seconds",
}


def _normalise_row(row: dict) -> dict:
    """Normalise column names and apply legacy aliases."""
    normalised: dict = {}
    for key, value in row.items():
        normalised[re.sub(r"\s+", "_", str(key).strip().lower())] = value
    for alias, canonical in _KEY_ALIASES.items():
        if alias in normalised and canonical not in normalised:
            normalised[canonical] = normalised[alias]
    return normalised


def _int_or_none(val) -> Optional[int]:
    """
    Try to convert a value to int; return None on failure.

    Some exports format IDs as floats (``"7130.0"``), so integral
    float-formatted values are accepted. Non-integral values such as
    ``"3.14"`` still return None.
    """
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        pass
    try:
        as_float = float(val)
    except (ValueError, TypeError):
        return None
    if as_float.is_integer():
        return int(as_float)
    return None


def _parse_dt(
    val,
    day_first: bool = False,
    month_range: Optional[range] = None,
) -> Optional[datetime]:
    """
    Try to parse a datetime value.

    Parameters
    ----------
    val : datetime, str or None
        Value to parse. ``datetime`` objects (as returned by openpyxl) are
        passed straight through.
    day_first : bool
        Preferred interpretation for ambiguous slash-separated dates
        (``D/M/YYYY`` vs ``M/D/YYYY``). The 2014–2017 exports are mostly
        day-first, 2018+ are month-first.
    month_range : range or None
        Months covered by the file (e.g. ``range(10, 13)`` for a Q4 or
        December file). When a date such as ``10/01/17`` parses both ways,
        the interpretation whose month falls in this range wins.
    """
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    if not isinstance(val, str):
        return None

    text = val.strip()

    # Unambiguous formats first.
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S%z",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue

    # Slash-separated dates: collect both interpretations.
    candidates: list[tuple[bool, datetime]] = []
    for is_day_first, formats in (
        (
            True,
            (
                "%d/%m/%Y %H:%M:%S",
                "%d/%m/%Y %H:%M",
                "%d/%m/%y %H:%M:%S",
                "%d/%m/%y %H:%M",
            ),
        ),
        (
            False,
            (
                "%m/%d/%Y %H:%M:%S",
                "%m/%d/%Y %H:%M",
                "%m/%d/%y %H:%M:%S",
                "%m/%d/%y %H:%M",
            ),
        ),
    ):
        for fmt in formats:
            try:
                candidates.append((is_day_first, datetime.strptime(text, fmt)))
                break
            except ValueError:
                continue

    if not candidates:
        return None
    if len({dt for _, dt in candidates}) == 1:
        return candidates[0][1]

    # Both orders parse (e.g. "10/01/17"): use the file's month/quarter.
    if month_range is not None:
        matches = [dt for _, dt in candidates if dt.month in month_range]
        if len(set(matches)) == 1:
            return matches[0]

    for is_day_first, dt in candidates:
        if is_day_first == day_first:
            return dt
    return candidates[0][1]

