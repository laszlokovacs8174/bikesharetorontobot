"""Tests for bikesharetorontobot.viz.capacity_viz."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest

from bikesharetorontobot.services.capacity_service import (
    CapacityReport,
    StationPressure,
)
from bikesharetorontobot.viz.capacity_viz import (
    TOP_CANDIDATES,
    capacity_to_geojson,
    generate_capacity_map,
)
from bikesharetorontobot.viz.colours import capacity_colour


def _pressure(station_id: str = "7000", name: str = "Station A", **overrides) -> StationPressure:
    base = dict(
        station_id=station_id,
        name=name,
        capacity=20,
        lat=43.6453,
        lon=-79.3806,
        departures=25,
        arrivals=25,
        trips_per_dock_day=1.5,
        weekday_swing=12.0,
        weekend_swing=6.0,
        daily_swing_bikes=12.0,
        swing_ratio=0.6,
        net_daily=0.0,
        direction="balanced",
        peak_hour_trips=3.0,
        nearest_station_m=250.0,
        score=75.0,
        est_docks_to_add=5,
        bottleneck="docks",
    )
    base.update(overrides)
    return StationPressure(**base)


def _report(**overrides) -> CapacityReport:
    base = dict(
        station_pressures=[_pressure()],
        first_date=date(2026, 1, 1),
        last_date=date(2026, 1, 31),
        days=31,
        weekday_days=22,
        weekend_days=9,
        total_trips=1000,
    )
    base.update(overrides)
    return CapacityReport(**base)


def _map_arrays(html: str) -> tuple[list, list]:
    """Extract the ``allStations`` / ``topStations`` JS arrays from the page."""
    match_all = re.search(r"var allStations = (.*?);\n", html)
    match_top = re.search(r"var topStations = (.*?);\n", html)
    assert match_all is not None and match_top is not None
    return json.loads(match_all.group(1)), json.loads(match_top.group(1))


class TestCapacityToGeojson:
    def test_feature_collection_shape(self) -> None:
        collection = capacity_to_geojson(_report())
        assert collection["type"] == "FeatureCollection"
        assert len(collection["features"]) == 1
        feature = collection["features"][0]
        assert feature["geometry"] == {
            "type": "Point",
            "coordinates": [-79.3806, 43.6453],
        }
        properties = feature["properties"]
        assert properties["station_id"] == "7000"
        assert properties["capacity"] == 20
        assert properties["score"] == 75.0
        assert properties["swing_ratio"] == 0.6
        assert properties["est_docks_to_add"] == 5
        assert properties["bottleneck"] == "docks"
        assert properties["days"] == 31

    def test_observed_fields_default_to_none(self) -> None:
        properties = capacity_to_geojson(_report())["features"][0]["properties"]
        assert properties["observed_full_pct"] is None
        assert properties["observed_samples"] == 0

    def test_skips_stations_without_coordinates(self) -> None:
        report = _report(station_pressures=[_pressure(lat=None)])
        assert capacity_to_geojson(report)["features"] == []

    def test_metadata_only_when_given(self) -> None:
        assert "metadata" not in capacity_to_geojson(_report())
        collection = capacity_to_geojson(
            _report(), generated_at="2026-01-01T00:00:00+00:00"
        )
        assert collection["metadata"] == {
            "generated_at": "2026-01-01T00:00:00+00:00"
        }


class TestCapacityMap:
    def test_html_page_renders(self, tmp_path) -> None:
        output = tmp_path / "capacity.html"
        result = generate_capacity_map(
            _report(),
            title="Capacity need — 2026",
            output_path=str(output),
            open_in_browser=False,
        )
        assert result == str(output)
        html = output.read_text(encoding="utf-8")
        assert "${" not in html
        assert "{{" not in html
        assert "Capacity need — 2026" in html
        assert "leaflet@1.9.4" in html
        assert "tile.openstreetmap.org/{z}/{x}/{y}.png" in html
        assert "Need score" in html
        assert "2026-01-01 → 2026-01-31" in html
        assert "Recorded history" not in html

    def test_marker_arrays(self, tmp_path) -> None:
        pressures = [
            _pressure(station_id=f"7{i:03d}", name=f"Station {i}", score=float(100 - i))
            for i in range(30)
        ]
        output = tmp_path / "capacity.html"
        generate_capacity_map(
            _report(station_pressures=pressures),
            output_path=str(output),
            open_in_browser=False,
        )
        all_rows, top_rows = _map_arrays(output.read_text(encoding="utf-8"))
        assert len(all_rows) == 30
        assert len(top_rows) == TOP_CANDIDATES
        lat, lon, radius, colour, popup, tooltip, score = all_rows[0]
        assert lat == pytest.approx(43.6453)
        assert lon == pytest.approx(-79.3806)
        assert radius == pytest.approx(10.0)  # capacity 20 / 2
        assert colour == capacity_colour(100.0)
        assert "Station 0" in popup
        assert tooltip.startswith("Station 0")
        assert score == 100.0

    def test_marker_radius_is_capped(self, tmp_path) -> None:
        output = tmp_path / "capacity.html"
        generate_capacity_map(
            _report(station_pressures=[_pressure(capacity=200)]),
            output_path=str(output),
            open_in_browser=False,
        )
        all_rows, _ = _map_arrays(output.read_text(encoding="utf-8"))
        assert all_rows[0][2] == 30.0

    def test_popup_escapes_station_name(self, tmp_path) -> None:
        output = tmp_path / "capacity.html"
        generate_capacity_map(
            _report(station_pressures=[_pressure(name="<b>bad</b> & co")]),
            output_path=str(output),
            open_in_browser=False,
        )
        all_rows, _ = _map_arrays(output.read_text(encoding="utf-8"))
        popup = all_rows[0][4]
        assert "<b>bad</b>" not in popup
        assert "&lt;b&gt;bad&lt;/b&gt;" in popup

    def test_popup_includes_bottleneck(self, tmp_path) -> None:
        output = tmp_path / "capacity.html"
        generate_capacity_map(
            _report(station_pressures=[_pressure(bottleneck="bikes")]),
            output_path=str(output),
            open_in_browser=False,
        )
        all_rows, _ = _map_arrays(output.read_text(encoding="utf-8"))
        assert "bikes (empties)" in all_rows[0][4]

    def test_popup_includes_observed_saturation(self, tmp_path) -> None:
        pressure = _pressure(
            observed_full_pct=25.0, observed_empty_pct=5.0, observed_samples=600
        )
        output = tmp_path / "capacity.html"
        generate_capacity_map(
            _report(
                station_pressures=[pressure],
                history_days=3,
                history_stations=1,
            ),
            output_path=str(output),
            open_in_browser=False,
        )
        html = output.read_text(encoding="utf-8")
        all_rows, _ = _map_arrays(html)
        assert "25.0%" in all_rows[0][4]
        assert "600 snapshots" in all_rows[0][4]
        assert "Recorded history" in html

    def test_skips_stations_without_coordinates(self, tmp_path) -> None:
        output = tmp_path / "capacity.html"
        generate_capacity_map(
            _report(
                station_pressures=[_pressure(lat=None), _pressure("7001", "B")]
            ),
            output_path=str(output),
            open_in_browser=False,
        )
        all_rows, _ = _map_arrays(output.read_text(encoding="utf-8"))
        assert len(all_rows) == 1

    def test_default_output_path_uses_data_dir(self, tmp_path, monkeypatch) -> None:
        import bikesharetorontobot.viz.capacity_viz as capacity_viz

        monkeypatch.setattr(capacity_viz, "DATA_DIR", tmp_path)
        result = generate_capacity_map(_report(), open_in_browser=False)
        assert Path(result).parent == tmp_path
        assert Path(result).name.startswith("capacity_")
