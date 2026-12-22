"""Tests for the station map payload (no folium / browser required)."""

from __future__ import annotations

import json
from unittest.mock import patch

from bikesharetorontobot.models.station import Station
from bikesharetorontobot.viz.colours import OFFLINE
from bikesharetorontobot.viz.map_viz import build_station_json


def _station(**overrides) -> Station:
    """A station that is online unless told otherwise."""
    base = dict(
        station_id="7000",
        name="Union Station",
        lat=43.6453,
        lon=-79.3806,
        capacity=20,
        num_bikes_available=1,
        num_docks_available=1,
        num_mechanical=1,
        num_ebike=0,
        is_installed=True,
        is_renting=True,
        is_returning=True,
        last_reported=1700000000,
    )
    base.update(overrides)
    return Station(**base)


def _summary() -> dict:
    return {
        "total_stations": 1,
        "total_bikes_available": 1,
        "mechanical_bikes": 1,
        "ebikes": 0,
        "total_docks_available": 1,
        "utilization_pct": 5.0,
        "empty_stations": 0,
        "full_stations": 0,
    }


def _payload(stations: dict[str, Station], silent: bool = True) -> dict:
    with patch(
        "bikesharetorontobot.viz.map_viz.fetch_all_stations",
        return_value=stations,
    ), patch(
        "bikesharetorontobot.viz.map_viz.fetch_system_summary",
        return_value=_summary(),
    ):
        json_data, timestamp, summary = build_station_json(silent=silent)
    assert isinstance(timestamp, str)
    assert summary["total_stations"] == 1
    return json.loads(json_data)


def _only_station(payload: dict) -> dict:
    assert len(payload["stations"]) == 1
    return payload["stations"][0]


class TestPayload:
    """Tests for build_station_json."""

    def test_payload_shape(self) -> None:
        data = _payload({"7000": _station()})
        assert set(data) == {"timestamp", "stations", "summary"}
        marker = _only_station(data)
        assert marker["lat"] == 43.6453
        assert marker["lon"] == -79.3806
        assert "Union Station" in marker["popup"]
        assert "7000" in marker["popup"]
        assert marker["tooltip"].startswith("Union Station")

    def test_radius_scales_with_capacity(self) -> None:
        marker = _only_station(_payload({"7000": _station(capacity=20)}))
        assert marker["radius"] == 10  # capacity / 2

    def test_station_without_coordinates_is_skipped(self) -> None:
        data = _payload({"7000": _station(lat=None)})
        assert data["stations"] == []

    def test_offline_station_is_grey(self) -> None:
        marker = _only_station(
            _payload({"7000": _station(is_installed=False, is_renting=False)})
        )
        assert marker["bike_colour"] == OFFLINE
        assert marker["dock_colour"] == OFFLINE
        assert marker["ebike_colour"] == OFFLINE

    def test_zero_capacity_popup_has_no_bogus_total(self) -> None:
        """Unknown capacity must not render 'Free docks: 1 / 1'."""
        marker = _only_station(_payload({"7000": _station(capacity=0)}))
        assert "/ 1" not in marker["popup"]
        assert "Free docks" in marker["popup"]

    def test_station_name_is_html_escaped(self) -> None:
        marker = _only_station(
            _payload({"7000": _station(name="<script>alert(1)</script>")})
        )
        assert "<script>" not in marker["popup"]
        assert "&lt;script&gt;" in marker["popup"]
        assert "<script>" not in marker["tooltip"]

    def test_nearest_panel_metadata_is_plain(self) -> None:
        """The client-side nearest panel needs raw fields, not popup HTML."""
        marker = _only_station(
            _payload({"7000": _station(name="St & Co <1>")})
        )
        assert marker["station_id"] == "7000"
        assert marker["name"] == "St & Co <1>"
        assert marker["num_bikes_available"] == 1
        assert marker["num_docks_available"] == 1
        assert marker["num_ebike"] == 0
        assert marker["online"] is True

    def test_silent_mode_prints_nothing(self, capsys) -> None:
        _payload({"7000": _station()}, silent=True)
        assert capsys.readouterr().out == ""

    def test_non_silent_mode_prints_count(self, capsys) -> None:
        _payload({"7000": _station()}, silent=False)
        assert "Preparing 1 stations" in capsys.readouterr().out


class TestDockColourWiring:
    """The dock layer must use free-dock ratio, not the bike ratio."""

    def test_uses_free_dock_ratio(self) -> None:
        """1 bike + 1 dock of 20 slots is neither 95% bikes nor 95% free docks."""
        marker = _only_station(
            _payload(
                {
                    "7000": _station(
                        capacity=20, num_bikes_available=1, num_docks_available=1
                    )
                }
            )
        )
        # 1/20 free docks -> red; computing 1 - bikes/capacity gives ~green
        assert marker["dock_colour"] == "#d9534f"

    def test_twenty_percent_free_docks_is_orange(self) -> None:
        """2 free docks of 10 is 20% — orange, even though 0 bikes is 100% 'free'."""
        marker = _only_station(
            _payload(
                {
                    "7000": _station(
                        capacity=10, num_bikes_available=0, num_docks_available=2
                    )
                }
            )
        )
        assert marker["dock_colour"] == "#f0ad4e"


class TestGenerateStationMap:
    """``generate_station_map`` writes the page and forwards the live flag."""

    def test_live_flag_forwards_to_builder(self, monkeypatch, tmp_path) -> None:
        import bikesharetorontobot.viz.map_viz as map_viz

        captured = {}

        def fake_build(**kwargs):
            captured.update(kwargs)
            return "<html>map</html>"

        monkeypatch.setattr(map_viz, "_build_map_html", fake_build)
        out = tmp_path / "map.html"
        result = map_viz.generate_station_map(
            output_path=str(out), open_in_browser=False, live=True
        )
        assert captured == {"auto_update": False, "gbfs_live": True}
        assert result == str(out)
        assert out.read_text(encoding="utf-8") == "<html>map</html>"
