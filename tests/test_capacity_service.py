"""Tests for bikesharetorontobot.services.capacity_service."""

from __future__ import annotations

import math
from datetime import date, datetime

import pytest

from bikesharetorontobot.models.station import Station
from bikesharetorontobot.models.trip import Trip
from bikesharetorontobot.services.capacity_service import (
    CAPACITY_HEADROOM,
    analyse_capacity,
)
from bikesharetorontobot.services.history_service import (
    HistorySummary,
    StationSaturation,
)

UNION = (43.6453, -79.3806)
SPADINA = (43.6675, -79.4036)

# Mon 5 Jan – Fri 9 Jan 2026, plus Saturday 10 Jan 2026.
WEEKDAYS = [date(2026, 1, 5 + offset) for offset in range(5)]
SATURDAY = date(2026, 1, 10)


def _station(
    station_id: str,
    name: str,
    capacity: int = 20,
    lat: float | None = UNION[0],
    lon: float | None = UNION[1],
    **overrides,
) -> Station:
    base = dict(
        station_id=station_id,
        name=name,
        capacity=capacity,
        lat=lat,
        lon=lon,
    )
    base.update(overrides)
    return Station(**base)


def _trip(
    start_id: int,
    end_id: int,
    when: date,
    start_hour: int,
    end_hour: int | None = None,
) -> Trip:
    end_hour = start_hour if end_hour is None else end_hour
    return Trip(
        trip_id=1,
        start_station_id=start_id,
        end_station_id=end_id,
        start_time=datetime(when.year, when.month, when.day, start_hour),
        end_time=datetime(when.year, when.month, when.day, end_hour),
    )


def _two_stations() -> dict[str, Station]:
    return {
        "7000": _station("7000", "Station A", capacity=20, lat=UNION[0], lon=UNION[1]),
        "7001": _station(
            "7001", "Station B", capacity=10, lat=SPADINA[0], lon=SPADINA[1]
        ),
    }


def _commuter_trips(times: int = 5) -> list[Trip]:
    """``times`` trips per weekday A -> B at 08:00 (A drains, B fills)."""
    return [
        _trip(7000, 7001, day, 8)
        for day in WEEKDAYS
        for _ in range(times)
    ]


class TestBasicMetrics:
    """Counts, turnover, swing and direction for simple synthetic patterns."""

    def test_counts_and_turnover(self) -> None:
        report = analyse_capacity(_commuter_trips(), _two_stations(), min_trips=1)

        assert report.total_trips == 25
        assert report.trips_in_window == 25
        assert report.days == 5
        assert report.weekday_days == 5
        assert report.weekend_days == 0
        assert report.first_date == WEEKDAYS[0]
        assert report.last_date == WEEKDAYS[-1]

        by_id = {p.station_id: p for p in report.station_pressures}
        station_a = by_id["7000"]
        station_b = by_id["7001"]

        assert (station_a.departures, station_a.arrivals) == (25, 0)
        assert (station_b.departures, station_b.arrivals) == (0, 25)
        assert station_a.trips_per_dock_day == pytest.approx(25 / 20 / 5)
        assert station_b.trips_per_dock_day == pytest.approx(25 / 10 / 5)
        # 5 starts each weekday in hour 8 -> typical-day peak hour = 5
        assert station_a.peak_hour_trips == pytest.approx(5.0)
        assert station_a.net_daily == pytest.approx(-5.0)
        assert station_b.net_daily == pytest.approx(5.0)
        assert station_a.direction == "drains"
        assert station_b.direction == "fills up"

    def test_balanced_direction_and_swing_returns_to_zero(self) -> None:
        """Morning departures + evening arrivals -> balanced, swing 5."""
        trips = []
        for day in WEEKDAYS:
            trips.extend(_trip(7000, 7001, day, 8) for _ in range(5))
            trips.extend(_trip(7001, 7000, day, 17) for _ in range(5))
        report = analyse_capacity(trips, _two_stations(), min_trips=1)
        station_a = {p.station_id: p for p in report.station_pressures}["7000"]

        # Net profile: -5 at 08:00, +5 at 17:00 -> cumulative range 5.
        assert station_a.weekday_swing == pytest.approx(5.0)
        assert station_a.daily_swing_bikes == pytest.approx(5.0)
        assert station_a.net_daily == pytest.approx(0.0)
        assert station_a.direction == "balanced"

    def test_weekend_swing_is_used_when_bigger(self) -> None:
        trips = [_trip(7000, 7001, SATURDAY, 10) for _ in range(4)]
        report = analyse_capacity(trips, _two_stations(), min_trips=1)

        assert report.weekday_days == 0
        assert report.weekend_days == 1
        assert report.days == 1
        station_a = {p.station_id: p for p in report.station_pressures}["7000"]
        assert station_a.weekday_swing == 0.0
        assert station_a.weekend_swing == pytest.approx(4.0)
        assert station_a.daily_swing_bikes == pytest.approx(4.0)

    def test_swing_ratio_and_estimated_docks(self) -> None:
        stations = {
            "7000": _station("7000", "Tiny", capacity=5),
            "7001": _station("7001", "Big", capacity=40, lat=SPADINA[0], lon=SPADINA[1]),
        }
        trips = [_trip(7000, 7001, SATURDAY, 10) for _ in range(8)]
        report = analyse_capacity(trips, stations, min_trips=1)
        station = {p.station_id: p for p in report.station_pressures}["7000"]

        assert station.daily_swing_bikes == pytest.approx(8.0)
        assert station.swing_ratio == pytest.approx(8 / 5)
        expected = max(0, math.ceil(CAPACITY_HEADROOM * 8) - 5)
        assert station.est_docks_to_add == expected == 5

    def test_capacity_zero_falls_back_to_live_bikes_and_docks(self) -> None:
        stations = {
            "7000": _station(
                "7000",
                "Fallback",
                capacity=0,
                num_bikes_available=3,
                num_docks_available=7,
            ),
            "7001": _station(
                "7001", "Other", capacity=10, lat=SPADINA[0], lon=SPADINA[1]
            ),
        }
        trips = [_trip(7000, 7001, WEEKDAYS[0], 8) for _ in range(10)]
        report = analyse_capacity(trips, stations, min_trips=1)
        station = {p.station_id: p for p in report.station_pressures}["7000"]

        assert station.capacity == 10
        assert station.trips_per_dock_day == pytest.approx(10 / 10 / 1)

    def test_zero_capacity_station_is_excluded(self) -> None:
        stations = {"7000": _station("7000", "No capacity", capacity=0)}
        trips = [_trip(7000, 7000, WEEKDAYS[0], 8) for _ in range(3)]
        report = analyse_capacity(trips, stations, min_trips=1)
        assert report.station_pressures == []
        assert report.excluded_no_capacity == 1

    def test_nearest_station_distance(self) -> None:
        report = analyse_capacity(
            _commuter_trips(times=1), _two_stations(), min_trips=1
        )
        station = {p.station_id: p for p in report.station_pressures}["7000"]
        assert station.nearest_station_m == pytest.approx(3085, rel=0.01)

    def test_station_without_coordinates_has_no_distance(self) -> None:
        stations = {"7000": _station("7000", "No coords", lat=None, lon=None)}
        trips = [_trip(7000, 7000, WEEKDAYS[0], 8)]
        report = analyse_capacity(trips, stations, min_trips=1)
        assert report.station_pressures[0].nearest_station_m is None


class TestExclusionsAndWindow:
    """min_trips, unknown IDs, date filtering and empty inputs."""

    def test_min_trips_excludes_small_stations(self) -> None:
        report = analyse_capacity(_commuter_trips(times=1), _two_stations())
        assert report.station_pressures == []
        assert report.excluded_below_min_trips == 2
        assert report.days == 5  # dates still count

    def test_unknown_station_ids_are_counted_distinctly(self) -> None:
        trips = [
            _trip(9998, 7000, WEEKDAYS[0], 8),
            _trip(9998, 7000, WEEKDAYS[0], 9),
            _trip(9999, 7000, WEEKDAYS[0], 10),
        ]
        report = analyse_capacity(trips, _two_stations(), min_trips=1)
        assert report.excluded_unknown_station == 2

    def test_empty_station_ids_are_ignored(self) -> None:
        trips = [Trip(trip_id=1, start_station_id=None, end_station_id=7000,
                      start_time=datetime(2026, 1, 5, 8),
                      end_time=datetime(2026, 1, 5, 8, 10))]
        report = analyse_capacity(trips, _two_stations(), min_trips=1)
        assert report.excluded_unknown_station == 0
        assert report.trips_in_window == 1  # the arrival still counted

    def test_window_filters_events(self) -> None:
        day_one, day_two = WEEKDAYS[0], WEEKDAYS[1]
        trips = [_trip(7000, 7001, day_one, 8) for _ in range(3)]
        trips += [_trip(7000, 7001, day_two, 8) for _ in range(2)]
        report = analyse_capacity(
            trips, _two_stations(), start=day_one, end=day_one, min_trips=1
        )
        assert report.total_trips == 5
        assert report.trips_in_window == 3
        assert report.days == 1
        assert report.first_date == day_one
        assert report.last_date == day_one
        station_a = {p.station_id: p for p in report.station_pressures}["7000"]
        assert station_a.departures == 3

    def test_empty_trips_returns_empty_report(self) -> None:
        report = analyse_capacity([], _two_stations(), min_trips=1)
        assert report.station_pressures == []
        assert report.days == 0
        assert report.first_date is None
        assert report.total_trips == 0

    def test_accepts_streaming_generator(self) -> None:
        trips = (t for t in _commuter_trips(times=1))
        report = analyse_capacity(trips, _two_stations(), min_trips=1)
        assert len(report.station_pressures) == 2


class TestScoring:
    """Percentile blend, ties, and the recorded-history saturation term."""

    def test_two_stations_top_gets_100(self) -> None:
        report = analyse_capacity(_commuter_trips(), _two_stations(), min_trips=1)
        assert [p.station_id for p in report.station_pressures] == ["7001", "7000"]
        station_b, station_a = report.station_pressures
        assert station_b.score == 100.0
        assert station_a.score == 0.0

    def test_identical_stations_share_the_rank(self) -> None:
        stations = {
            "7000": _station("7000", "A", capacity=10),
            "7001": _station(
                "7001", "B", capacity=10, lat=SPADINA[0], lon=SPADINA[1]
            ),
        }
        trip = _trip(7000, 7001, WEEKDAYS[0], 8)
        report = analyse_capacity([trip, trip], stations, min_trips=1)
        scores = {p.station_id: p.score for p in report.station_pressures}
        assert scores == {"7000": 50.0, "7001": 50.0}

    def test_history_blend_reweights_score(self) -> None:
        stations = {
            "7000": _station("7000", "A", capacity=10),
            "7001": _station(
                "7001", "B", capacity=10, lat=SPADINA[0], lon=SPADINA[1]
            ),
        }
        trip = _trip(7000, 7001, WEEKDAYS[0], 8)
        history = HistorySummary(
            stations={
                "7000": StationSaturation(
                    station_id="7000", samples=600, full=300, empty=30
                ),
                "7001": StationSaturation(
                    station_id="7001", samples=600, full=0, empty=30
                ),
            },
            days_with_data=5,
            first_date=WEEKDAYS[0],
            last_date=WEEKDAYS[-1],
        )
        report = analyse_capacity(
            [trip, trip], stations, min_trips=1, history=history
        )
        by_id = {p.station_id: p for p in report.station_pressures}

        assert by_id["7000"].observed_full_pct == 50.0
        assert by_id["7000"].observed_empty_pct == 5.0
        assert by_id["7000"].observed_samples == 600
        # demand ranks tie at 0.5; saturation ranks are 1.0 and 0.0
        assert by_id["7000"].score == pytest.approx(65.0)
        assert by_id["7001"].score == pytest.approx(35.0)
        assert report.history_days == 5
        assert report.history_stations == 2
        assert report.history_first_date == WEEKDAYS[0]
        assert report.history_last_date == WEEKDAYS[-1]

    def test_history_below_min_samples_is_ignored(self) -> None:
        stations = {
            "7000": _station("7000", "A", capacity=10),
            "7001": _station(
                "7001", "B", capacity=10, lat=SPADINA[0], lon=SPADINA[1]
            ),
        }
        trip = _trip(7000, 7001, WEEKDAYS[0], 8)
        history = HistorySummary(
            stations={
                "7000": StationSaturation(station_id="7000", samples=10, full=10),
            },
            days_with_data=1,
        )
        report = analyse_capacity(
            [trip, trip], stations, min_trips=1, history=history
        )
        by_id = {p.station_id: p for p in report.station_pressures}

        assert by_id["7000"].observed_full_pct is None
        assert by_id["7000"].observed_samples == 0
        assert by_id["7000"].score == 50.0
        assert report.history_stations == 0
        assert report.history_days == 0


class TestFocusAndBottleneck:
    """Bottleneck labels and focus-weighted rankings."""

    @staticmethod
    def _history(entries: dict[str, tuple[int, int]]) -> HistorySummary:
        return HistorySummary(
            stations={
                sid: StationSaturation(
                    station_id=sid, samples=600, full=full, empty=empty
                )
                for sid, (full, empty) in entries.items()
            },
            days_with_data=5,
            first_date=WEEKDAYS[0],
            last_date=WEEKDAYS[-1],
        )

    def test_bottleneck_labels_from_history_and_demand(self) -> None:
        stations = {
            "7000": _station("7000", "Docks", capacity=10),
            "7001": _station("7001", "Bikes", capacity=10, lat=SPADINA[0], lon=SPADINA[1]),
            "7002": _station("7002", "Both", capacity=10, lat=43.65, lon=-79.39),
            "7003": _station("7003", "Quiet", capacity=10, lat=43.66, lon=-79.39),
            "7099": _station("7099", "Hub", capacity=10, lat=43.67, lon=-79.39),
        }
        trips = [
            _trip(int(sid), 7099, day, 8)
            for sid in ("7000", "7001", "7002", "7003")
            for day in WEEKDAYS
            for _ in range(12)
        ]
        history = self._history({
            "7000": (300, 30),   # 50% full, 5% empty -> docks
            "7001": (30, 300),   # 5% full, 50% empty -> bikes
            "7002": (150, 150),  # 25% / 25% -> both
            "7003": (3, 3),      # 0.5% / 0.5% -> rarely saturated
        })
        report = analyse_capacity(trips, stations, min_trips=50, history=history)
        by_id = {p.station_id: p for p in report.station_pressures}

        assert by_id["7000"].bottleneck == "docks"
        assert by_id["7001"].bottleneck == "bikes"
        assert by_id["7002"].bottleneck == "both"
        assert by_id["7003"].bottleneck == "none"
        # No history for the hub -> demand fallback (arrivals only = fills up)
        assert by_id["7099"].observed_samples == 0
        assert by_id["7099"].bottleneck == "docks"

    def test_demand_fallback_drains_is_bikes(self) -> None:
        report = analyse_capacity(_commuter_trips(), _two_stations(), min_trips=1)
        by_id = {p.station_id: p for p in report.station_pressures}
        assert by_id["7000"].bottleneck == "bikes"  # drains
        assert by_id["7001"].bottleneck == "docks"  # fills up

    def test_focus_changes_ranking(self) -> None:
        stations = {
            "7000": _station("7000", "Fill-heavy", capacity=10),
            "7001": _station(
                "7001", "Empty-heavy", capacity=10, lat=SPADINA[0], lon=SPADINA[1]
            ),
        }
        trips = []
        for day in WEEKDAYS:
            trips.extend(_trip(7000, 7001, day, 8) for _ in range(6))
            trips.extend(_trip(7001, 7000, day, 8) for _ in range(6))
        history = self._history({"7000": (300, 30), "7001": (30, 300)})

        everything = analyse_capacity(trips, stations, min_trips=1, history=history)
        assert everything.focus == "all"
        assert {p.station_id: p.score for p in everything.station_pressures} == {
            "7000": 50.0,
            "7001": 50.0,
        }

        docks = analyse_capacity(
            trips, stations, min_trips=1, history=history, focus="docks"
        )
        assert docks.focus == "docks"
        assert [p.station_id for p in docks.station_pressures] == ["7000", "7001"]
        assert {p.station_id: p.score for p in docks.station_pressures} == {
            "7000": 70.0,
            "7001": 30.0,
        }

        bikes = analyse_capacity(
            trips, stations, min_trips=1, history=history, focus="bikes"
        )
        assert [p.station_id for p in bikes.station_pressures] == ["7001", "7000"]
        assert {p.station_id: p.score for p in bikes.station_pressures} == {
            "7001": 70.0,
            "7000": 30.0,
        }

    def test_unknown_focus_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown focus"):
            analyse_capacity([], _two_stations(), focus="bogus")
