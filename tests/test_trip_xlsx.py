"""Tests for the XLSX (2014–2016) ridership loader."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import patch

import pytest

openpyxl = pytest.importorskip("openpyxl")

from bikesharetorontobot.models.trip import Trip  # noqa: E402
from bikesharetorontobot.services.trip_service import (  # noqa: E402
    UnsupportedDatasetError,
    _load_ridership_xlsx,
    load_ridership,
)

TRIPS_2016_HEADER = [
    "trip_id",
    "trip_start_time",
    "trip_stop_time",
    "trip_duration_seconds",
    "from_station_name",
    "to_station_name",
    "user_type",
]


def _write_workbook(path, sheets) -> None:
    """Write an XLSX file with the given ``[(sheet_name, rows), ...]``."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets:
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
    wb.save(path)


def _trip_row(trip_id: int, when: datetime) -> list:
    return [
        trip_id,
        when,
        when,
        600,
        "Dundas St E / Regent Park Blvd",
        "Danforth Ave / Ellerbeck St",
        "Member",
    ]


class TestTwoSheetWorkbook:
    """The 2016 workbook has one sheet per quarter."""

    def test_reads_every_sheet(self, tmp_path) -> None:
        path = tmp_path / "bikeshare-ridership-2016.xlsx"
        _write_workbook(
            path,
            [
                (
                    "tor_trips_2016_Q3 ",
                    [TRIPS_2016_HEADER, _trip_row(1, datetime(2016, 7, 1, 8, 0))],
                ),
                (
                    "tor_trips_2016_Q4",
                    [TRIPS_2016_HEADER, _trip_row(2, datetime(2016, 11, 1, 9, 0))],
                ),
            ],
        )

        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            trips = load_ridership(2016, download_if_missing=False)

        assert len(trips) == 2
        assert {t.trip_id for t in trips} == {1, 2}
        assert all(isinstance(t, Trip) for t in trips)

    def test_2016_column_aliases_are_mapped(self, tmp_path) -> None:
        """``trip_start_time`` / ``from_station_name`` must reach the model."""
        path = tmp_path / "bikeshare-ridership-2016.xlsx"
        _write_workbook(
            path,
            [
                (
                    "tor_trips_2016_Q3 ",
                    [
                        TRIPS_2016_HEADER,
                        _trip_row(53279, datetime(2016, 7, 1, 8, 0)),
                    ],
                )
            ],
        )

        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            trips = load_ridership(2016, download_if_missing=False)

        trip = trips[0]
        assert trip.trip_id == 53279
        assert trip.trip_duration_seconds == 600
        assert trip.start_time == datetime(2016, 7, 1, 8, 0)
        assert trip.end_time == datetime(2016, 7, 1, 8, 0)
    def test_max_rows_is_spread_over_sheets(self, tmp_path) -> None:
        """A cap of 2 over 2 sheets takes one row from each quarter."""
        path = tmp_path / "bikeshare-ridership-2016.xlsx"
        _write_workbook(
            path,
            [
                (
                    "tor_trips_2016_Q3 ",
                    [
                        TRIPS_2016_HEADER,
                        _trip_row(1, datetime(2016, 7, 1, 8, 0)),
                        _trip_row(2, datetime(2016, 7, 2, 8, 0)),
                    ],
                ),
                (
                    "tor_trips_2016_Q4",
                    [
                        TRIPS_2016_HEADER,
                        _trip_row(3, datetime(2016, 11, 1, 8, 0)),
                        _trip_row(4, datetime(2016, 11, 2, 8, 0)),
                    ],
                ),
            ],
        )

        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            trips = load_ridership(2016, download_if_missing=False, max_rows=2)

        assert [t.trip_id for t in trips] == [1, 3]

    def test_non_trip_sheets_are_skipped(self, tmp_path) -> None:
        """Worksheets like 'Station Key' must not produce bogus trips."""
        path = tmp_path / "bikeshare-ridership-2016.xlsx"
        _write_workbook(
            path,
            [
                (
                    "Station Key",
                    [
                        ["Terminal", "Station", "Latitude", "Longitude"],
                        [7000, "Union Station", 43.6453, -79.3806],
                    ],
                ),
                (
                    "tor_trips_2016_Q3 ",
                    [TRIPS_2016_HEADER, _trip_row(1, datetime(2016, 7, 1, 8, 0))],
                ),
            ],
        )

        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            trips = load_ridership(2016, download_if_missing=False)

        assert [t.trip_id for t in trips] == [1]


class TestTextTimestamps:
    """The 2016 workbook mixes real datetimes with D/M/YYYY text cells."""

    def test_text_timestamps_are_read_day_first(self, tmp_path) -> None:
        path = tmp_path / "bikeshare-ridership-2016.xlsx"
        _write_workbook(
            path,
            [
                (
                    "tor_trips_2016_Q4",
                    [
                        TRIPS_2016_HEADER,
                        [
                            513672,
                            "13/10/2016 0:00",
                            "13/10/2016 0:06",
                            389,
                            "Bay St / Wellesley St W",
                            "Queen St W / York St (City Hall)",
                            "Member",
                        ],
                    ],
                )
            ],
        )

        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            trips = load_ridership(2016, download_if_missing=False)

        assert trips[0].start_time == datetime(2016, 10, 13, 0, 0)
        assert trips[0].end_time == datetime(2016, 10, 13, 0, 6)


class TestAggregateWorkbook:
    """The 2014/2015 workbook is an aggregate OD matrix, not trip records."""

    def test_matrix_sheet_raises(self, tmp_path) -> None:
        path = tmp_path / "bikeshare-ridership-2014-2015.xlsx"
        _write_workbook(
            path,
            [
                (
                    "2014-10 Trips",
                    [
                        ["2014-10"],
                        ["Start Terminal", "End Terminal", "Casual", "Registered", "Total"],
                        [7000, 7000, 7, 24, 31],
                    ],
                )
            ],
        )

        with pytest.raises(UnsupportedDatasetError, match="origin-destination"):
            _load_ridership_xlsx(path)

    def test_load_ridership_propagates_the_error(self, tmp_path) -> None:
        path = tmp_path / "bikeshare-ridership-2014-2015.xlsx"
        _write_workbook(
            path,
            [
                (
                    "2014-10 Trips",
                    [
                        ["Start Terminal", "End Terminal", "Casual", "Registered", "Total"],
                        [7000, 7000, 7, 24, 31],
                    ],
                )
            ],
        )

        with patch("bikesharetorontobot.services.trip_service.DATA_DIR", tmp_path):
            with pytest.raises(UnsupportedDatasetError):
                load_ridership(2014, download_if_missing=False)
