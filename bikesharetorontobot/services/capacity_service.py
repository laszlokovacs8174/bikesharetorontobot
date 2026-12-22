"""
Capacity-need analysis — which stations are short of docks?

Combines historical trip demand with live station capacity to rank stations
that would benefit most from extra docks. GBFS exposes only current capacity
and no station-status history is published, so "need" is inferred from two
demand signals (plus recorded snapshots when available):

* **Dock turnover** — trips (starts + ends) per dock per day.
* **Daily swing** — the range of a typical weekday/weekend day's cumulative
  net flow (arrivals − departures), compared with station capacity. A ratio
  of 1 or more means a normal day cannot be served without the station
  hitting full or empty.
* **Observed saturation** (optional) — share of recorded GBFS snapshots in
  which the station was full or empty (see :mod:`history_service`), blended
  into the score once enough samples exist.

``score`` is a 0–100 percentile blend: 0.5/0.5 turnover/swing by default, or
0.4/0.3/0.3 turnover/swing/observed-saturation when recorded history covers
the station. ``est_docks_to_add`` is a heuristic (1.25 × daily swing minus
current capacity, never negative) — a prioritisation hint, not a forecast.
Everything streams trips, so a full year can be processed without loading it
into memory.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Mapping, Optional

from ..models.station import Station
from ..models.trip import Trip
from .geo_service import StationCollection, haversine_metres, normalise_station_id
from .history_service import HistorySummary

# Score weights (percentile blend). Stations without recorded history use the
# demand weights renormalised to sum to 1.
WEIGHT_TURNOVER = 0.4
WEIGHT_SWING = 0.3
WEIGHT_SATURATION = 0.3

# Per-focus weights: (turnover, swing, observed saturation). ``all`` uses
# max(full%, empty%); ``docks`` uses full% only (docks filling up) and
# ``bikes`` uses empty% only (bikes running out).
FOCUS_WEIGHTS: dict[str, tuple[float, float, float]] = {
    "all": (WEIGHT_TURNOVER, WEIGHT_SWING, WEIGHT_SATURATION),
    "docks": (0.3, 0.3, 0.4),
    "bikes": (0.3, 0.3, 0.4),
}
FOCUS_CHOICES = tuple(FOCUS_WEIGHTS)

# Saturation below this (full% + empty%) has no clear bottleneck.
MIN_SATURATION_PCT = 2.0

# Share of saturation that decides the bottleneck label (60/40 split).
BOTTLENECK_SHARE = 0.6

# Minimum recorded snapshots before observed saturation joins the score.
MIN_HISTORY_SAMPLES = 120

# Headroom factor applied to the daily swing for the docks-to-add heuristic.
CAPACITY_HEADROOM = 1.25

# |net_daily| below this many bikes/day counts as "balanced".
BALANCE_DEADBAND = 2.0


@dataclass
class StationPressure:
    """Capacity-need metrics for one station (see module docstring)."""

    station_id: str
    name: str
    capacity: int
    lat: Optional[float]
    lon: Optional[float]
    departures: int
    arrivals: int
    trips_per_dock_day: float
    weekday_swing: float
    weekend_swing: float
    daily_swing_bikes: float
    swing_ratio: float
    net_daily: float
    direction: str
    peak_hour_trips: float
    nearest_station_m: Optional[float] = None
    score: float = 0.0
    est_docks_to_add: int = 0
    observed_full_pct: Optional[float] = None
    observed_empty_pct: Optional[float] = None
    observed_offline_pct: Optional[float] = None
    observed_samples: int = 0
    bottleneck: str = "none"

    @property
    def trips(self) -> int:
        """Total starts + ends counted in the window."""
        return self.departures + self.arrivals


@dataclass
class CapacityReport:
    """Ranked capacity-need results plus coverage/exclusion statistics."""

    station_pressures: list[StationPressure] = field(default_factory=list)
    first_date: Optional[date] = None
    last_date: Optional[date] = None
    days: int = 0
    weekday_days: int = 0
    weekend_days: int = 0
    total_trips: int = 0
    trips_in_window: int = 0
    excluded_no_capacity: int = 0
    excluded_unknown_station: int = 0
    excluded_below_min_trips: int = 0
    history_days: int = 0
    history_stations: int = 0
    history_first_date: Optional[date] = None
    history_last_date: Optional[date] = None
    focus: str = "all"


def _iter_stations(stations: StationCollection) -> Iterable[Station]:
    """Yield Station objects from a dict keyed by ID or a plain iterable."""
    if isinstance(stations, Mapping):
        return stations.values()
    return stations


def _effective_capacity(station: Station) -> int:
    """
    Docks available to the station: GBFS ``capacity`` when set.

    A handful of stations report ``capacity: 0``; fall back to the live
    bikes + docks total for those. Returns 0 when nothing is known.
    """
    if station.capacity and station.capacity > 0:
        return int(station.capacity)
    return int(station.num_bikes_available + station.num_docks_available)


def _swing(profile: list[int], n_days: int) -> float:
    """Range of cumulative net flow over a typical day, in bikes."""
    if n_days <= 0:
        return 0.0
    cumulative = 0.0
    low = high = 0.0
    for value in profile:
        cumulative += value / n_days
        low = min(low, cumulative)
        high = max(high, cumulative)
    return high - low


def _direction(net_daily: float) -> str:
    """Label a station by its daily net drift."""
    if net_daily >= BALANCE_DEADBAND:
        return "fills up"
    if net_daily <= -BALANCE_DEADBAND:
        return "drains"
    return "balanced"


def _bottleneck_from_observation(full_pct: float, empty_pct: float) -> str:
    """
    Classify observed saturation: ``docks`` (full-heavy), ``bikes``
    (empty-heavy), ``both`` (mixed) or ``none`` (rarely saturated).
    """
    total = full_pct + empty_pct
    if total < MIN_SATURATION_PCT:
        return "none"
    share = full_pct / total
    if share >= BOTTLENECK_SHARE:
        return "docks"
    if share <= 1.0 - BOTTLENECK_SHARE:
        return "bikes"
    return "both"


def _bottleneck_from_demand(direction: str) -> str:
    """Fallback bottleneck from demand drift when no history covers a station."""
    if direction == "fills up":
        return "docks"
    if direction == "drains":
        return "bikes"
    return "none"


def _percentile_ranks(values: list[float]) -> list[float]:
    """Percentile rank (0–1) of each value, ties sharing the average rank."""
    n = len(values)
    if n == 0:
        return []
    if n == 1:
        return [1.0]
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        average = (i + j) / 2
        for k in range(i, j + 1):
            ranks[order[k]] = average / (n - 1)
        i = j + 1
    return ranks


def _empty_slot() -> list[list[int]]:
    """``[weekday_hours, weekend_hours]`` net-flow slots for one station."""
    return [[0] * 24, [0] * 24]


def analyse_capacity(
    trips: Iterable[Trip],
    stations: StationCollection,
    *,
    start: Optional[date] = None,
    end: Optional[date] = None,
    min_trips: int = 50,
    history: Optional[HistorySummary] = None,
    focus: str = "all",
) -> CapacityReport:
    """
    Rank stations by how much they need additional dock capacity.

    Parameters
    ----------
    trips : Iterable[Trip]
        Trip records; pass a generator (e.g. ``iter_ridership``) to stream.
    stations : StationCollection
        Live (or exported) stations; ``capacity`` drives every per-dock metric.
    start, end : date or None
        Inclusive local-date bounds applied to departure and arrival events.
    min_trips : int
        Stations with fewer starts + ends in the window are excluded.
    history : HistorySummary or None
        Recorded snapshots (see ``history_service``). When a station has at
        least ``MIN_HISTORY_SAMPLES``, observed full/empty percentages are
        reported and folded into the score.
    focus : str
        ``all`` (default) blends turnover, swing and max(full%, empty%);
        ``docks`` ranks by observed full% (docks filling up); ``bikes`` ranks
        by observed empty% (bikes running out). See ``FOCUS_WEIGHTS``.

    Returns
    -------
    CapacityReport
        Stations sorted by score (busier first on ties) plus coverage and
        exclusion statistics. Each station carries a ``bottleneck`` label
        (``docks`` / ``bikes`` / ``both`` / ``none``).
    """
    if focus not in FOCUS_WEIGHTS:
        raise ValueError(
            f"Unknown focus {focus!r}; expected one of {', '.join(FOCUS_CHOICES)}"
        )

    stations_by_id: dict[str, Station] = {}
    for station in _iter_stations(stations):
        station_key = normalise_station_id(station.station_id)
        if station_key:
            stations_by_id[station_key] = station

    departures: dict[str, int] = defaultdict(int)
    arrivals: dict[str, int] = defaultdict(int)
    net: dict[str, list[list[int]]] = {}
    hourly_trips: dict[str, list[int]] = {}
    unknown_ids: set[str] = set()
    weekday_dates: set[date] = set()
    weekend_dates: set[date] = set()

    report = CapacityReport()

    def _resolve(raw_id: object) -> Optional[str]:
        key = normalise_station_id(raw_id)
        if not key:
            return None
        if key not in stations_by_id:
            unknown_ids.add(key)
            return None
        return key

    def _record(sid: str, day: date, hour: int, delta: int) -> None:
        weekend = 1 if day.weekday() >= 5 else 0
        (weekend_dates if weekend else weekday_dates).add(day)
        slot = net.get(sid)
        if slot is None:
            slot = _empty_slot()
            net[sid] = slot
        slot[weekend][hour] += delta
        peaks = hourly_trips.get(sid)
        if peaks is None:
            peaks = [0] * 24
            hourly_trips[sid] = peaks
        peaks[hour] += 1

    def _in_window(day: date) -> bool:
        if start is not None and day < start:
            return False
        if end is not None and day > end:
            return False
        return True

    for trip in trips:
        report.total_trips += 1
        counted = False
        if trip.start_time is not None:
            day = trip.start_time.date()
            if _in_window(day):
                sid = _resolve(trip.start_station_id)
                if sid is not None:
                    departures[sid] += 1
                    _record(sid, day, trip.start_time.hour, -1)
                    counted = True
        if trip.end_time is not None:
            day = trip.end_time.date()
            if _in_window(day):
                sid = _resolve(trip.end_station_id)
                if sid is not None:
                    arrivals[sid] += 1
                    _record(sid, day, trip.end_time.hour, +1)
                    counted = True
        if counted:
            report.trips_in_window += 1

    report.weekday_days = len(weekday_dates)
    report.weekend_days = len(weekend_dates)
    dates = weekday_dates | weekend_dates
    report.days = len(dates)
    if dates:
        report.first_date = min(dates)
        report.last_date = max(dates)
    report.excluded_unknown_station = len(unknown_ids)

    pressures: list[StationPressure] = []
    if report.days:
        for sid, station in sorted(stations_by_id.items()):
            starts = departures.get(sid, 0)
            ends = arrivals.get(sid, 0)
            trips_count = starts + ends
            if trips_count == 0:
                continue
            capacity = _effective_capacity(station)
            if capacity <= 0:
                report.excluded_no_capacity += 1
                continue
            if trips_count < min_trips:
                report.excluded_below_min_trips += 1
                continue

            slot = net.get(sid) or _empty_slot()
            weekday_swing = _swing(slot[0], report.weekday_days)
            weekend_swing = _swing(slot[1], report.weekend_days)
            swing = max(weekday_swing, weekend_swing)
            net_daily = (ends - starts) / report.days
            peak = hourly_trips.get(sid) or [0]
            pressures.append(
                StationPressure(
                    station_id=sid,
                    name=station.name or sid,
                    capacity=capacity,
                    lat=station.lat,
                    lon=station.lon,
                    departures=starts,
                    arrivals=ends,
                    trips_per_dock_day=round(
                        trips_count / capacity / report.days, 3
                    ),
                    weekday_swing=round(weekday_swing, 2),
                    weekend_swing=round(weekend_swing, 2),
                    daily_swing_bikes=round(swing, 2),
                    swing_ratio=round(swing / capacity, 3),
                    net_daily=round(net_daily, 2),
                    direction=_direction(net_daily),
                    peak_hour_trips=round(max(peak) / report.days, 2),
                )
            )

        # Nearest other station (among all known stations), for spillover context.
        located = [
            (sid, float(station.lat), float(station.lon))
            for sid, station in stations_by_id.items()
            if station.lat is not None and station.lon is not None
        ]
        for pressure in pressures:
            if pressure.lat is None or pressure.lon is None:
                continue
            best: Optional[float] = None
            for sid, other_lat, other_lon in located:
                if sid == pressure.station_id:
                    continue
                distance = haversine_metres(
                    pressure.lat, pressure.lon, other_lat, other_lon
                )
                if best is None or distance < best:
                    best = distance
            if best is not None:
                pressure.nearest_station_m = round(best, 1)

    report.focus = focus

    if pressures:
        turnover_ranks = _percentile_ranks(
            [pressure.trips_per_dock_day for pressure in pressures]
        )
        swing_ranks = _percentile_ranks(
            [pressure.swing_ratio for pressure in pressures]
        )

        saturation_values: dict[int, float] = {}
        if history is not None:
            for index, pressure in enumerate(pressures):
                saturation = history.stations.get(pressure.station_id)
                if saturation is None or saturation.samples < MIN_HISTORY_SAMPLES:
                    continue
                pressure.observed_full_pct = saturation.full_pct
                pressure.observed_empty_pct = saturation.empty_pct
                pressure.observed_offline_pct = saturation.offline_pct
                pressure.observed_samples = saturation.samples
                pressure.bottleneck = _bottleneck_from_observation(
                    saturation.full_pct, saturation.empty_pct
                )
                if focus == "docks":
                    saturation_values[index] = saturation.full_pct / 100.0
                elif focus == "bikes":
                    saturation_values[index] = saturation.empty_pct / 100.0
                else:
                    saturation_values[index] = saturation.saturation_pct / 100.0
        for pressure in pressures:
            if not pressure.observed_samples:
                pressure.bottleneck = _bottleneck_from_demand(pressure.direction)
        if saturation_values and history is not None:
            report.history_days = history.days_with_data
            report.history_first_date = history.first_date
            report.history_last_date = history.last_date
            report.history_stations = len(saturation_values)

        saturation_ranks: dict[int, float] = {}
        if saturation_values:
            indices = sorted(saturation_values)
            ranks = _percentile_ranks([saturation_values[i] for i in indices])
            saturation_ranks = dict(zip(indices, ranks))

        weight_turnover, weight_swing, weight_saturation = FOCUS_WEIGHTS[focus]
        demand_weight = weight_turnover + weight_swing
        for index, pressure in enumerate(pressures):
            if index in saturation_ranks:
                score = (
                    weight_turnover * turnover_ranks[index]
                    + weight_swing * swing_ranks[index]
                    + weight_saturation * saturation_ranks[index]
                )
            else:
                score = (
                    weight_turnover * turnover_ranks[index]
                    + weight_swing * swing_ranks[index]
                ) / demand_weight
            pressure.score = round(100 * score, 1)
            pressure.est_docks_to_add = max(
                0,
                math.ceil(CAPACITY_HEADROOM * pressure.daily_swing_bikes)
                - pressure.capacity,
            )

        pressures.sort(
            key=lambda pressure: (
                -pressure.score,
                -pressure.trips_per_dock_day,
                pressure.station_id,
            )
        )

    report.station_pressures = pressures
    return report


