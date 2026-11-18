"""Tests for basemap tile providers."""

from __future__ import annotations

from bikesharetorontobot.viz import tiles


class TestDefaults:
    def test_default_is_openstreetmap(self) -> None:
        source = tiles.resolve_tile_source()
        assert source == tiles.OSM
        assert source.url == "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        assert "OpenStreetMap" in source.attribution
        assert "cartocdn" not in source.url
        assert source.max_zoom == 19

    def test_unknown_provider_falls_back(self, capsys) -> None:
        source = tiles.resolve_tile_source(provider="nope")
        assert source == tiles.OSM
        assert "Unknown BST_MAP_TILES" in capsys.readouterr().out


class TestCarto:
    def test_uses_key_and_default_style(self) -> None:
        source = tiles.resolve_tile_source(provider="carto", carto_key="abc-123")
        assert source.url == (
            "https://basemaps.cartocdn.com/rastertiles/light_all/"
            "{z}/{x}/{y}.png?key=abc-123"
        )
        assert "CARTO" in source.attribution
        assert source.max_zoom == 20

    def test_key_is_url_encoded(self) -> None:
        source = tiles.carto_tile_source("a b/c")
        assert "key=a%20b%2Fc" in source.url

    def test_custom_style(self) -> None:
        source = tiles.carto_tile_source("key", style="voyager")
        assert "/rastertiles/voyager/" in source.url

    def test_unsafe_style_falls_back(self) -> None:
        source = tiles.carto_tile_source("key", style="../../evil")
        assert "/rastertiles/light_all/" in source.url

    def test_missing_key_falls_back_to_osm(self, capsys) -> None:
        source = tiles.resolve_tile_source(provider="carto", carto_key="")
        assert source == tiles.OSM
        assert "BST_CARTO_API_KEY" in capsys.readouterr().out


class TestCustomProvider:
    def test_custom_url_attribution_and_zoom(self, monkeypatch) -> None:
        monkeypatch.setattr(
            tiles, "MAP_TILE_URL", "https://tiles.example.com/{z}/{x}/{y}.png"
        )
        monkeypatch.setattr(tiles, "MAP_TILE_ATTRIBUTION", "&copy; Example")
        monkeypatch.setattr(tiles, "MAP_TILE_MAX_ZOOM", 17)

        source = tiles.resolve_tile_source(provider="custom")

        assert source.url == "https://tiles.example.com/{z}/{x}/{y}.png"
        assert source.attribution == "&copy; Example"
        assert source.max_zoom == 17

    def test_custom_without_url_falls_back(self, monkeypatch, capsys) -> None:
        monkeypatch.setattr(tiles, "MAP_TILE_URL", "")
        source = tiles.resolve_tile_source(provider="custom")
        assert source == tiles.OSM
        assert "BST_MAP_TILE_URL" in capsys.readouterr().out


class TestEnvironmentConfig:
    def test_provider_and_key_from_config(self, monkeypatch) -> None:
        monkeypatch.setattr(tiles, "MAP_TILES", "carto")
        monkeypatch.setattr(tiles, "CARTO_API_KEY", "env-key")

        source = tiles.resolve_tile_source()

        assert source.url.endswith("?key=env-key")
        assert "/rastertiles/light_all/" in source.url

    def test_explicit_argument_wins(self, monkeypatch) -> None:
        monkeypatch.setattr(tiles, "MAP_TILES", "carto")
        monkeypatch.setattr(tiles, "CARTO_API_KEY", "env-key")

        source = tiles.resolve_tile_source(provider="osm")

        assert source == tiles.OSM
