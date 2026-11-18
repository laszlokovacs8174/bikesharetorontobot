"""Live data contract tests.

These make real network calls and are deselected by default
(``addopts = -m 'not network'``). Run them with::

    pytest -m network

They are also wired into the nightly CI job.
"""

from __future__ import annotations

import pytest
import requests

from bikesharetorontobot._config import (
    OPENDATA_BASE,
    STATION_INFO_URL,
    STATION_STATUS_URL,
    YEAR_FILES,
)

pytestmark = pytest.mark.network

TIMEOUT = 30


def test_gbfs_station_status_schema() -> None:
    payload = requests.get(STATION_STATUS_URL, timeout=TIMEOUT).json()
    stations = payload["data"]["stations"]
    assert stations, "GBFS station_status returned no stations"

    station = stations[0]
    for key in (
        "station_id",
        "num_bikes_available",
        "num_docks_available",
        "num_bikes_available_types",
        "is_installed",
        "is_renting",
        "last_reported",
    ):
        assert key in station, f"missing GBFS status field: {key}"

    types = station["num_bikes_available_types"]
    assert {"mechanical", "ebike"} <= set(types)


def test_gbfs_station_information_schema() -> None:
    payload = requests.get(STATION_INFO_URL, timeout=TIMEOUT).json()
    stations = payload["data"]["stations"]
    assert stations, "GBFS station_information returned no stations"

    station = stations[0]
    for key in ("station_id", "name", "lat", "lon", "capacity"):
        assert key in station, f"missing GBFS information field: {key}"


@pytest.mark.parametrize("year", sorted(YEAR_FILES))
def test_ridership_file_exists(year: int) -> None:
    url = f"{OPENDATA_BASE}/{YEAR_FILES[year]}"
    response = requests.head(url, timeout=TIMEOUT, allow_redirects=True)
    assert response.status_code == 200, f"{year}: {url}"
    assert int(response.headers.get("Content-Length", "0")) > 0


def test_default_basemap_tiles_are_available() -> None:
    """The default map tiles must be real images, not a provider watermark."""
    from bikesharetorontobot import __version__
    from bikesharetorontobot.viz.tiles import resolve_tile_source

    source = resolve_tile_source()
    url = (
        source.url.replace("{z}", "14").replace("{x}", "4826").replace("{y}", "5892")
    )
    response = requests.get(
        url,
        timeout=TIMEOUT,
        headers={"User-Agent": f"bikesharetorontobot/{__version__}"},
    )
    assert response.status_code == 200, url
    assert response.headers["Content-Type"].startswith("image/png")
    # CARTO's "API KEY REQUIRED" placeholder is ~2 KB; real tiles are larger.
    assert len(response.content) > 5000, "expected a real tile, not a watermark"
