"""Tests for the CLI argument tree and dispatch."""

from __future__ import annotations

import pytest
import requests

from bikesharetorontobot import __version__, cli
from bikesharetorontobot.models.station import Station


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
        assert calls == [{"output_path": "/tmp/map.html", "open_in_browser": False}]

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
