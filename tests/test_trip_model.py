"""Tests for bikesharetorontobot.models.trip."""

from __future__ import annotations

from datetime import datetime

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

    def test_integral_float_string(self) -> None:
        """Real exports format station IDs as floats: "7130.0" -> 7130."""
        assert _int_or_none("7130.0") == 7130
        assert _int_or_none(" 7130 ") == 7130
        assert _int_or_none("1e3") == 1000

    def test_nan_string(self) -> None:
        assert _int_or_none("nan") is None

    def test_padded_int_string(self) -> None:
        assert _int_or_none("007") == 7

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

    def test_day_first_dates(self) -> None:
        """2016/2017 exports are D/M/YYYY."""
        assert _parse_dt("13/10/2016 0:00", day_first=True) == datetime(
            2016, 10, 13, 0, 0
        )
        assert _parse_dt("13/01/2017 0:00", day_first=True) == datetime(
            2017, 1, 13, 0, 0
        )

    def test_month_first_dates_are_default(self) -> None:
        """2018+ exports are M/D/YYYY."""
        assert _parse_dt("01/13/2018 0:03") == datetime(2018, 1, 13, 0, 3)

    def test_day_first_does_not_break_iso_dates(self) -> None:
        assert _parse_dt("2024-06-01 08:30:00", day_first=True) == datetime(
            2024, 6, 1, 8, 30
        )

    def test_fractional_seconds(self) -> None:
        assert _parse_dt("2024-06-01 08:30:00.500") == datetime(
            2024, 6, 1, 8, 30, 0, 500000
        )

    def test_two_digit_year(self) -> None:
        """2017 Q4 uses ``10/01/17 00:00:01``."""
        assert _parse_dt("10/01/17 00:00:01", month_range=range(10, 13)) == datetime(
            2017, 10, 1, 0, 0, 1
        )

    def test_month_range_resolves_ambiguity(self) -> None:
        """The file's month/quarter decides "10/01/17" (Oct 1 vs 10 Jan)."""
        assert _parse_dt("10/01/17 00:00:01", day_first=True) == datetime(
            2017, 1, 10, 0, 0, 1
        )
        assert _parse_dt(
            "10/01/17 00:00:01", day_first=True, month_range=range(10, 13)
        ) == datetime(2017, 10, 1, 0, 0, 1)
        assert _parse_dt(
            "10/01/17 00:00:01", day_first=False, month_range=range(1, 2)
        ) == datetime(2017, 1, 10, 0, 0, 1)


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

    def test_from_dict_real_2024_row(self) -> None:
        """A real 2024 export row (float-formatted end station ID) parses fully."""
        row = {
            "Trip_Id": "26682740",
            "Trip_Duration": "528",
            "Start_Station_Id": "7041",
            "Start_Time": "2024-01-01 00:00:08",
            "Start_Station_Name": "Edward St / Yonge St",
            "End_Station_Id": "7130.0",
            "End_Time": "2024-01-01 00:08:56",
            "End_Station_Name": "Davenport Rd / Bedford Rd",
            "Bike_Id": "7855",
            "User_Type": "Casual",
            "Bike_Model": "EFIT G5",
        }
        trip = Trip.from_dict(row)
        assert trip.trip_id == 26682740
        assert trip.trip_duration_seconds == 528
        assert trip.start_station_id == 7041
        assert trip.end_station_id == 7130
        assert trip.start_time == datetime(2024, 1, 1, 0, 0, 8)
        assert trip.start_station_name == "Edward St / Yonge St"
        assert trip.end_station_name == "Davenport Rd / Bedford Rd"
        assert trip.user_type == "Casual"
        assert trip.bike_model == "EFIT G5"

    def test_from_dict_2017_legacy_schema(self) -> None:
        """2017 CSVs use ``from_station_*`` / ``trip_start_time`` names."""
        row = {
            "trip_id": "712382",
            "trip_start_time": "13/01/2017 0:00",
            "trip_stop_time": "13/01/2017 0:03",
            "trip_duration_seconds": "223",
            "from_station_id": "7051",
            "from_station_name": "Wellesley St E / Yonge St Green P",
            "to_station_id": "7089",
            "to_station_name": "Church St  / Wood St",
            "user_type": "Member",
        }
        trip = Trip.from_dict(row, day_first=True)
        assert trip.trip_id == 712382
        assert trip.trip_duration_seconds == 223
        assert trip.start_station_id == 7051
        assert trip.start_station_name == "Wellesley St E / Yonge St Green P"
        assert trip.end_station_id == 7089
        assert trip.end_station_name == "Church St  / Wood St"
        assert trip.start_time == datetime(2017, 1, 13, 0, 0)
        assert trip.end_time == datetime(2017, 1, 13, 0, 3)

    def test_from_dict_2019_spaced_headers(self) -> None:
        """2019–2023 CSVs use headers with spaces ('Trip  Duration')."""
        row = {
            "Trip Id": "4581278",
            "Trip  Duration": "1547",
            "Start Station Id": "7021",
            "Start Time": "01/01/2019 00:08",
            "Start Station Name": "Bay St / Albert St",
            "End Station Id": "7233",
            "End Time": "01/01/2019 00:33",
            "End Station Name": "King / Cowan Ave - SMART",
            "Bike Id": "1296",
            "User Type": "Annual Member",
        }
        trip = Trip.from_dict(row)
        assert trip.trip_id == 4581278
        assert trip.trip_duration_seconds == 1547
        assert trip.start_station_id == 7021
        assert trip.end_station_id == 7233
        assert trip.start_time == datetime(2019, 1, 1, 0, 8)
        assert trip.end_time == datetime(2019, 1, 1, 0, 33)
        assert trip.bike_id == 1296
        assert trip.user_type == "Annual Member"
