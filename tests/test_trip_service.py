"""Tests for bikesharetorontobot.services.trip_service."""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from bikesharetorontobot.models.trip import Trip
from bikesharetorontobot.services.trip_service import (
    _member_month_range,
    _parse_csv_from_zip,
    iter_ridership,
    load_ridership,
    ridership_summary,
)

# ── Helpers ─────────────────────────────────────────────────────


def _trip_row(trip_id: int, duration: int = 600) -> dict:
    """A trip row shaped like the real 2024 export (float-formatted IDs)."""
    return {
        "Trip_Id": str(trip_id),
        "Trip_Duration": str(duration),
        "Start_Station_Id": "7041",
        "Start_Time": "2024-06-01 08:30:00",
        "Start_Station_Name": "Union Station",
        "End_Station_Id": "7130.0",
        "End_Time": "2024-06-01 08:40:00",
        "End_Station_Name": "Davenport Rd / Bedford Rd",
        "Bike_Id": "7855",
        "User_Type": "Member",
        "Bike_Model": "EFIT G5",
    }


def _write_zip(path: Path, members: dict[str, list[dict]]) -> None:
    """Write a zip archive containing one CSV per member entry."""
    with zipfile.ZipFile(path, "w") as zf:
        for name, rows in members.items():
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
            zf.writestr(name, buf.getvalue())


def _write_monthly_archive(tmp_path: Path, n_members: int = 12) -> Path:
    """Create a 2025-style archive with one CSV per month, 2 trips each."""
    path = tmp_path / "bikeshare-ridership-2025.zip"
    members: dict[str, list[dict]] = {}
    trip_id = 1
    for month in range(1, n_members + 1):
        rows = []
        for _ in range(2):
            rows.append(_trip_row(trip_id))
            trip_id += 1
        members[f"bikeshare_2025_{month:02d}.csv"] = rows
    _write_zip(path, members)
    return path


class TestRidershipSummary:
    """Tests for ridership_summary."""

    def test_empty_trips(self) -> None:
        """Empty trips should return zero summary."""
        summary = ridership_summary([])
        assert summary.total_trips == 0
        assert summary.members == 0
        assert summary.casual == 0
        assert summary.unknown == 0

    def test_mixed_users(self, sample_trip_dicts) -> None:
        """Summary should count members and casuals correctly."""
        trips = [Trip.from_dict(r) for r in sample_trip_dicts]
        summary = ridership_summary(trips)
        assert summary.total_trips == 3
        assert summary.members == 2  # 1001, 1003
        assert summary.casual == 1   # 1002

    def test_average_duration(self, sample_trip_dicts) -> None:
        """Summary should calculate average duration."""
        trips = [Trip.from_dict(r) for r in sample_trip_dicts]
        summary = ridership_summary(trips)
        # Durations: 600 + 1200 + 300 = 2100 / 3 = 700
        assert summary.avg_duration_seconds == 700.0
        # 700 / 60 = 11.666..., rounded to 1dp = 11.7
        assert summary.avg_duration_minutes == 11.7

    def test_summary_dict_access(self, sample_trip_dicts) -> None:
        """TripSummary should support both dict and attribute access."""
        trips = [Trip.from_dict(r) for r in sample_trip_dicts]
        summary = ridership_summary(trips)
        assert summary["total_trips"] == 3
        assert summary.total_trips == 3

    def test_summary_no_durations(self) -> None:
        """Trips without durations should have 0 avg."""
        trips = [Trip(trip_id=1, user_type="Member"), Trip(trip_id=2, user_type="Casual")]
        summary = ridership_summary(trips)
        assert summary.total_trips == 2
        assert summary.members == 1
        assert summary.casual == 1
        assert summary.avg_duration_seconds == 0.0


class TestUserTypeClassification:
    """The portal has used several user-type labels over the years."""

    def test_annual_member_counts_as_member(self) -> None:
        """2018–2021 files label members 'Annual Member'."""
        trips = [
            Trip(trip_id=1, user_type="Annual Member"),
            Trip(trip_id=2, user_type="Member"),
        ]
        summary = ridership_summary(trips)
        assert summary.members == 2
        assert summary.casual == 0

    def test_casual_member_counts_as_casual(self) -> None:
        """2022–2023 files label casual riders 'Casual Member'."""
        trips = [
            Trip(trip_id=1, user_type="Casual Member"),
            Trip(trip_id=2, user_type="Casual"),
        ]
        summary = ridership_summary(trips)
        assert summary.casual == 2
        assert summary.members == 0

    def test_unknown_types_are_counted_not_dropped(self) -> None:
        """Members + casual + unknown must always equal total_trips."""
        trips = [
            Trip(trip_id=1, user_type="Member"),
            Trip(trip_id=2, user_type=""),
            Trip(trip_id=3, user_type="Staff"),
        ]
        summary = ridership_summary(trips)
        assert summary.members == 1
        assert summary.casual == 0
        assert summary.unknown == 2
        assert summary.members + summary.casual + summary.unknown == 3


class TestParseCsvFromZip:
    """Tests for _parse_csv_from_zip."""

    def test_parse_simple_csv(self, tmp_path) -> None:
        """Should parse a CSV from a zip file."""
        csv_content = "Trip_Id,Duration\n1001,600\n1002,1200\n"
        zip_path = tmp_path / "test.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("trips.csv", csv_content)

        result = _parse_csv_from_zip(zip_path)
        assert len(result) == 2
        assert result[0]["Trip_Id"] == "1001"
        assert result[1]["Duration"] == "1200"

    def test_empty_zip(self, tmp_path) -> None:
        """A zip without CSV should return empty list."""
        zip_path = tmp_path / "empty.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("readme.txt", "no csv here")

        result = _parse_csv_from_zip(zip_path)
        assert result == []


class TestLoadRidership:
    """Tests for load_ridership."""

    def test_unknown_year(self) -> None:
        """Unknown year should raise ValueError."""
        with pytest.raises(ValueError, match="Unknown year"):
            load_ridership(1999, download_if_missing=False)

    def test_file_not_found_no_download(self) -> None:
        """Missing file with download_if_missing=False should return empty list."""
        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", Path("/nonexistent")):
            result = load_ridership(2025, download_if_missing=False)
            assert result == []

    def test_file_not_found_download_fails(self) -> None:
        """Missing file where download returns None should return empty list."""
        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR",
            Path("/nonexistent"),
        ):
            with patch(
                "bikesharetorontobot.services.trip_service.download_ridership_data",
                return_value=None,
            ):
                result = load_ridership(2025, download_if_missing=True)
                assert result == []

    def test_load_from_zip(self, tmp_path, sample_trip_dicts) -> None:
        """Should load trips from a zip file."""
        # Create a zip with CSV
        fieldnames = list(sample_trip_dicts[0].keys())
        csv_content = io.StringIO()
        writer = csv.DictWriter(csv_content, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(sample_trip_dicts)
        csv_text = csv_content.getvalue()

        zip_path = tmp_path / "bikeshare-ridership-2025.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("trips.csv", csv_text)

        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR",
            tmp_path,
        ):
            trips = load_ridership(2025, download_if_missing=False)
            assert len(trips) == 3
            assert all(isinstance(t, Trip) for t in trips)
            assert trips[0].trip_id == 1001
            assert trips[0].user_type == "Member"

    def test_load_with_max_rows(self, tmp_path, sample_trip_dicts) -> None:
        """max_rows should limit returned trips."""
        fieldnames = list(sample_trip_dicts[0].keys())
        csv_content = io.StringIO()
        writer = csv.DictWriter(csv_content, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(sample_trip_dicts)
        csv_text = csv_content.getvalue()

        zip_path = tmp_path / "bikeshare-ridership-2025.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("trips.csv", csv_text)

        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR",
            tmp_path,
        ):
            trips = load_ridership(2025, download_if_missing=False, max_rows=2)
            assert len(trips) == 2

    def test_unsupported_suffix_returns_empty_list(self, tmp_path) -> None:
        """An unknown file suffix should return [] (not None)."""
        (tmp_path / "weird.csv").write_text("a,b\n1,2\n")
        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path
        ), patch(
            "bikesharetorontobot.services.trip_service.YEAR_FILES",
            {2025: "weird.csv"},
        ):
            assert load_ridership(2025, download_if_missing=False) == []

    def test_real_2024_row_schema(self, tmp_path) -> None:
        """The 2024 export uses float-formatted station IDs and 'EFIT G5'."""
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
        path = tmp_path / "bikeshare-ridership-2024.zip"
        _write_zip(path, {"bikeshare-ridership-2024.csv": [row]})

        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path
        ):
            trips = load_ridership(2024, download_if_missing=False)

        assert len(trips) == 1
        trip = trips[0]
        assert trip.trip_id == 26682740
        assert trip.start_station_id == 7041
        assert trip.end_station_id == 7130  # "7130.0" must not be dropped
        assert trip.start_time == datetime(2024, 1, 1, 0, 0, 8)
        assert trip.end_time == datetime(2024, 1, 1, 0, 8, 56)
        assert trip.user_type == "Casual"
        assert trip.bike_model == "EFIT G5"


class TestMemberMonthRange:
    """Month/quarter hints derived from archive member filenames."""

    def test_quarter_names(self) -> None:
        assert _member_month_range("2017 Data/Bikeshare Ridership (2017 Q1).csv") == range(1, 4)
        assert _member_month_range("2017 Data/Bikeshare Ridership (2017 Q4).csv") == range(10, 13)
        assert _member_month_range("Bike Share Toronto Ridership_Q2 2018.csv") == range(4, 7)

    def test_monthly_names(self) -> None:
        assert _member_month_range("2020-01.csv") == range(1, 2)
        assert _member_month_range("Bike share ridership 2021-12.csv") == range(12, 13)
        assert _member_month_range("bikeshare_2025_07.csv") == range(7, 8)

    def test_yearly_names_have_no_hint(self) -> None:
        assert _member_month_range("bikeshare-ridership-2024.csv") is None
        assert _member_month_range("bikeshare-ridership-2026.csv") is None


class TestMultiFileArchives:
    """Regression tests for archives holding more than one CSV."""

    def test_reads_every_csv_in_archive(self, tmp_path) -> None:
        """All monthly files must be read, not just the first one."""
        _write_monthly_archive(tmp_path)

        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path
        ):
            trips = load_ridership(2025, download_if_missing=False)

        assert len(trips) == 24  # 12 months x 2 trips
        assert {t.trip_id for t in trips} == set(range(1, 25))

    def test_members_are_read_in_chronological_order(self, tmp_path) -> None:
        """The real 2025 archive lists December first; sorting fixes that."""
        path = tmp_path / "bikeshare-ridership-2025.zip"
        _write_zip(
            path,
            {
                "bikeshare_2025_12.csv": [_trip_row(120)],
                "bikeshare_2025_01.csv": [_trip_row(10)],
            },
        )

        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path
        ):
            trips = load_ridership(2025, download_if_missing=False)

        assert [t.trip_id for t in trips] == [10, 120]

    def test_max_rows_is_spread_across_members(self, tmp_path) -> None:
        """A cap of 12 over 12 files samples one trip from each month."""
        _write_monthly_archive(tmp_path)

        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path
        ):
            trips = load_ridership(2025, download_if_missing=False, max_rows=12)

        assert len(trips) == 12
        # first trip of each month (ids 1, 3, 5, ...), not 12 January trips
        assert [t.trip_id for t in trips] == [1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23]

    def test_parse_csv_from_zip_reads_all_members(self, tmp_path) -> None:
        """The low-level helper also reads every CSV member."""
        path = tmp_path / "archive.zip"
        _write_zip(path, {"a.csv": [_trip_row(1)], "b.csv": [_trip_row(2)]})

        rows = _parse_csv_from_zip(path)

        assert [r["Trip_Id"] for r in rows] == ["1", "2"]

    def test_archive_without_csv_returns_no_rows(self, tmp_path) -> None:
        """A zip with no CSV should yield no rows (and not raise)."""
        path = tmp_path / "empty.zip"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("readme.txt", "no csv here")

        assert _parse_csv_from_zip(path) == []
        assert list(_parse_csv_from_zip(path)) == []

    def test_2019_spaced_headers_are_read_from_archive(self, tmp_path) -> None:
        """2019–2023 CSVs use 'Trip Id' / 'Trip  Duration' headers."""
        row = {
            "Trip Id": "1",
            "Trip  Duration": "1547",
            "Start Station Id": "7021",
            "Start Time": "01/13/2019 00:08",
            "Start Station Name": "Bay St / Albert St",
            "End Station Id": "7233",
            "End Time": "01/13/2019 00:33",
            "End Station Name": "King / Cowan Ave - SMART",
            "Bike Id": "1296",
            "User Type": "Annual Member",
        }
        path = tmp_path / "bikeshare-ridership-2019.zip"
        _write_zip(
            path,
            {
                "2019-Q1.csv": [row],
                "2019-Q2.csv": [dict(row, **{"Trip Id": "2"})],
            },
        )

        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path
        ):
            trips = load_ridership(2019, download_if_missing=False)

        assert [t.trip_id for t in trips] == [1, 2]
        assert trips[0].trip_duration_seconds == 1547
        assert trips[0].start_time == datetime(2019, 1, 13, 0, 8)
        assert trips[0].start_station_name == "Bay St / Albert St"
        assert trips[0].user_type == "Annual Member"

    def test_2017_quarters_use_their_own_date_order(self, tmp_path) -> None:
        """2017 Q1–Q3 are D/M/YYYY, but Q4 is M/D/YY ("10/01/17")."""
        q1 = {
            "trip_id": "1",
            "trip_start_time": "13/01/2017 0:00",
            "trip_stop_time": "13/01/2017 0:03",
            "trip_duration_seconds": "180",
            "from_station_name": "A",
            "to_station_name": "B",
            "user_type": "Member",
        }
        q4 = dict(q1, trip_id="2", trip_start_time="10/01/17 00:00:01",
                  trip_stop_time="10/01/17 00:05:00")

        path = tmp_path / "bikeshare-ridership-2017.zip"
        _write_zip(
            path,
            {
                "2017 Data/Bikeshare Ridership (2017 Q1).csv": [q1],
                "2017 Data/Bikeshare Ridership (2017 Q4).csv": [q4],
            },
        )

        with patch(
            "bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path
        ):
            trips = load_ridership(2017, download_if_missing=False)

        assert [t.start_time for t in trips] == [
            datetime(2017, 1, 13, 0, 0),
            datetime(2017, 10, 1, 0, 0, 1),
        ]


class TestIterRidership:
    """Streaming loader: same trips as load_ridership, yielded lazily."""

    def test_matches_load_ridership(self, tmp_path, sample_trip_dicts) -> None:
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf, fieldnames=list(sample_trip_dicts[0].keys())
        )
        writer.writeheader()
        writer.writerows(sample_trip_dicts)
        path = tmp_path / "bikeshare-ridership-2025.zip"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("trips.csv", buf.getvalue())

        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            streamed = list(iter_ridership(2025, download_if_missing=False))
            loaded = load_ridership(2025, download_if_missing=False)

        assert [t.trip_id for t in streamed] == [t.trip_id for t in loaded]
        assert [t.start_station_id for t in streamed] == [
            t.start_station_id for t in loaded
        ]

    def test_is_lazy(self, tmp_path) -> None:
        _write_monthly_archive(tmp_path)
        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            generator = iter_ridership(2025, download_if_missing=False)
            first = next(generator)
        assert first.trip_id == 1

    def test_max_rows_matches_load_ridership(self, tmp_path) -> None:
        _write_monthly_archive(tmp_path)
        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            trips = list(iter_ridership(2025, download_if_missing=False, max_rows=12))
        assert [t.trip_id for t in trips] == [1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23]

    def test_unknown_year_raises_on_iteration(self) -> None:
        generator = iter_ridership(1999, download_if_missing=False)
        with pytest.raises(ValueError, match="Unknown year"):
            list(generator)

    def test_missing_file_yields_nothing(self, tmp_path) -> None:
        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            assert list(iter_ridership(2025, download_if_missing=False)) == []
