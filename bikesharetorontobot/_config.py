"""
Central configuration for Bike Share Toronto Bot.

All URLs, file paths, and constants live here so they can be
imported by any module without duplication.

Supports environment variable overrides:
    - ``BST_DATA_DIR``       — override the data directory
    - ``BST_STATION_TIMEOUT`` — override station fetch timeout (seconds)
    - ``BST_DOWNLOAD_TIMEOUT`` — override ridership download timeout (seconds)
    - ``BST_CACHE_TTL``      — override the in-memory station cache TTL (seconds)
    - ``BST_MAP_TILES``      — basemap provider: ``osm`` (default), ``carto``, ``custom``
    - ``BST_CARTO_API_KEY``  — CARTO basemap API key (required for ``carto``)
    - ``BST_CARTO_STYLE``    — CARTO raster style (default: ``light_all``)
    - ``BST_MAP_TILE_URL`` / ``BST_MAP_TILE_ATTRIBUTION`` / ``BST_MAP_TILE_MAX_ZOOM``
      — custom tile provider settings (used when ``BST_MAP_TILES=custom``)
    - ``BST_STATION_COORDS`` — station GeoJSON (e.g. from ``stations export``)
      used to resolve station IDs in ``ridership od`` instead of live GBFS
    - ``BST_HISTORY_DIR``    — directory for recorded station history
      (``stations record``), read by ``capacity`` when present
"""

import os
from pathlib import Path

# --- Project paths ---

PACKAGE_DIR = Path(__file__).parent
PROJECT_ROOT = PACKAGE_DIR.parent
DATA_DIR = Path(os.environ.get("BST_DATA_DIR", PROJECT_ROOT / "data"))

# --- GBFS (General Bikeshare Feed Specification) ---

STATION_INFO_URL = (
    "https://tor.publicbikesystem.net/ube/gbfs/v1/en/station_information"
)
STATION_STATUS_URL = (
    "https://tor.publicbikesystem.net/ube/gbfs/v1/en/station_status"
)

# --- Ridership Open Data ---

OPENDATA_BASE = (
    "https://opendata.toronto.ca"
    "/toronto.parking.authority/bike-share-toronto-ridership-data"
)

# Mapping of year -> filename on the open data portal
YEAR_FILES: dict[int, str] = {
    2014: "bikeshare-ridership-2014-2015.xlsx",
    2015: "bikeshare-ridership-2014-2015.xlsx",
    2016: "bikeshare-ridership-2016.xlsx",
    2017: "bikeshare-ridership-2017.zip",
    2018: "bikeshare-ridership-2018.zip",
    2019: "bikeshare-ridership-2019.zip",
    2020: "bikeshare-ridership-2020.zip",
    2021: "bikeshare-ridership-2021.zip",
    2022: "bikeshare-ridership-2022.zip",
    2023: "bikeshare-ridership-2023.zip",
    2024: "bikeshare-ridership-2024.zip",
    2025: "bikeshare-ridership-2025.zip",
    2026: "bikeshare-ridership-2026.zip",
}

# --- HTTP timeouts & caching ---

STATION_FETCH_TIMEOUT = int(os.environ.get("BST_STATION_TIMEOUT", "15"))
RIDERSHIP_DOWNLOAD_TIMEOUT = int(os.environ.get("BST_DOWNLOAD_TIMEOUT", "120"))
CACHE_TTL_SECONDS = int(os.environ.get("BST_CACHE_TTL", "30"))

# --- Map basemap tiles ---
#
# CARTO basemap tiles now require an API key (keyless requests return an
# "API KEY REQUIRED" placeholder tile), so the map defaults to OpenStreetMap.
# Set ``BST_MAP_TILES=carto`` plus ``BST_CARTO_API_KEY`` to use CARTO's pale
# basemap, or ``BST_MAP_TILES=custom`` with ``BST_MAP_TILE_URL`` for anything
# else (e.g. a self-hosted or Esri tile service).

MAP_TILES = os.environ.get("BST_MAP_TILES", "osm").strip().lower()
CARTO_API_KEY = os.environ.get("BST_CARTO_API_KEY", "").strip()
CARTO_STYLE = os.environ.get("BST_CARTO_STYLE", "light_all").strip()
MAP_TILE_URL = os.environ.get("BST_MAP_TILE_URL", "").strip()
MAP_TILE_ATTRIBUTION = os.environ.get("BST_MAP_TILE_ATTRIBUTION", "").strip()
MAP_TILE_MAX_ZOOM = int(os.environ.get("BST_MAP_TILE_MAX_ZOOM", "19"))

# --- Station coordinates for offline OD lookups ---
#
# ``ridership od`` joins trip station IDs to coordinates. Live GBFS only knows
# current stations, so point this at a previously exported GeoJSON
# (``stations export``) to resolve retired/re-IDed stations too.
STATION_COORDS = os.environ.get("BST_STATION_COORDS", "").strip()

# --- Station history (recorded GBFS snapshots) ---
#
# GBFS only describes "now" and no station-status history is published, so
# ``stations record`` polls the feed and stores hourly aggregates here. The
# ``capacity`` analysis picks them up automatically when present.
STATION_HISTORY_DIR = Path(
    os.environ.get("BST_HISTORY_DIR", DATA_DIR / "station_history")
)
