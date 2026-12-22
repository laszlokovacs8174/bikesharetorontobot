"""Tests for the CLI argument tree and dispatch."""

from __future__ import annotations

import json
from datetime import date, datetime

import pytest
import requests

from bikesharetorontobot import __version__, cli
from bikesharetorontobot.models.station import Station
from bikesharetorontobot.models.trip import Trip


def test_version(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_help_lists_commands(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "stations" in out
    assert "ridership" in out
    assert "map" in out


def test_unknown_command_exits_2(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["bogus"])
    assert exc.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_no_arguments_runs_report(monkeypatch) -> None:
    import bikesharetorontobot.cli.report as report_module

    calls = []
    monkeypatch.setattr(report_module, "run", lambda args=None: calls.append(args) or 0)

    assert cli.main([]) == 0
    assert len(calls) == 1


class TestStationsCommand:
    def test_system(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        monkeypatch.setattr(
            stations_cli,
            "system_summary",
            lambda: {"total_stations": 703, "active_stations": 700},
        )
        assert cli.main(["stations", "system"]) == 0
        out = capsys.readouterr().out
        assert "total_stations: 703" in out
        assert "Timestamp:" in out

    def test_search_by_name(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        station = Station(
            station_id="7000",
            name="Union Station",
            num_bikes_available=5,
        )
        monkeypatch.setattr(
            stations_cli, "fetch_all_stations", lambda: {"7000": station}
        )
        monkeypatch.setattr(stations_cli, "find_station", lambda s, q: [station])

        assert cli.main(["stations", "search", "Union"]) == 0
        assert "Union Station" in capsys.readouterr().out

    def test_search_no_results(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        monkeypatch.setattr(stations_cli, "fetch_all_stations", lambda: {})
        monkeypatch.setattr(stations_cli, "find_station", lambda s, q: [])

        assert cli.main(["stations", "search", "zzz"]) == 0
        assert "No stations matching" in capsys.readouterr().out

    def test_station_not_found(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        monkeypatch.setattr(stations_cli, "fetch_all_stations", lambda: {})
        assert cli.main(["stations", "station", "9999"]) == 0
        assert "not found" in capsys.readouterr().out

    def test_near(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        stations = {
            "7000": Station(
                station_id="7000",
                name="Union Station",
                lat=43.6453,
                lon=-79.3806,
                num_bikes_available=5,
                num_docks_available=15,
            ),
            "7001": Station(
                station_id="7001",
                name="Spadina Station",
                lat=43.6675,
                lon=-79.4036,
            ),
        }
        monkeypatch.setattr(stations_cli, "fetch_all_stations", lambda: stations)

        assert cli.main([
            "stations", "near",
            "--lat", "43.6453", "--lon", "-79.3806",
            "--limit", "1",
        ]) == 0
        out = capsys.readouterr().out
        assert "Stations near 43.6453, -79.3806" in out
        assert "Union Station (7000)" in out
        assert "5 bikes / 15 docks" in out
        assert "Spadina Station" not in out

    def test_near_with_radius_and_no_results(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        monkeypatch.setattr(stations_cli, "fetch_all_stations", lambda: {})
        assert cli.main([
            "stations", "near",
            "--lat", "43.6453", "--lon", "-79.3806",
            "--radius", "500",
        ]) == 0
        out = capsys.readouterr().out
        assert "within 500 m" in out
        assert "No stations found." in out

    def test_near_rejects_bad_latitude(self, capsys) -> None:
        assert cli.main(["stations", "near", "--lat", "123", "--lon", "0"]) == 2
        assert "--lat must be between -90 and 90" in capsys.readouterr().out

    def test_export_writes_geojson(self, monkeypatch, capsys, tmp_path) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        station = Station(
            station_id="7000",
            name="Union Station",
            lat=43.6453,
            lon=-79.3806,
            capacity=20,
            num_bikes_available=5,
        )
        monkeypatch.setattr(
            stations_cli, "fetch_all_stations", lambda: {"7000": station}
        )
        output = tmp_path / "stations.geojson"

        assert cli.main(["stations", "export", "-o", str(output)]) == 0
        data = json.loads(output.read_text(encoding="utf-8"))
        assert data["type"] == "FeatureCollection"
        assert len(data["features"]) == 1
        assert "Wrote 1 stations" in capsys.readouterr().out


class TestRidershipCommand:
    def test_summary(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.ridership_cli as ridership_cli

        monkeypatch.setattr(ridership_cli, "load_ridership", lambda year, **kw: [])
        assert cli.main(["ridership", "summary", "2024"]) == 0
        out = capsys.readouterr().out
        assert "2024 Ridership Summary" in out
        assert "total_trips: 0" in out

    def test_unsupported_dataset_is_reported(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.ridership_cli as ridership_cli
        from bikesharetorontobot.services.trip_service import UnsupportedDatasetError

        def boom(year, **kwargs):
            raise UnsupportedDatasetError("aggregate workbook")

        monkeypatch.setattr(ridership_cli, "load_ridership", boom)
        assert cli.main(["ridership", "summary", "2014"]) == 2
        assert "[ERROR] aggregate workbook" in capsys.readouterr().out

    def test_download_failure_returns_1(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.ridership_cli as ridership_cli

        monkeypatch.setattr(ridership_cli, "download_ridership_data", lambda year: None)
        assert cli.main(["ridership", "download", "2024"]) == 1
        assert "Download failed" in capsys.readouterr().out


class TestRidershipOdCommand:
    """``ridership od`` — ranked origin-destination flows."""

    @staticmethod
    def _coords(tmp_path):
        path = tmp_path / "stations.geojson"
        path.write_text(
            json.dumps({
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-79.3806, 43.6453]},
                        "properties": {"station_id": "7000"},
                    },
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [-79.4036, 43.6675]},
                        "properties": {"station_id": "7001"},
                    },
                ],
            }),
            encoding="utf-8",
        )
        return path

    @staticmethod
    def _trips():
        return [
            Trip(
                trip_id=1,
                start_station_id=7000,
                end_station_id=7001,
                start_station_name="Union Station",
                end_station_name="Spadina Station",
            ),
            Trip(
                trip_id=2,
                start_station_id=7000,
                end_station_id=7001,
                start_station_name="Union Station",
                end_station_name="Spadina Station",
            ),
        ]

    def test_text_output_with_coords(self, monkeypatch, capsys, tmp_path) -> None:
        import bikesharetorontobot.cli.ridership_cli as ridership_cli

        def no_network():
            raise AssertionError("live stations must not be fetched with --coords")

        monkeypatch.setattr(ridership_cli, "fetch_all_stations", no_network)
        monkeypatch.setattr(
            ridership_cli, "iter_ridership", lambda year, **kw: iter(self._trips())
        )

        assert cli.main([
            "ridership", "od", "2026",
            "--coords", str(self._coords(tmp_path)),
        ]) == 0
        out = capsys.readouterr().out
        assert "2026 Origin-Destination Flows" in out
        assert "Trips read: 2" in out
        assert "Union Station → Spadina Station" in out
        assert "Using station coordinates" in out

    def test_geojson_written(self, monkeypatch, capsys, tmp_path) -> None:
        import bikesharetorontobot.cli.ridership_cli as ridership_cli

        monkeypatch.setattr(
            ridership_cli, "iter_ridership", lambda year, **kw: iter(self._trips())
        )
        output = tmp_path / "flows.geojson"

        assert cli.main([
            "ridership", "od", "2026",
            "--coords", str(self._coords(tmp_path)),
            "--geojson", str(output),
        ]) == 0
        data = json.loads(output.read_text(encoding="utf-8"))
        assert data["type"] == "FeatureCollection"
        assert len(data["features"]) == 1
        assert data["features"][0]["geometry"]["type"] == "LineString"
        assert data["features"][0]["properties"]["trips"] == 2
        assert "Wrote 1 flows" in capsys.readouterr().out

    def test_live_coordinates_by_default(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.ridership_cli as ridership_cli

        stations = {
            "7000": Station(
                station_id="7000", name="Union Station", lat=43.6453, lon=-79.3806
            ),
            "7001": Station(
                station_id="7001", name="Spadina Station", lat=43.6675, lon=-79.4036
            ),
        }
        monkeypatch.setattr(ridership_cli, "fetch_all_stations", lambda: stations)
        monkeypatch.setattr(
            ridership_cli, "iter_ridership", lambda year, **kw: iter(self._trips())
        )

        assert cli.main(["ridership", "od", "2026"]) == 0
        assert "Union Station → Spadina Station" in capsys.readouterr().out

    def test_empty_coords_file_returns_1(self, capsys, tmp_path) -> None:
        path = tmp_path / "empty.geojson"
        path.write_text(
            json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8"
        )
        assert cli.main(["ridership", "od", "2026", "--coords", str(path)]) == 1
        assert "No station coordinates found" in capsys.readouterr().out

    def test_bad_top_returns_2(self, capsys) -> None:
        assert cli.main(["ridership", "od", "2026", "--top", "0"]) == 2
        assert "--top must be at least 1" in capsys.readouterr().out


class TestNetworkErrorHandling:
    def test_request_error_is_reported(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        def boom():
            raise requests.ConnectionError("offline")

        monkeypatch.setattr(stations_cli, "system_summary", boom)
        assert cli.main(["stations", "system"]) == 2
        assert "Could not reach the data source" in capsys.readouterr().out


class TestMapCommand:
    def test_generate_without_browser(self, monkeypatch) -> None:
        import bikesharetorontobot.viz.map_viz as map_viz

        calls = []
        monkeypatch.setattr(
            map_viz,
            "generate_station_map",
            lambda **kwargs: calls.append(kwargs) or "/tmp/map.html",
        )

        assert cli.main(["map", "--no-browser", "-o", "/tmp/map.html"]) == 0
        assert calls == [
            {"output_path": "/tmp/map.html", "open_in_browser": False, "live": False}
        ]

    def test_live_flag_parses_and_dispatches(self, monkeypatch) -> None:
        import bikesharetorontobot.viz.map_viz as map_viz

        calls = []
        monkeypatch.setattr(
            map_viz,
            "generate_station_map",
            lambda **kwargs: calls.append(kwargs) or "/tmp/map.html",
        )

        assert cli.main(["map", "--live", "--no-browser", "-o", "/tmp/map.html"]) == 0
        assert calls == [
            {"output_path": "/tmp/map.html", "open_in_browser": False, "live": True}
        ]

    def test_serve_flags_parse(self) -> None:
        args = cli.build_parser().parse_args(
            ["map", "serve", "--port", "9999", "--no-browser"]
        )
        assert args.map_command == "serve"
        assert args.port == 9999
        assert args.no_browser is True

    def test_serve_tunnel_flags_parse(self) -> None:
        args = cli.build_parser().parse_args(
            ["map", "serve", "--tunnel", "--domain", "my-map.ngrok-free.app"]
        )
        assert args.tunnel is True
        assert args.domain == "my-map.ngrok-free.app"

    def test_serve_dispatch(self, monkeypatch) -> None:
        import bikesharetorontobot.server as server

        calls = []
        monkeypatch.setattr(server, "serve_map", lambda **kwargs: calls.append(kwargs))

        assert cli.main(["map", "serve", "--port", "9999"]) == 0
        assert calls == [
            {"host": "0.0.0.0", "port": 9999, "tunnel": False, "domain": None}
        ]


class TestCapacityCommand:
    """``capacity`` — demand-based dock-capacity ranking."""

    @staticmethod
    def _stations():
        return {
            "7000": Station(
                station_id="7000",
                name="Station A",
                capacity=20,
                lat=43.6453,
                lon=-79.3806,
            ),
            "7001": Station(
                station_id="7001",
                name="Station B",
                capacity=10,
                lat=43.6675,
                lon=-79.4036,
            ),
        }

    @staticmethod
    def _trips():
        # 12 trips per weekday, Mon 5 Jan – Fri 9 Jan 2026 (60 trips total).
        return [
            Trip(
                trip_id=index,
                start_station_id=7000,
                end_station_id=7001,
                start_time=datetime(2026, 1, 5 + index % 5, 8),
                end_time=datetime(2026, 1, 5 + index % 5, 8, 10),
            )
            for index in range(60)
        ]

    def _patch(self, monkeypatch):
        import bikesharetorontobot.cli.capacity_cli as capacity_cli
        from bikesharetorontobot.services.history_service import HistorySummary

        monkeypatch.setattr(
            capacity_cli, "fetch_all_stations", lambda: self._stations()
        )
        monkeypatch.setattr(
            capacity_cli, "iter_ridership", lambda year, **kw: iter(self._trips())
        )
        monkeypatch.setattr(
            capacity_cli, "load_history", lambda *a, **kw: HistorySummary()
        )

    def test_text_output(self, monkeypatch, capsys) -> None:
        self._patch(monkeypatch)
        assert cli.main(["capacity", "2026"]) == 0
        out = capsys.readouterr().out
        assert "2026 Capacity Need" in out
        assert "Station B" in out
        assert "Trips read: 60" in out
        assert "Stations scored: 2" in out
        # Station B: 60 arrivals / 10 docks / 5 days = 1.2 trips per dock-day
        assert "1.20" in out

    def test_window_flags(self, monkeypatch, capsys) -> None:
        self._patch(monkeypatch)
        assert cli.main([
            "capacity", "2026",
            "--from", "2026-01-05", "--to", "2026-01-06",
        ]) == 0
        out = capsys.readouterr().out
        assert "2026-01-05 → 2026-01-06" in out
        assert "in window: 24" in out

    def test_geojson_output(self, monkeypatch, capsys, tmp_path) -> None:
        self._patch(monkeypatch)
        output = tmp_path / "capacity.geojson"
        assert cli.main(["capacity", "2026", "--geojson", str(output)]) == 0
        data = json.loads(output.read_text(encoding="utf-8"))
        assert data["type"] == "FeatureCollection"
        assert len(data["features"]) == 2
        assert "Wrote 2 stations" in capsys.readouterr().out

    def test_html_output(self, monkeypatch, tmp_path) -> None:
        self._patch(monkeypatch)
        output = tmp_path / "capacity.html"
        assert cli.main([
            "capacity", "2026", "--html", str(output), "--no-browser",
        ]) == 0
        html = output.read_text(encoding="utf-8")
        assert "var allStations = [" in html
        assert "Capacity need — 2026" in html

    def test_stations_file_avoids_network(self, monkeypatch, capsys, tmp_path) -> None:
        import bikesharetorontobot.cli.capacity_cli as capacity_cli
        from bikesharetorontobot.services.geo_service import (
            stations_to_geojson,
            write_geojson,
        )

        path = tmp_path / "stations.geojson"
        write_geojson(stations_to_geojson(self._stations()), path)

        def no_network():
            raise AssertionError("live GBFS must not be fetched with --stations")

        monkeypatch.setattr(capacity_cli, "fetch_all_stations", no_network)
        monkeypatch.setattr(
            capacity_cli, "iter_ridership", lambda year, **kw: iter(self._trips())
        )
        assert cli.main(["capacity", "2026", "--stations", str(path)]) == 0
        assert "Using stations from" in capsys.readouterr().out

    def test_empty_stations_file_returns_1(self, capsys, tmp_path) -> None:
        path = tmp_path / "empty.geojson"
        path.write_text(
            json.dumps({"type": "FeatureCollection", "features": []}),
            encoding="utf-8",
        )
        assert cli.main(["capacity", "2026", "--stations", str(path)]) == 1
        assert "No stations found" in capsys.readouterr().out

    def test_bad_date_exits_2(self, capsys) -> None:
        assert cli.main(["capacity", "2026", "--from", "nope"]) == 2
        assert "ISO date" in capsys.readouterr().out

    def test_from_after_to_exits_2(self, capsys) -> None:
        assert cli.main([
            "capacity", "2026", "--from", "2026-02-01", "--to", "2026-01-01",
        ]) == 2
        assert "--from must not be after --to" in capsys.readouterr().out

    def test_bad_top_exits_2(self, capsys) -> None:
        assert cli.main(["capacity", "2026", "--top", "0"]) == 2
        assert "--top must be at least 1" in capsys.readouterr().out

    def test_focus_flag_parse(self) -> None:
        parser = cli.build_parser()
        assert parser.parse_args(["capacity", "2026"]).focus == "all"
        args = parser.parse_args(["capacity", "2026", "--focus", "docks"])
        assert args.focus == "docks"

    def test_focus_invalid_choice(self) -> None:
        with pytest.raises(SystemExit) as exc:
            cli.build_parser().parse_args(["capacity", "2026", "--focus", "bogus"])
        assert exc.value.code == 2

    def test_focus_output(self, monkeypatch, capsys) -> None:
        self._patch(monkeypatch)
        assert cli.main(["capacity", "2026", "--focus", "docks"]) == 0
        out = capsys.readouterr().out
        assert "Focus: docks — score emphasises observed Full%" in out
        assert "Bottleneck" in out
        assert "Bottleneck: docks = full% >=" in out

    def test_history_columns(self, monkeypatch, capsys, tmp_path) -> None:
        import bikesharetorontobot.cli.capacity_cli as capacity_cli
        from bikesharetorontobot.services.history_service import SnapshotRecorder

        recorder = SnapshotRecorder(tmp_path)
        full = {
            "7001": Station(
                station_id="7001",
                name="Station B",
                capacity=10,
                num_bikes_available=4,
                num_docks_available=0,
                is_installed=True,
                is_renting=True,
            )
        }
        for _ in range(130):
            recorder.add(full, datetime(2026, 1, 5, 9, 0))
        recorder.flush(datetime(2026, 1, 5, 12, 0), include_current=True)

        monkeypatch.setattr(
            capacity_cli, "fetch_all_stations", lambda: self._stations()
        )
        monkeypatch.setattr(
            capacity_cli, "iter_ridership", lambda year, **kw: iter(self._trips())
        )
        assert cli.main(["capacity", "2026", "--history", str(tmp_path)]) == 0
        out = capsys.readouterr().out
        assert "Recorded history: 1 day(s)" in out
        assert "Full%" in out
        assert "Bottleneck" in out
        assert "100.0" in out


class TestStationsRecordCommand:
    """``stations record`` — snapshot history recorder."""

    def test_flags_parse(self) -> None:
        args = cli.build_parser().parse_args(
            ["stations", "record", "--interval", "30", "--out", "/tmp/hist"]
        )
        assert args.stations_command == "record"
        assert args.interval == 30
        assert args.out == "/tmp/hist"

    def test_dispatch(self, monkeypatch) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        calls = []
        monkeypatch.setattr(
            stations_cli,
            "record_station_history",
            lambda **kwargs: calls.append(kwargs),
        )
        assert cli.main(["stations", "record", "--interval", "30"]) == 0
        assert calls == [{"interval_seconds": 30, "out_dir": None}]

    def test_bad_interval_exits_2(self, capsys) -> None:
        assert cli.main(["stations", "record", "--interval", "1"]) == 2
        assert "--interval must be at least 5 seconds" in capsys.readouterr().out


class TestStationsImportHistoryCommand:
    """``stations import-history`` — external archive importer."""

    def test_flags_parse(self) -> None:
        args = cli.build_parser().parse_args([
            "stations", "import-history",
            "snapshots:/tmp/station_status", "csv:/tmp/obs.csv",
            "--since", "2026-01-01", "--until", "2026-02-01",
            "--out", "/tmp/history", "--force", "--dry-run",
        ])
        assert args.stations_command == "import-history"
        assert args.sources == ["snapshots:/tmp/station_status", "csv:/tmp/obs.csv"]
        assert args.since == "2026-01-01"
        assert args.until == "2026-02-01"
        assert args.out == "/tmp/history"
        assert args.force is True
        assert args.dry_run is True

    def test_dispatch_and_output(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli
        from bikesharetorontobot.services.import_service import ImportStats

        captured = {}

        def fake_import_sources(sources, **kwargs):
            captured["sources"] = sources
            captured.update(kwargs)
            return [
                ImportStats(
                    source="csv:/tmp/obs.csv",
                    kind="csv",
                    observations=120,
                    skipped_rows=2,
                    accepted_hours=3,
                    skipped_hours=1,
                    first_date=date(2026, 1, 5),
                    last_date=date(2026, 1, 6),
                )
            ]

        monkeypatch.setattr(stations_cli, "import_sources", fake_import_sources)

        assert cli.main([
            "stations", "import-history", "csv:/tmp/obs.csv",
            "--since", "2026-01-05", "--out", "/tmp/history",
        ]) == 0
        assert captured["sources"] == ["csv:/tmp/obs.csv"]
        assert captured["since"] == date(2026, 1, 5)
        assert captured["until"] is None
        assert captured["out_dir"] == "/tmp/history"
        assert captured["force"] is False
        assert captured["dry_run"] is False
        out = capsys.readouterr().out
        assert "120 observations" in out
        assert "3 hour(s) accepted" in out
        assert "2026-01-05 → 2026-01-06" in out
        assert "Stored 3 hour(s) from 1 source(s)" in out

    def test_dry_run_message(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli
        from bikesharetorontobot.services.import_service import ImportStats

        monkeypatch.setattr(
            stations_cli,
            "import_sources",
            lambda sources, **kwargs: [
                ImportStats(source="csv:/tmp/obs.csv", kind="csv", accepted_hours=2)
            ],
        )
        assert cli.main([
            "stations", "import-history", "csv:/tmp/obs.csv", "--dry-run",
        ]) == 0
        out = capsys.readouterr().out
        assert "Would store 2 hour(s)" in out
        assert "Dry run" in out

    def test_bad_date_exits_2(self, capsys) -> None:
        assert cli.main([
            "stations", "import-history", "csv:/tmp/obs.csv", "--since", "nope",
        ]) == 2
        assert "ISO date" in capsys.readouterr().out

    def test_missing_duckdb_exits_2(self, monkeypatch, capsys) -> None:
        import bikesharetorontobot.cli.stations_cli as stations_cli

        def boom(sources, **kwargs):
            raise RuntimeError(
                "Parquet import needs the optional DuckDB dependency."
            )

        monkeypatch.setattr(stations_cli, "import_sources", boom)
        assert cli.main([
            "stations", "import-history", "parquet:/tmp/snapshots.parquet",
        ]) == 2
        assert "[ERROR] Parquet import needs" in capsys.readouterr().out


def test_help_lists_capacity_command(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "capacity" in capsys.readouterr().out
