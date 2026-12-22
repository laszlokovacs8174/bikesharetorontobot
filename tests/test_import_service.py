"""Tests for bikesharetorontobot.services.import_service."""

from __future__ import annotations

import gzip
import io
import json
import sys
import tarfile
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from bikesharetorontobot.models.station import Station
from bikesharetorontobot.services.history_service import (
    SnapshotRecorder,
    load_history,
)
from bikesharetorontobot.services.import_service import (
    import_sources,
    parse_source_spec,
)


def _utc_ts(year: int, month: int, day: int, hour: int, minute: int = 0) -> int:
    """Unix timestamp for a UTC instant (Toronto is UTC-5 in January)."""
    return int(
        datetime(year, month, day, hour, minute, tzinfo=timezone.utc).timestamp()
    )


def _gbfs_station(
    station_id: str = "7000",
    bikes: int = 5,
    docks: int = 5,
    ebikes: int = 1,
    installed: int = 1,
    renting: int = 1,
) -> dict:
    return {
        "station_id": station_id,
        "num_bikes_available": bikes,
        "num_docks_available": docks,
        "num_bikes_available_types": {
            "mechanical": max(bikes - ebikes, 0),
            "ebike": ebikes,
        },
        "is_installed": installed,
        "is_renting": renting,
    }


def _write_snapshot(directory: Path, timestamp: int, stations: list[dict]) -> Path:
    """Write one ``<unix_ts>.tar.xz`` GBFS station_status snapshot."""
    payload = {
        "last_updated": timestamp,
        "ttl": 10,
        "data": {"stations": stations},
    }
    raw = json.dumps(payload).encode("utf-8")
    info = tarfile.TarInfo(name=f"{timestamp}.json")
    info.size = len(raw)
    path = directory / f"{timestamp}.tar.xz"
    with tarfile.open(path, "w:xz") as archive:
        archive.addfile(info, io.BytesIO(raw))
    return path


def _read_day(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


class TestSnapshotsSource:
    """``snapshots:<dir>`` — <.tar.xz> GBFS station_status archives."""

    def test_aggregates_hour_buckets(self, tmp_path: Path) -> None:
        snapshots = tmp_path / "station_status"
        snapshots.mkdir()
        full = _gbfs_station("7000", bikes=4, docks=0, ebikes=1)
        normal = _gbfs_station("7001", bikes=5, docks=5, ebikes=2)
        normal_7000 = _gbfs_station("7000", bikes=5, docks=5, ebikes=0)
        offline = _gbfs_station(
            "7001", bikes=0, docks=0, ebikes=0, installed=0, renting=0
        )

        # Local 14:00 and 14:10 on 2026-01-05 (UTC 19:00 / 19:10)
        _write_snapshot(snapshots, _utc_ts(2026, 1, 5, 19, 0), [full, normal])
        _write_snapshot(snapshots, _utc_ts(2026, 1, 5, 19, 10), [full, normal])
        # Local 15:00 (UTC 20:00): 7000 normal, 7001 offline
        _write_snapshot(
            snapshots, _utc_ts(2026, 1, 5, 20, 0), [normal_7000, offline]
        )

        out = tmp_path / "history"
        stats = import_sources([f"snapshots:{snapshots}"], out_dir=out)[0]

        assert stats.observations == 6
        assert stats.accepted_hours == 2
        assert stats.skipped_rows == 0
        assert stats.first_date == date(2026, 1, 5)
        assert stats.last_date == date(2026, 1, 5)

        day_payload = _read_day(out / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["sources"] == {"14": "snapshots", "15": "snapshots"}
        # [samples, full, empty, offline, sum_bikes, sum_docks, sum_ebikes]
        assert day_payload["14"]["7000"] == [2, 2, 0, 0, 8, 0, 2]
        assert day_payload["14"]["7001"] == [2, 0, 0, 0, 10, 10, 4]
        assert day_payload["15"]["7001"] == [1, 0, 0, 1, 0, 0, 0]

        summary = load_history(out)
        assert summary.stations["7000"].samples == 3
        assert summary.stations["7000"].full_pct == 66.7
        assert summary.stations["7001"].offline_pct == 33.3

    def test_date_window_skips_files(self, tmp_path: Path) -> None:
        snapshots = tmp_path / "station_status"
        snapshots.mkdir()
        station = _gbfs_station()
        _write_snapshot(snapshots, _utc_ts(2026, 1, 5, 19, 0), [station])
        _write_snapshot(snapshots, _utc_ts(2026, 1, 6, 19, 0), [station])

        out = tmp_path / "history"
        stats = import_sources(
            [f"snapshots:{snapshots}"],
            out_dir=out,
            since=date(2026, 1, 6),
            until=date(2026, 1, 6),
        )[0]

        assert stats.accepted_hours == 1
        assert stats.first_date == date(2026, 1, 6)
        assert not (out / "2026-01-05.json.gz").exists()
        assert (out / "2026-01-06.json.gz").exists()

    def test_corrupt_archive_is_skipped(self, tmp_path: Path, capsys) -> None:
        snapshots = tmp_path / "station_status"
        snapshots.mkdir()
        _write_snapshot(snapshots, _utc_ts(2026, 1, 5, 19, 0), [_gbfs_station()])
        (snapshots / f"{_utc_ts(2026, 1, 5, 19, 5)}.tar.xz").write_bytes(b"not an archive")
        (snapshots / "not-a-timestamp.tar.xz").write_bytes(b"ignored name")

        out = tmp_path / "history"
        stats = import_sources([f"snapshots:{snapshots}"], out_dir=out)[0]

        assert stats.skipped_rows == 1
        assert stats.accepted_hours == 1
        assert "Skipping unreadable snapshot archive" in capsys.readouterr().out


class TestCsvAndJsonlSources:
    """``csv:<file>`` and ``jsonl:<file>`` — generic observation rows."""

    def test_csv_import_aggregates(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "obs.csv"
        csv_path.write_text(
            "timestamp,station_id,num_bikes_available,num_docks_available,"
            "ebike,is_installed,is_renting\n"
            "2026-01-05T19:00:00Z,7000,4,0,1,1,1\n"
            "2026-01-05T19:30:00+00:00,7000,5,5,1,1,1\n"
            f"{_utc_ts(2026, 1, 5, 20, 0)},7000,0,9,0,1,1\n"
            "not-a-timestamp,7000,1,1,0,1,1\n",
            encoding="utf-8",
        )

        out = tmp_path / "history"
        stats = import_sources([f"csv:{csv_path}"], out_dir=out)[0]

        assert stats.observations == 3
        assert stats.skipped_rows == 1
        assert stats.accepted_hours == 2
        day_payload = _read_day(out / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["sources"] == {"14": "generic", "15": "generic"}
        # hour 14: one full (4 bikes / 0 docks) + one normal (5/5)
        assert day_payload["14"]["7000"] == [2, 1, 0, 0, 9, 5, 2]
        # hour 15: empty (0 bikes / 9 docks)
        assert day_payload["15"]["7000"] == [1, 0, 1, 0, 0, 9, 0]
        assert load_history(out).stations["7000"].full_pct == pytest.approx(33.3)

    def test_csv_naive_timestamp_is_utc(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "obs.csv"
        csv_path.write_text(
            "ts,station_id,bikes,docks\n"
            "2026-01-05 19:45:00,7000,3,4\n",
            encoding="utf-8",
        )
        out = tmp_path / "history"
        stats = import_sources([f"csv:{csv_path}"], out_dir=out)[0]
        assert stats.accepted_hours == 1
        day_payload = _read_day(out / "2026-01-05.json.gz")["2026-01-05"]
        assert "14" in day_payload  # UTC 19:45 -> Toronto 14:45 (EST)

    def test_csv_missing_columns_raises(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "bad.csv"
        csv_path.write_text("foo,bar\n1,2\n", encoding="utf-8")
        with pytest.raises(ValueError, match="needs a time column"):
            import_sources([f"csv:{csv_path}"], out_dir=tmp_path / "history")

    def test_csv_unsorted_rows_skipped_with_warning(
        self, tmp_path: Path, capsys
    ) -> None:
        csv_path = tmp_path / "obs.csv"
        csv_path.write_text(
            "ts,station_id,bikes,docks\n"
            f"{_utc_ts(2026, 1, 6, 19, 0)},7000,1,1\n"
            f"{_utc_ts(2026, 1, 5, 19, 0)},7000,1,1\n",
            encoding="utf-8",
        )
        stats = import_sources([f"csv:{csv_path}"], out_dir=tmp_path / "history")[0]
        assert stats.observations == 1
        assert stats.skipped_rows == 1
        assert "not sorted by time" in capsys.readouterr().out

    def test_jsonl_import(self, tmp_path: Path) -> None:
        jsonl_path = tmp_path / "obs.jsonl"
        lines = [
            json.dumps({
                "ts": "2026-01-05T19:00:00Z",
                "station_id": "7000",
                "bikes": 0,
                "docks": 8,
            }),
            json.dumps({
                "timestamp": _utc_ts(2026, 1, 5, 19, 20),
                "station_id": 7001,
                "num_bikes_available": 5,
                "num_docks_available": 5,
            }),
            "{not json",
        ]
        jsonl_path.write_text("\n".join(lines), encoding="utf-8")

        out = tmp_path / "history"
        stats = import_sources([f"jsonl:{jsonl_path}"], out_dir=out)[0]
        assert stats.observations == 2
        assert stats.skipped_rows == 1
        assert stats.accepted_hours == 1
        day_payload = _read_day(out / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["14"]["7000"] == [1, 0, 1, 0, 0, 8, 0]
        assert day_payload["14"]["7001"] == [1, 0, 0, 0, 5, 5, 0]

    def test_jsonl_missing_fields_raises(self, tmp_path: Path) -> None:
        jsonl_path = tmp_path / "bad.jsonl"
        jsonl_path.write_text(json.dumps({"foo": 1}) + "\n", encoding="utf-8")
        with pytest.raises(ValueError, match="needs a time column"):
            import_sources([f"jsonl:{jsonl_path}"], out_dir=tmp_path / "history")


class TestPrecedenceAndMerging:
    """One owning source per hour; imports never clobber local recordings."""

    def _csv(self, tmp_path: Path) -> Path:
        csv_path = tmp_path / "obs.csv"
        csv_path.write_text(
            "ts,station_id,bikes,docks\n"
            "2026-01-05T19:05:00Z,7000,9,9\n",
            encoding="utf-8",
        )
        return csv_path

    def test_snapshots_beat_generic_within_one_call(self, tmp_path: Path) -> None:
        snapshots = tmp_path / "station_status"
        snapshots.mkdir()
        _write_snapshot(
            snapshots,
            _utc_ts(2026, 1, 5, 19, 0),
            [_gbfs_station("7000", bikes=4, docks=0)],
        )
        csv_path = self._csv(tmp_path)

        out = tmp_path / "history"
        stats = import_sources(
            [f"snapshots:{snapshots}", f"csv:{csv_path}"], out_dir=out
        )

        # Processed lowest-precedence first, regardless of argument order.
        assert [item.kind for item in stats] == ["csv", "snapshots"]
        day_payload = _read_day(out / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["sources"] == {"14": "snapshots"}
        assert day_payload["14"]["7000"][1] == 1  # full from the snapshot

    def test_lower_source_is_skipped_when_higher_exists(self, tmp_path: Path) -> None:
        snapshots = tmp_path / "station_status"
        snapshots.mkdir()
        _write_snapshot(
            snapshots, _utc_ts(2026, 1, 5, 19, 0), [_gbfs_station("7000")]
        )
        out = tmp_path / "history"
        import_sources([f"snapshots:{snapshots}"], out_dir=out)

        stats = import_sources([f"csv:{self._csv(tmp_path)}"], out_dir=out)[0]
        assert stats.accepted_hours == 0
        assert stats.skipped_hours == 1

    def test_force_refreshes_same_source(self, tmp_path: Path) -> None:
        snapshots = tmp_path / "station_status"
        snapshots.mkdir()
        _write_snapshot(
            snapshots,
            _utc_ts(2026, 1, 5, 19, 0),
            [_gbfs_station("7000", bikes=4, docks=0)],
        )
        out = tmp_path / "history"
        import_sources([f"snapshots:{snapshots}"], out_dir=out)

        # Replace the archive with one where the station is empty instead.
        for path in snapshots.iterdir():
            path.unlink()
        _write_snapshot(
            snapshots,
            _utc_ts(2026, 1, 5, 19, 0),
            [_gbfs_station("7000", bikes=0, docks=9)],
        )

        skipped = import_sources([f"snapshots:{snapshots}"], out_dir=out)[0]
        assert skipped.accepted_hours == 0
        assert skipped.skipped_hours == 1

        forced = import_sources(
            [f"snapshots:{snapshots}"], out_dir=out, force=True
        )[0]
        assert forced.accepted_hours == 1
        day_payload = _read_day(out / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["14"]["7000"][2] == 1  # now counted as empty

    def test_recorded_hours_are_protected(self, tmp_path: Path) -> None:
        out = tmp_path / "history"
        recorder = SnapshotRecorder(out)
        station = Station(
            station_id="7000",
            name="A",
            num_bikes_available=1,
            num_docks_available=9,
            is_installed=True,
            is_renting=True,
        )
        recorder.add({"7000": station}, datetime(2026, 1, 5, 14, 30))  # local
        recorder.flush(datetime(2026, 1, 5, 15, 0))

        snapshots = tmp_path / "station_status"
        snapshots.mkdir()
        _write_snapshot(
            snapshots, _utc_ts(2026, 1, 5, 19, 0), [_gbfs_station("7000")]
        )
        stats = import_sources([f"snapshots:{snapshots}"], out_dir=out)[0]
        assert stats.skipped_hours == 1
        assert stats.accepted_hours == 0
        day_payload = _read_day(out / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["sources"] == {"14": "record"}

    def test_dry_run_writes_nothing(self, tmp_path: Path) -> None:
        snapshots = tmp_path / "station_status"
        snapshots.mkdir()
        _write_snapshot(
            snapshots, _utc_ts(2026, 1, 5, 19, 0), [_gbfs_station("7000")]
        )
        out = tmp_path / "history"
        stats = import_sources(
            [f"snapshots:{snapshots}"], out_dir=out, dry_run=True
        )[0]
        assert stats.accepted_hours == 1
        assert not out.exists()


def _write_parquet(
    path: Path,
    rows: list[tuple],
    ts_type: str = "TIMESTAMPTZ",
) -> None:
    """Create a small station-snapshot parquet file using DuckDB."""
    duckdb = pytest.importorskip("duckdb")
    connection = duckdb.connect()
    try:
        connection.execute(
            f"CREATE TABLE t (ts {ts_type}, station_id VARCHAR, source VARCHAR, "
            "bikes BIGINT, docks BIGINT, ebike BIGINT, installed BOOLEAN, "
            "renting BOOLEAN)"
        )
        connection.executemany(
            "INSERT INTO t VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows
        )
        target = path.as_posix().replace("'", "''")
        connection.execute(f"COPY t TO '{target}' (FORMAT PARQUET)")
    finally:
        connection.close()


def _parquet_rows(aware: bool = True) -> list[tuple]:
    def ts(hour: int, minute: int = 0) -> datetime:
        value = datetime(2026, 1, 5, hour, minute)
        return value.replace(tzinfo=timezone.utc) if aware else value

    return [
        # local 14:00 (UTC 19:00), source history: 7000 normal
        (ts(19), "7000", "history", 5, 5, 1, True, True),
        # same hour, source live: 7000 full + 7002 normal (outranks history)
        (ts(19, 5), "7000", "live", 4, 0, 1, True, True),
        (ts(19, 10), "7002", "live", 5, 5, 0, True, True),
        # local 15:00 (UTC 20:00): 7001 offline via the CityBikes mirror
        (ts(20), "7001", "live_citybikes", 0, 0, 0, False, False),
    ]


class TestParquetSource:
    """``parquet:<file>`` — DuckDB aggregation (skipped without duckdb)."""

    def test_import_with_tz_timestamp_and_source_precedence(
        self, tmp_path: Path
    ) -> None:
        pytest.importorskip("duckdb")
        parquet = tmp_path / "snapshots.parquet"
        _write_parquet(parquet, _parquet_rows(aware=True), ts_type="TIMESTAMPTZ")

        out = tmp_path / "history"
        stats = import_sources([f"parquet:{parquet}"], out_dir=out)[0]

        assert stats.observations == 4
        assert stats.first_date == date(2026, 1, 5)
        day_payload = _read_day(out / "2026-01-05.json.gz")["2026-01-05"]
        assert day_payload["sources"] == {
            "14": "parquet:live",
            "15": "parquet:live_citybikes",
        }
        # every station of the winning (hour, source) lands in the same bucket
        assert set(day_payload["14"]) == {"7000", "7002"}
        assert day_payload["14"]["7000"] == [1, 1, 0, 0, 4, 0, 1]
        assert day_payload["14"]["7002"] == [1, 0, 0, 0, 5, 5, 0]
        assert day_payload["15"]["7001"] == [1, 0, 0, 1, 0, 0, 0]

    def test_import_with_naive_utc_timestamp_and_date_filter(
        self, tmp_path: Path
    ) -> None:
        pytest.importorskip("duckdb")
        parquet = tmp_path / "snapshots.parquet"
        rows = _parquet_rows(aware=False) + [
            (datetime(2026, 1, 6, 19, 0), "7000", "live", 5, 5, 0, True, True),
        ]
        _write_parquet(parquet, rows, ts_type="TIMESTAMP")

        out = tmp_path / "history"
        stats = import_sources(
            [f"parquet:{parquet}"],
            out_dir=out,
            since=date(2026, 1, 6),
            until=date(2026, 1, 6),
        )[0]

        assert stats.first_date == date(2026, 1, 6)
        day_payload = _read_day(out / "2026-01-06.json.gz")["2026-01-06"]
        assert day_payload["sources"]["14"] == "parquet:live"
        assert not (out / "2026-01-05.json.gz").exists()

    def test_date_filter(self, tmp_path: Path) -> None:
        pytest.importorskip("duckdb")
        parquet = tmp_path / "snapshots.parquet"
        rows = _parquet_rows(aware=True) + [
            (
                datetime(2026, 1, 6, 19, 0, tzinfo=timezone.utc),
                "7000",
                "live",
                5,
                5,
                0,
                True,
                True,
            )
        ]
        _write_parquet(parquet, rows, ts_type="TIMESTAMPTZ")

        out = tmp_path / "history"
        stats = import_sources(
            [f"parquet:{parquet}"],
            out_dir=out,
            since=date(2026, 1, 6),
            until=date(2026, 1, 6),
        )[0]

        assert stats.first_date == date(2026, 1, 6)
        assert not (out / "2026-01-05.json.gz").exists()
        assert (out / "2026-01-06.json.gz").exists()


class TestSourceSpecsAndErrors:
    def test_parse_source_spec(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "obs.csv"
        csv_path.write_text("x", encoding="utf-8")
        assert parse_source_spec(f"csv:{csv_path}") == ("csv", csv_path)
        assert parse_source_spec(f"snapshots:{tmp_path}") == ("snapshots", tmp_path)

    def test_parse_errors(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="kind:path"):
            parse_source_spec("no-colon")
        with pytest.raises(ValueError, match="Unknown source kind"):
            parse_source_spec(f"bogus:{tmp_path}")
        with pytest.raises(ValueError, match="not found"):
            parse_source_spec(f"csv:{tmp_path / 'missing.csv'}")

    def test_parquet_url_is_accepted(self) -> None:
        url = "https://example.com/snapshots.parquet"
        assert parse_source_spec(f"parquet:{url}") == ("parquet", url)

    def test_url_only_allowed_for_parquet(self) -> None:
        with pytest.raises(ValueError, match="Only parquet sources support"):
            parse_source_spec("csv:https://example.com/obs.csv")
        with pytest.raises(ValueError, match="Only parquet sources support"):
            parse_source_spec("snapshots:https://example.com/station_status")

    def test_import_requires_sources(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="No sources"):
            import_sources([], out_dir=tmp_path)

    def test_since_after_until_raises(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="after --until"):
            import_sources(
                [f"csv:{tmp_path / 'x.csv'}"],
                out_dir=tmp_path,
                since=date(2026, 1, 2),
                until=date(2026, 1, 1),
            )

    def test_snapshots_source_must_be_directory(self, tmp_path: Path) -> None:
        file_path = tmp_path / "not-a-dir.tar.xz"
        file_path.write_bytes(b"x")
        with pytest.raises(ValueError, match="must be a directory"):
            import_sources(
                [f"snapshots:{file_path}"], out_dir=tmp_path / "history"
            )

    def test_missing_duckdb_gives_helpful_error(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        parquet = tmp_path / "snapshots.parquet"
        parquet.write_bytes(b"")
        monkeypatch.setitem(sys.modules, "duckdb", None)
        with pytest.raises(RuntimeError, match="DuckDB"):
            import_sources([f"parquet:{parquet}"], out_dir=tmp_path / "history")


