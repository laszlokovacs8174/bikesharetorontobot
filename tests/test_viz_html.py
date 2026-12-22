"""Smoke tests for the generated HTML pages."""

from __future__ import annotations

from unittest.mock import patch

from bikesharetorontobot.models.station import Station
from bikesharetorontobot.viz.map_viz import _build_map_html
from bikesharetorontobot.viz.tiles import TileSource, carto_tile_source


def _station(index: int) -> Station:
    return Station(
        station_id=str(7000 + index),
        name=f"Station {index}",
        lat=43.6 + index / 1000,
        lon=-79.4,
        capacity=10 + index,
        num_bikes_available=index % 5,
        num_docks_available=10 - (index % 5),
        num_mechanical=index % 5,
        is_installed=True,
        is_renting=True,
        is_returning=True,
        last_reported=1700000000,
    )


def _summary() -> dict:
    return {
        "total_stations": 3,
        "active_stations": 3,
        "total_bikes_available": 1234,
        "mechanical_bikes": 1000,
        "ebikes": 234,
        "total_docks_available": 5678,
        "utilization_pct": 42.5,
        "empty_stations": 1,
        "full_stations": 2,
        "charging_stations": 4,
    }


def _html(
    auto_update: bool = False,
    tile_source: TileSource | None = None,
    gbfs_live: bool = False,
) -> str:
    stations = {s.station_id: s for s in (_station(i) for i in range(3))}
    with patch(
        "bikesharetorontobot.viz.map_viz.fetch_all_stations",
        return_value=stations,
    ), patch(
        "bikesharetorontobot.viz.map_viz.fetch_system_summary",
        return_value=_summary(),
    ):
        return _build_map_html(
            auto_update=auto_update,
            api_endpoint="/api/stations",
            tile_source=tile_source,
            gbfs_live=gbfs_live,
        )


class TestMapHtml:
    def test_template_slots_are_filled(self) -> None:
        html = _html()
        assert "${" not in html
        assert "{{" not in html

    def test_contains_one_marker_per_station(self) -> None:
        html = _html()
        assert html.count('"Station 0"') >= 1 or "Station 0" in html
        # three initial marker arrays entries (one per station per layer)
        assert html.count("43.6") >= 3

    def test_summary_is_formatted(self) -> None:
        html = _html()
        assert "1,234" in html  # bikes with thousands separator
        assert "5,678" in html  # docks
        assert "42.5%" in html

    def test_no_auto_update_by_default(self) -> None:
        html = _html(auto_update=False)
        assert "refreshFromServer" not in html
        assert "refreshFromGbfs" not in html

    def test_auto_update_script_when_serving(self) -> None:
        html = _html(auto_update=True)
        assert "refreshFromServer" in html
        assert "POLL_INTERVAL_MS = 30000" in html
        assert "updates every 30s" in html
        assert "setInterval(refreshFromServer, POLL_INTERVAL_MS)" in html
        # Server mode must not pull the public GBFS feeds from the browser.
        assert "refreshFromGbfs" not in html
        assert "tor.publicbikesystem.net" not in html

    def test_gbfs_live_script_for_static_hosting(self) -> None:
        html = _html(auto_update=False, gbfs_live=True)
        assert "refreshFromGbfs" in html
        assert "setInterval(refreshFromGbfs, POLL_INTERVAL_MS)" in html
        assert "POLL_INTERVAL_MS = 30000" in html
        assert "updates every 30s" in html
        # Polls the public GBFS feeds directly from the browser.
        assert "tor.publicbikesystem.net/ube/gbfs/v1/en/station_information" in html
        assert "tor.publicbikesystem.net/ube/gbfs/v1/en/station_status" in html
        assert "buildPayloadFromGbfs" in html
        assert "updateMapData" in html
        # Server feed must not be referenced in static mode.
        assert "refreshFromServer" not in html
        assert "/api/stations" not in html

    def test_gbfs_live_mirrors_colour_thresholds(self) -> None:
        html = _html(gbfs_live=True)
        for colour in ("#5cb85c", "#f0ad4e", "#d9534f", "#b30000", "#999999"):
            assert colour in html
        assert "ratio >= 0.60" in html
        assert "ratio >= 0.20" in html
        assert "ratio >= 0.05" in html
        assert "function escapeHtml(" in html

    def test_live_modes_refresh_immediately_on_load(self) -> None:
        """The embedded snapshot is replaced right away, not 30s later."""
        live = _html(gbfs_live=True)
        serve = _html(auto_update=True)
        assert "    refreshFromGbfs();\n    pollTimer = setInterval(refreshFromGbfs" in live
        assert "    refreshFromServer();\n    pollTimer = setInterval(refreshFromServer" in serve

    def test_leaflet_markup_present(self) -> None:
        html = _html()
        assert "leaflet@1.9.4" in html
        assert 'id="map"' in html
        assert "Looking for a bike" in html

    def test_default_basemap_is_openstreetmap(self) -> None:
        html = _html()
        assert "tile.openstreetmap.org/{z}/{x}/{y}.png" in html
        assert "basemaps.cartocdn.com" not in html
        assert "OpenStreetMap" in html

    def test_carto_basemap_is_injected(self) -> None:
        html = _html(tile_source=carto_tile_source("test-key"))
        assert "basemaps.cartocdn.com/rastertiles/light_all/" in html
        assert "key=test-key" in html
        assert "tile.openstreetmap.org" not in html

    def test_tile_max_zoom_is_numeric(self) -> None:
        html = _html()
        assert '"maxZoom": 19' in html
        assert '"max_zoom"' not in html

    def test_custom_tile_max_zoom_is_injected(self) -> None:
        source = TileSource(
            url="https://tiles.example.com/{z}/{x}/{y}.png",
            attribution="&copy; Example",
            max_zoom=17,
        )
        assert '"maxZoom": 17' in _html(tile_source=source)

    def test_zoom_is_explicitly_enabled(self) -> None:
        html = _html()
        assert "scrollWheelZoom: true" in html
        assert "map.scrollWheelZoom.enable()" in html
        assert "wheelDebounceTime: 40" in html
        assert "wheelPxPerZoomLevel: 60" in html
        assert "keyboard: true" in html

    def test_wheel_fallback_and_card_forwarding(self) -> None:
        html = _html()
        assert "e.defaultPrevented" in html
        assert "addEventListener('wheel'" in html
        assert "forwardWheelToMap(document.querySelector('.summary-card'))" in html
        assert "forwardWheelToMap(document.querySelector('.legend-card'))" in html

    def test_map_container_is_focusable(self) -> None:
        assert "setAttribute('tabindex', '0')" in _html()

    def test_page_cannot_scroll_and_zoom_buttons_are_larger(self) -> None:
        html = _html()
        assert "overflow:hidden" in html
        assert "#map { width:100%; height:100%; }" in html
        assert ".leaflet-control-zoom a" in html
        assert "width: 34px" in html

    def test_zoom_hint_and_embed_warning(self) -> None:
        html = _html()
        assert "Scroll / double-click to zoom" in html
        assert "embedWarning" in html
        assert "window.self !== window.top" in html

    def test_nearby_panel_helpers_are_embedded(self) -> None:
        html = _html()
        assert 'id="nearbyCard"' in html
        assert 'id="nearbyList"' in html
        assert "function haversineMetres(" in html
        assert "function showNearestStations(" in html
        assert "function refreshNearby(" in html
        assert "var stationsMeta = [" in html
        assert '"Station 0"' in html
        assert "textContent" in html
        assert "forwardWheelToMap(document.querySelector('.nearby-card'))" in html

    def test_nearby_panel_uses_distance_from_location(self) -> None:
        html = _html()
        assert "showNearestStations(latlng.lat, latlng.lng);" in html
        assert "if (nearbyCard) nearbyCard.style.display = 'none';" in html
        assert "Straight-line distance" in html

    def test_auto_update_refreshes_nearby_panel(self) -> None:
        html = _html(auto_update=True)
        assert "stationsMeta = data.stations.map(function(d)" in html
        assert "refreshNearby();" in html
