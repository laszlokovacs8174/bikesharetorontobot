"""Tests for bikesharetorontobot.services.history_service."""

from __future__ import annotations

import gzip
import json
from datetime import date, datetime, timezone

from bikesharetorontobot.models.station import Station
from bikesharetorontobot.services.history_service import (
    HistoryWriter,
    SnapshotRecorder,
    load_history,
    local_day_start_utc,
    source_rank,
)


def _station(
    station_id: str = "7000",
    bikes: int = 5,
    docks: int = 5,
    online: bool = True,
    ebikes: int = 1,
) -> Station:
    return Station(
        station_id=station_id,
        name=f"Station {station_id}",
        num_bikes_available=bikes,
        num_docks_available=docks,
        num_ebike=ebikes,
        is_installed=online,
        is_renting=online,
        is_returning=online,
    )


def _read_day(path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _write_day(directory, day: str, payload: dict) -> None:
    path = directory / f"{day}.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({day: payload}, fh)


class TestSnapshotRecorder:
    """Hourly bucketing and per-day persistence."""

    def test_buckets_by_local_hour(self, tmp_path) -> None:
        recorder = SnapshotRecorder(tmp_path)
        stations = {"7000": _station(bikes=5, docks=0, ebikes=2)}

        recorder.add(stations, datetime(2026, 1, 5, 14, 0))
        recorder.add(stations, datetime(2026, 1, 5, 14, 30))
        assert recorder.pending_hours == 1

        written = recorder.flush(datetime(2026, 1, 5, 15, 0))
        assert len(written) == 1
        assert written[0].endswith("2026-01-05.json.gz")
        bucket = _read_day(written[0])["2026-01-05"]["14"]["7000"]
        # [samples, full, empty, offline, sum_bikes, sum_docks, sum_ebikes]
        assert bucket == [2, 2, 0, 0, 10, 0, 4]
        assert recorder.pending_hours == 0

    def test_empty_and_offline_are_counted(self, tmp_path) -> None:
        recorder = SnapshotRecorder(tmp_path)
        stations = {
            "7000": _station(bikes=0, docks=8),
            "7001": _station("7001", online=False),
        }
        recorder.add(stations, datetime(2026, 1, 5, 9, 0))
        path = recorder.flush(datetime(2026, 1, 5, 10, 0))[0]
        bucket = _read_day(path)["2026-01-05"]["09"]

        assert bucket["7000"][1:4] == [0, 1, 0]  # not full, empty, online
        assert bucket["7001"][1:4] == [0, 0, 1]  # offline: no full/empty

    def test_hour_rollover_creates_separate_buckets(self, tmp_path) -> None:
        recorder = SnapshotRecorder(tmp_path)
        recorder.add({"7000": _station()}, datetime(2026, 1, 5, 14, 59))
        recorder.add({"7000": _station()}, datetime(2026, 1, 5, 15, 0))
        assert recorder.pending_hours == 2

        path = recorder.flush(datetime(2026, 1, 5, 16, 0))[0]
        day_payload = _read_day(path)["2026-01-05"]
        hours = sorted(key for key in day_payload if key != "sources")
        assert hours == ["14", "15"]
        assert day_payload["sources"] == {"14": "record", "15": "record"}

    def test_in_progress_hour_needs_include_current(self, tmp_path) -> None:
        recorder = SnapshotRecorder(tmp_path)
        recorder.add({"7000": _station()}, datetime(2026, 1, 5, 14, 10))
        assert recorder.flush(datetime(2026, 1, 5, 14, 30)) == []
        assert recorder.pending_hours == 1

        written = recorder.flush(datetime(2026, 1, 5, 14, 30), include_current=True)
        assert len(written) == 1
        assert recorder.pending_hours == 0

    def test_merges_with_existing_day_file(self, tmp_path) -> None:
        recorder = SnapshotRecorder(tmp_path)
        recorder.add({"7000": _station()}, datetime(2026, 1, 5, 14, 0))
        recorder.flush(datetime(2026, 1, 5, 15, 0))
        recorder.add({"7000": _station()}, datetime(2026, 1, 5, 15, 0))
        path = recorder.flush(datetime(2026, 1, 5, 16, 0))[0]

        day_payload = _read_day(path)["2026-01-05"]
        hours = sorted(key for key in day_payload if key != "sources")
        assert hours == ["14", "15"]

    def test_accepts_iterable_of_stations(self, tmp_path) -> None:
        recorder = SnapshotRecorder(tmp_path)
        recorder.add([_station(), _station("7001")], datetime(2026, 1, 5, 9, 0))
        path = recorder.flush(datetime(2026, 1, 5, 10, 0))[0]
        assert set(_read_day(path)["2026-01-05"]["09"]) == {"7000", "7001"}

    def test_nothing_to_flush_returns_empty_list(self, tmp_path) -> None:
        recorder = SnapshotRecorder(tmp_path)
        assert recorder.flush(datetime(2026, 1, 5, 10, 0)) == []


class TestLoadHistory:
    """Reading day files back into per-station saturation statistics."""

    def test_missing_directory_is_empty(self, tmp_path) -> None:
        summary = load_history(tmp_path / "does-not-exist")
        assert summary.stations == {}
        assert summary.days_with_data == 0
        assert summary.first_date is None
        assert summary.last_date is None

    def test_round_trip_from_recorder(self, tmp_path) -> None:
        recorder = SnapshotRecorder(tmp_path)
        full = {"7000": _station(bikes=5, docks=0)}
        mixed = {"7000": _station(bikes=5, docks=5)}
        empty = {"7001": _station("7001", bikes=0, docks=8)}
        offline = {"7001": _station("7001", bikes=0, docks=0, online=False)}
        for _ in range(2):
            recorder.add(full, datetime(2026, 1, 5, 14, 0))
            recorder.add(empty, datetime(2026, 1, 5, 14, 0))
        for _ in range(2):
            recorder.add(mixed, datetime(2026, 1, 5, 15, 0))
            recorder.add(offline, datetime(2026, 1, 5, 15, 0))
        recorder.flush(datetime(2026, 1, 5, 16, 0))

        summary = load_history(tmp_path)
        assert summary.days_with_data == 1
        assert summary.first_date == date(2026, 1, 5)
        assert summary.last_date == date(2026, 1, 5)

        station_a = summary.stations["7000"]
        assert station_a.samples == 4
        assert station_a.full_pct == 50.0
        assert station_a.empty_pct == 0.0
        assert station_a.offline_pct == 0.0
        assert station_a.mean_docks == 2.5
        assert station_a.saturation_pct == 50.0

        station_b = summary.stations["7001"]
        assert station_b.samples == 4
        assert station_b.empty_pct == 50.0
        assert station_b.offline_pct == 50.0
        assert station_b.saturation_pct == 50.0

    def test_date_range_filters_day_files(self, tmp_path) -> None:
        day_one = {"14": {"7000": [1, 1, 0, 0, 1, 0, 0]}}
        day_two = {"14": {"7000": [3, 0, 0, 0, 9, 6, 0]}}
        _write_day(tmp_path, "2026-01-05", day_one)
        _write_day(tmp_path, "2026-01-06", day_two)

        summary = load_history(
            tmp_path, start=date(2026, 1, 6), end=date(2026, 1, 6)
        )
        assert summary.days_with_data == 1
        assert summary.first_date == date(2026, 1, 6)
        assert summary.stations["7000"].samples == 3

    def test_corrupt_day_file_is_skipped(self, tmp_path, capsys) -> None:
        _write_day(tmp_path, "2026-01-05", {"14": {"7000": [2, 1, 0, 0, 4, 4, 0]}})
        (tmp_path / "2026-01-06.json.gz").write_bytes(b"not gzip at all")

        summary = load_history(tmp_path)
        assert summary.days_with_data == 1
        assert summary.stations["7000"].samples == 2
        assert (
            "[WARN] Skipping unreadable station history file"
            in capsys.readouterr().out
        )

    def test_malformed_payloads_are_tolerated(self, tmp_path) -> None:
        _write_day(
            tmp_path,
            "2026-01-05",
            {
                "14": {
                    "7000": [2, 1, 0, 0, 4, 4, 0],
                    "7001": "bad",
                    "7002": [1, 0, 0, 0],  # too short
                },
                "15": "bad bucket",
            },
        )
        summary = load_history(tmp_path)
        assert set(summary.stations) == {"7000"}

    def test_day_file_with_mismatched_key_is_ignored(self, tmp_path) -> None:
        with gzip.open(tmp_path / "2026-01-05.json.gz", "wt", encoding="utf-8") as fh:
            json.dump({"2026-01-04": {"14": {"7000": [1, 0, 0, 0, 0, 0, 0]}}}, fh)
        summary = load_history(tmp_path)
        assert summary.days_with_data == 0
        assert summary.stations == {}

    def test_sources_key_is_ignored(self, tmp_path) -> None:
        day_payload = {
            "2026-01-05": {
                "14": {"7000": [2, 1, 0, 0, 8, 2, 0]},
                "sources": {"14": "snapshots"},
            }
        }
        with gzip.open(tmp_path / "2026-01-05.json.gz", "wt", encoding="utf-8") as fh:
            json.dump(day_payload, fh)

        summary = load_history(tmp_path)
        assert set(summary.stations) == {"7000"}
        assert summary.stations["7000"].samples == 2


def _bucket(**values: int) -> dict[str, list[int]]:
    defaults = dict(
        samples=1, full=0, empty=0, offline=0, bikes=0, docks=0, ebikes=0
    )
    defaults.update(values)
    return {
        "7000": [
            defaults["samples"],
            defaults["full"],
            defaults["empty"],
            defaults["offline"],
            defaults["bikes"],
            defaults["docks"],
            defaults["ebikes"],
        ]
    }


class TestHistoryWriter:
    """Source precedence and day-file merging."""

    def test_source_ranks_are_ordered(self) -> None:
        assert source_rank("record") > source_rank("parquet:live")
        assert source_rank("parquet:live") > source_rank("snapshots")
        assert source_rank("snapshots") > source_rank("parquet:history")
        assert source_rank("parquet:history") > source_rank("parquet:live_citybikes")
        assert source_rank("parquet:live_citybikes") > source_rank("generic")
        assert source_rank("something-unknown") == 40

    def test_accepts_into_empty_hour(self, tmp_path) -> None:
        writer = HistoryWriter(tmp_path)
        day = date(2026, 1, 5)
        assert writer.add_hour(day, 14, _bucket(samples=2), "snapshots") is True
        written = writer.flush()
        assert len(written) == 1

        day_payload = _read_day(written[0])["2026-01-05"]
        assert day_payload["14"]["7000"][0] == 2
        assert day_payload["sources"] == {"14": "snapshots"}
        assert writer.accepted_hours == 1
        assert writer.skipped_hours == 0

    def test_higher_precedence_replaces_lower(self, tmp_path) -> None:
        day = date(2026, 1, 5)
        lower = HistoryWriter(tmp_path)
        assert lower.add_hour(day, 14, _bucket(samples=1), "generic") is True
        lower.flush()

        higher = HistoryWriter(tmp_path)
        assert higher.add_hour(day, 14, _bucket(samples=5), "snapshots") is True
        higher.flush()

        day_payload = _read_day(tmp_path / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["14"]["7000"][0] == 5
        assert day_payload["sources"] == {"14": "snapshots"}

    def test_lower_precedence_is_skipped(self, tmp_path) -> None:
        day = date(2026, 1, 5)
        high = HistoryWriter(tmp_path)
        high.add_hour(day, 14, _bucket(samples=5), "snapshots")
        high.flush()

        low = HistoryWriter(tmp_path)
        assert low.add_hour(day, 14, _bucket(samples=1), "generic") is False
        assert low.skipped_hours == 1
        assert low.flush() == []
        day_payload = _read_day(tmp_path / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["14"]["7000"][0] == 5

    def test_equal_precedence_needs_force(self, tmp_path) -> None:
        day = date(2026, 1, 5)
        first = HistoryWriter(tmp_path)
        first.add_hour(day, 14, _bucket(samples=1), "snapshots")
        first.flush()

        second = HistoryWriter(tmp_path)
        assert second.add_hour(day, 14, _bucket(samples=2), "snapshots") is False

        forced = HistoryWriter(tmp_path, force=True)
        assert forced.add_hour(day, 14, _bucket(samples=3), "snapshots") is True
        forced.flush()
        day_payload = _read_day(tmp_path / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["14"]["7000"][0] == 3

    def test_record_hours_are_never_overwritten(self, tmp_path) -> None:
        day = date(2026, 1, 5)
        record = HistoryWriter(tmp_path)
        record.add_hour(day, 14, _bucket(samples=9), "record")
        record.flush()

        for source in ("snapshots", "parquet:live", "generic"):
            writer = HistoryWriter(tmp_path, force=True)
            assert writer.add_hour(day, 14, _bucket(samples=1), source) is False
        day_payload = _read_day(tmp_path / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["14"]["7000"][0] == 9
        assert day_payload["sources"] == {"14": "record"}

    def test_legacy_hours_without_sources_count_as_record(self, tmp_path) -> None:
        """Files written before ``sources`` existed came from the recorder."""
        legacy = {"2026-01-05": {"14": {"7000": [7, 0, 0, 0, 0, 0, 0]}}}
        with gzip.open(tmp_path / "2026-01-05.json.gz", "wt", encoding="utf-8") as fh:
            json.dump(legacy, fh)

        writer = HistoryWriter(tmp_path, force=True)
        assert writer.add_hour(date(2026, 1, 5), 14, _bucket(), "snapshots") is False

    def test_flush_day_writes_and_releases(self, tmp_path) -> None:
        writer = HistoryWriter(tmp_path)
        writer.add_hour(date(2026, 1, 5), 14, _bucket(), "snapshots")
        writer.add_hour(date(2026, 1, 6), 14, _bucket(), "snapshots")

        assert writer.flush_day(date(2026, 1, 5)) is not None
        assert (tmp_path / "2026-01-05.json.gz").exists()
        assert not (tmp_path / "2026-01-06.json.gz").exists()

        writer.flush_day(date(2026, 1, 6))
        assert (tmp_path / "2026-01-06.json.gz").exists()

    def test_dry_run_writes_nothing(self, tmp_path) -> None:
        writer = HistoryWriter(tmp_path, dry_run=True)
        assert writer.add_hour(date(2026, 1, 5), 14, _bucket(), "snapshots") is True
        assert writer.accepted_hours == 1
        assert writer.flush() == []
        assert list(tmp_path.iterdir()) == []


class TestLocalDayStartUtc:
    """Local midnight converted to UTC, including DST offsets."""

    def test_winter_is_est(self) -> None:
        assert local_day_start_utc(date(2026, 1, 5)) == datetime(
            2026, 1, 5, 5, 0, tzinfo=timezone.utc
        )

    def test_summer_is_edt(self) -> None:
        assert local_day_start_utc(date(2026, 7, 1)) == datetime(
            2026, 7, 1, 4, 0, tzinfo=timezone.utc
        )
