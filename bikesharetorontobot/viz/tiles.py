"""
Map basemap (tile) providers.

CARTO basemap tiles now require an API key; without one they return a small
"API KEY REQUIRED" placeholder image. The map therefore defaults to
OpenStreetMap tiles, which need no key. CARTO can be enabled with
``BST_MAP_TILES=carto`` + ``BST_CARTO_API_KEY``, and any other provider can be
used with ``BST_MAP_TILES=custom`` + ``BST_MAP_TILE_URL``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import quote

from .._config import (
    CARTO_API_KEY,
    CARTO_STYLE,
    MAP_TILE_ATTRIBUTION,
    MAP_TILE_MAX_ZOOM,
    MAP_TILE_URL,
    MAP_TILES,
)

OSM_ATTRIBUTION = (
    '&copy; <a href="https://www.openstreetmap.org/copyright">'
    "OpenStreetMap</a> contributors"
)
CARTO_ATTRIBUTION = (
    OSM_ATTRIBUTION
    + ' &copy; <a href="https://carto.com/attributions">CARTO</a>'
)

_SAFE_STYLE = re.compile(r"^[A-Za-z0-9_-]+$")


@dataclass(frozen=True)
class TileSource:
    """A Leaflet tile layer configuration."""

    url: str
    attribution: str
    max_zoom: int = 19
    subdomains: str = "abc"


OSM = TileSource(
    url="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution=OSM_ATTRIBUTION,
    max_zoom=19,
)


def carto_tile_source(
    key: str,
    style: Optional[str] = None,
    max_zoom: Optional[int] = None,
) -> TileSource:
    """Build a CARTO raster tile source for the given API key."""
    style = (style or CARTO_STYLE or "light_all").strip()
    if not _SAFE_STYLE.match(style):
        style = "light_all"
    encoded_key = quote(key.strip(), safe="")
    return TileSource(
        url=(
            "https://basemaps.cartocdn.com/rastertiles/"
            f"{style}/{{z}}/{{x}}/{{y}}.png?key={encoded_key}"
        ),
        attribution=CARTO_ATTRIBUTION,
        max_zoom=max_zoom or 20,
    )


def resolve_tile_source(
    provider: Optional[str] = None,
    carto_key: Optional[str] = None,
) -> TileSource:
    """
    Resolve the configured basemap provider.

    Precedence: explicit arguments, then environment-driven config, then the
    OpenStreetMap default. Misconfiguration falls back to OSM with a warning so
    the map always renders.
    """
    selected = (provider or MAP_TILES or "osm").strip().lower()
    key = CARTO_API_KEY if carto_key is None else carto_key.strip()

    if selected == "carto":
        if key:
            return carto_tile_source(key)
        print("[WARN] BST_CARTO_API_KEY is not set; using OpenStreetMap tiles.")
        return OSM

    if selected == "custom":
        if MAP_TILE_URL:
            return TileSource(
                url=MAP_TILE_URL,
                attribution=MAP_TILE_ATTRIBUTION or OSM_ATTRIBUTION,
                max_zoom=MAP_TILE_MAX_ZOOM,
            )
        print("[WARN] BST_MAP_TILE_URL is not set; using OpenStreetMap tiles.")
        return OSM

    if selected not in ("osm", ""):
        print(f"[WARN] Unknown BST_MAP_TILES value {selected!r}; using OpenStreetMap tiles.")
    return OSM
