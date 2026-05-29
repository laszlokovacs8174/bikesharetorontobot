"""
Central configuration for Bike Share Toronto Bot.

All URLs, file paths, and constants live here so they can be
imported by any module without duplication.

Supports environment variable overrides:
    - ``BST_DATA_DIR``       — override the data directory
    - ``BST_STATION_TIMEOUT`` — override station fetch timeout (seconds)
    - ``BST_DOWNLOAD_TIMEOUT`` — override ridership download timeout (seconds)
"""

import os
from pathlib import Path

# --- Project paths ---

PACKAGE_DIR = Path(__file__).parent
PROJECT_ROOT = PACKAGE_DIR.parent
DATA_DIR = Path(os.environ.get("BST_DATA_DIR", PROJECT_ROOT / "data"))

# --- GBFS (General Bikeshare Feed Specification) ---

GBFS_JSON = (
    "https://ckan0.cf.opendata.inter.prod-toronto.ca"
    "/dataset/2b44db0d-eea9-442d-b038-79335368ad5a"
    "/resource/b69873a1-c180-4ccd-a970-514e434b4971"
    "/download/bike-share-gbfs-general-bikeshare-feed-specification.json"
)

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

# --- HTTP timeouts ---

STATION_FETCH_TIMEOUT = int(os.environ.get("BST_STATION_TIMEOUT", "15"))
RIDERSHIP_DOWNLOAD_TIMEOUT = int(os.environ.get("BST_DOWNLOAD_TIMEOUT", "120"))
