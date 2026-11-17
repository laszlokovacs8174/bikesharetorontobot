"""
Low-level GBFS (General Bikeshare Feed Specification) API client.

Fetches raw JSON from the two GBFS endpoints:
- station_information (static metadata)
- station_status (live availability)

Data source: https://open.toronto.ca/dataset/bike-share-toronto/
"""

from .._config import STATION_FETCH_TIMEOUT, STATION_INFO_URL, STATION_STATUS_URL
from ._http import session


def fetch_station_information() -> list[dict]:
    """
    Fetch all Bike Share Toronto station metadata.

    Returns a list of station dicts with fields: station_id, name, lat, lon,
    capacity, address, physical_configuration, is_charging_station, groups, etc.
    """
    resp = session.get(STATION_INFO_URL, timeout=STATION_FETCH_TIMEOUT)
    resp.raise_for_status()
    return resp.json()["data"]["stations"]


def fetch_station_status() -> list[dict]:
    """
    Fetch real-time availability for all stations.

    Returns a list of status dicts with fields: station_id,
    num_bikes_available, num_docks_available, num_bikes_available_types,
    is_installed, is_renting, is_returning, last_reported, etc.
    """
    resp = session.get(STATION_STATUS_URL, timeout=STATION_FETCH_TIMEOUT)
    resp.raise_for_status()
    return resp.json()["data"]["stations"]
