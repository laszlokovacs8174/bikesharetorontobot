"""Tests for bikesharetorontobot.services.trip_service."""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from bikesharetorontobot.models.trip import Trip
from bikesharetorontobot.services.trip_service import (
    _ci_get,
    _parse_csv_from_zip,
    load_ridership,
    ridership_summary,
    TripSummary,
)


class TestCiGet:
    """Tests for the internal _ci_get helper."""

    def test_exact_match(self) -> None:
        """_ci_get should find exact keys first."""
        d = {"Trip_Duration": "600", "trip_duration": "500"}
        assert _ci_get(d, "Trip_Duration", "trip_duration") == "600"

    def test_case_insensitive(self) -> None:
        """_ci_get should find keys case-insensitively."""
        d = {"trip_duration": "600"}
        assert _ci_get(d, "Trip_Duration") == "600"

    def test_missing_key(self) -> None:
        """_ci_get should return None when no keys match."""
        assert _ci_get({}, "Missing") is None

    def test_prefers_first(self) -> None:
        """_ci_get should return the first matching value."""
        d = {"A": "1", "b": "2"}
        assert _ci_get(d, "A", "b") == "1"


class TestRidershipSummary:
    """Tests for ridership_summary."""

    def test_empty_trips(self) -> None:
        """Empty trips should return zero summary."""
        summary = ridership_summary([])
        assert summary.total_trips == 0
        assert summary.members == 0
        assert summary.casual == 0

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
