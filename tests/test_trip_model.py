"""Tests for bikesharetorontobot.models.trip."""

from __future__ import annotations

from datetime import datetime

import pytest

from bikesharetorontobot.models.trip import Trip, _int_or_none, _parse_dt


class TestIntOrNone:
    """Tests for the internal _int_or_none helper."""

    def test_valid_int(self) -> None:
        assert _int_or_none(42) == 42

    def test_valid_string(self) -> None:
        assert _int_or_none("42") == 42

    def test_none(self) -> None:
        assert _int_or_none(None) is None

    def test_invalid_string(self) -> None:
        assert _int_or_none("not-a-number") is None

    def test_float_string(self) -> None:
        assert _int_or_none("3.14") is None

    def test_float_value(self) -> None:
        # int(3.14) returns 3 in Python (truncation, not TypeError)
        assert _int_or_none(3.14) == 3  # int() truncates floats


class TestParseDt:
    """Tests for the internal _parse_dt helper."""

    def test_none(self) -> None:
        assert _parse_dt(None) is None

    def test_datetime_passthrough(self) -> None:
        dt = datetime(2024, 6, 1, 8, 30, 0)
        assert _parse_dt(dt) is dt

    def test_iso_format(self) -> None:
        result = _parse_dt("2024-06-01 08:30:00")
        assert result == datetime(2024, 6, 1, 8, 30, 0)

    def test_iso_with_tz(self) -> None:
        result = _parse_dt("2024-06-01 08:30:00+0000")
        assert result is not None
        assert result.year == 2024

    def test_t_format(self) -> None:
        result = _parse_dt("2024-06-01T08:30:00")
        assert result == datetime(2024, 6, 1, 8, 30, 0)

    def test_us_format(self) -> None:
        result = _parse_dt("06/01/2024 08:30")
        assert result == datetime(2024, 6, 1, 8, 30)

    def test_unparseable(self) -> None:
        assert _parse_dt("not-a-date") is None


class TestTrip:
    """Tests for the Trip dataclass."""

    def test_defaults(self) -> None:
        """A Trip created with no args should have sensible defaults."""
        trip = Trip()
        assert trip.trip_id is None
        assert trip.trip_duration_seconds is None
        assert trip.start_station_id is None
        assert trip.start_time is None
        assert trip.start_station_name == ""
        assert trip.end_station_id is None
        assert trip.end_time is None
        assert trip.end_station_name == ""
        assert trip.bike_id is None
        assert trip.user_type == ""
        assert trip.bike_model == ""

    # ── from_dict ──────────────────────────────────────────

    def test_from_dict_pascal_case(self) -> None:
        """from_dict should parse PascalCase keys (old format)."""
        row = {
            "Trip_Id": "1001",
            "Trip_Duration": "600",
            "Start_Station_Id": "7000",
            "Start_Time": "2024-06-01 08:30:00",
            "Start_Station_Name": "Union Station",
            "End_Station_Id": "7001",
            "End_Time": "2024-06-01 08:40:00",
            "End_Station_Name": "Spadina Station",
            "Bike_Id": "101",
            "User_Type": "Member",
            "Bike_Model": "classic",
        }
        trip = Trip.from_dict(row)
        assert trip.trip_id == 1001
        assert trip.trip_duration_seconds == 600
        assert trip.start_station_id == 7000
        assert trip.start_time == datetime(2024, 6, 1, 8, 30, 0)
        assert trip.start_station_name == "Union Station"
        assert trip.end_station_id == 7001
        assert trip.end_time == datetime(2024, 6, 1, 8, 40, 0)
        assert trip.end_station_name == "Spadina Station"
        assert trip.bike_id == 101
        assert trip.user_type == "Member"
        assert trip.bike_model == "classic"

    def test_from_dict_snake_case(self) -> None:
        """from_dict should parse snake_case keys (newer format)."""
        row = {
            "trip_id": "2001",
            "trip_duration_seconds": "900",
            "start_station_id": "7000",
            "start_time": "2024-06-01 10:00:00",
            "start_station_name": "Union Station",
            "end_station_id": "7002",
            "end_time": "2024-06-01 10:15:00",
            "end_station_name": "Yorkville Village",
            "bike_id": "404",
            "user_type": "Member",
            "bike_model": "ebike",
        }
        trip = Trip.from_dict(row)
        assert trip.trip_id == 2001
        assert trip.trip_duration_seconds == 900
        assert trip.bike_model == "ebike"

    def test_from_dict_empty_row(self) -> None:
        """from_dict should handle an empty dict gracefully."""
        trip = Trip.from_dict({})
        assert trip.trip_id is None
        assert trip.trip_duration_seconds is None
        assert trip.start_station_name == ""
        assert trip.user_type == ""

    def test_from_dict_none_values(self) -> None:
        """from_dict should handle None values gracefully."""
        row = {
            "Trip_Id": None,
            "Trip_Duration": None,
            "Start_Station_Id": None,
            "Start_Time": None,
            "Start_Station_Name": None,
            "End_Station_Id": None,
            "End_Time": None,
            "End_Station_Name": None,
            "Bike_Id": None,
            "User_Type": None,
            "Bike_Model": None,
        }
        trip = Trip.from_dict(row)
        assert trip.trip_id is None
        assert trip.trip_duration_seconds is None
        assert trip.start_station_name == ""
        assert trip.end_station_name == ""
        assert trip.user_type == ""
        assert trip.bike_model == ""

    def test_from_dict_trip_duration_alias(self) -> None:
        """from_dict should recognize trip_duration as alias for trip_duration_seconds."""
        row = {"trip_duration": "450"}
        trip = Trip.from_dict(row)
        assert trip.trip_duration_seconds == 450
