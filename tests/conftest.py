"""Shared fixtures for all tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest


# ── Helper to load fixture files ────────────────────────────────

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> Any:
    """Load a JSON fixture from tests/fixtures/."""
    path = FIXTURES_DIR / name
    with open(path) as f:
        return json.load(f)


# ── Sample station data ─────────────────────────────────────────

@pytest.fixture(scope="session")
def sample_station_info() -> list[dict]:
    """Sample station_information GBFS data (3 stations)."""
    return [
        {
            "station_id": "7000",
            "name": "Union Station",
            "lat": 43.6453,
            "lon": -79.3806,
            "address": "65 Front St W",
            "capacity": 30,
            "physical_configuration": "classic",
            "is_charging_station": False,
            "groups": ["Downtown", "Core"],
        },
        {
            "station_id": "7001",
            "name": "Spadina Station",
            "lat": 43.6675,
            "lon": -79.4036,
            "address": "300 Spadina Ave",
            "capacity": 20,
            "physical_configuration": "classic",
            "is_charging_station": False,
            "groups": ["Downtown", "West"],
        },
        {
            "station_id": "7002",
            "name": "Yorkville Village",
            "lat": 43.6712,
            "lon": -79.3905,
            "address": "100 Cumberland St",
            "capacity": 0,
            "physical_configuration": "classic",
            "is_charging_station": True,
            "groups": ["Midtown"],
        },
    ]


@pytest.fixture(scope="session")
def sample_station_status() -> list[dict]:
    """Sample station_status GBFS data."""
    return [
        {
            "station_id": "7000",
            "num_bikes_available": 12,
            "num_bikes_disabled": 1,
            "num_docks_available": 17,
            "num_docks_disabled": 0,
            "num_bikes_available_types": {"mechanical": 8, "ebike": 4},
            "is_installed": 1,
            "is_renting": 1,
            "is_returning": 1,
            "last_reported": 1700000000,
            "status": "ACTIVE",
        },
        {
            "station_id": "7001",
            "num_bikes_available": 0,
            "num_bikes_disabled": 0,
            "num_docks_available": 20,
            "num_docks_disabled": 0,
            "num_bikes_available_types": {"mechanical": 0, "ebike": 0},
            "is_installed": 1,
            "is_renting": 1,
            "is_returning": 1,
            "last_reported": 1700000100,
            "status": "ACTIVE",
        },
        {
            "station_id": "7002",
            "num_bikes_available": 20,
            "num_bikes_disabled": 0,
            "num_docks_available": 0,
            "num_docks_disabled": 0,
            "num_bikes_available_types": {"mechanical": 10, "ebike": 10},
            "is_installed": 1,
            "is_renting": 1,
            "is_returning": 1,
            "last_reported": 1700000200,
            "status": "ACTIVE",
        },
    ]


@pytest.fixture(scope="session")
def sample_station_status_offline() -> list[dict]:
    """Sample status where one station is offline."""
    return [
        {
            "station_id": "7000",
            "num_bikes_available": 12,
            "num_bikes_disabled": 1,
            "num_docks_available": 17,
            "num_docks_disabled": 0,
            "num_bikes_available_types": {"mechanical": 8, "ebike": 4},
            "is_installed": 1,
            "is_renting": 1,
            "is_returning": 1,
            "last_reported": 1700000000,
            "status": "ACTIVE",
        },
        {
            "station_id": "7001",
            "num_bikes_available": 5,
            "num_bikes_disabled": 0,
            "num_docks_available": 15,
            "num_docks_disabled": 0,
            "num_bikes_available_types": {"mechanical": 3, "ebike": 2},
            "is_installed": 0,
            "is_renting": 0,
            "is_returning": 0,
            "last_reported": 0,
            "status": "INACTIVE",
        },
    ]


# ── Sample trip data ────────────────────────────────────────────

@pytest.fixture(scope="session")
def sample_trip_dicts() -> list[dict]:
    """Sample trip rows as dicts (simulating CSV rows)."""
    return [
        {
            "Trip_Id": "1001",
            "Trip_Duration": "600",
            "Start_Station_Id": "7000",
            "Start_Time": "2024-06-01 08:30:00",
            "Start_Station_Name": "Union Station",
            "End_Station_Id": "7001",
            "End_Time": "2024-06-01 08:40:00",
            "End_Station_Name": "Spadina Station",
            "Bike_Id": "101",
            "User_Type": "Member",
            "Bike_Model": "classic",
        },
        {
            "Trip_Id": "1002",
            "Trip_Duration": "1200",
            "Start_Station_Id": "7002",
            "Start_Time": "2024-06-01 09:00:00",
            "Start_Station_Name": "Yorkville Village",
            "End_Station_Id": "7000",
            "End_Time": "2024-06-01 09:20:00",
            "End_Station_Name": "Union Station",
            "Bike_Id": "202",
            "User_Type": "Casual",
            "Bike_Model": "ebike",
        },
        {
            "Trip_Id": "1003",
            "Trip_Duration": "300",
            "Start_Station_Id": "7001",
            "Start_Time": "2024-06-01 07:45:00",
            "Start_Station_Name": "Spadina Station",
            "End_Station_Id": "7002",
            "End_Time": "2024-06-01 07:50:00",
            "End_Station_Name": "Yorkville Village",
            "Bike_Id": "303",
            "User_Type": "Member",
            "Bike_Model": "classic",
        },
    ]


@pytest.fixture(scope="session")
def sample_trip_dicts_lowercase_keys() -> list[dict]:
    """Alternative column naming (lowercase with underscores)."""
    return [
        {
            "trip_id": "2001",
            "trip_duration_seconds": "900",
            "start_station_id": "7000",
            "start_time": "2024-06-01 10:00:00",
            "start_station_name": "Union Station",
            "end_station_id": "7002",
            "end_time": "2024-06-01 10:15:00",
            "end_station_name": "Yorkville Village",
            "bike_id": "404",
            "user_type": "Member",
            "bike_model": "ebike",
        },
    ]


@pytest.fixture(scope="session")
def sample_trip_dicts_missing_fields() -> list[dict]:
    """Trip rows with some missing / None fields."""
    return [
        {
            "trip_id": None,
            "Trip_Duration": None,
            "Start_Station_Id": None,
            "Start_Time": None,
            "Start_Station_Name": None,
            "End_Station_Id": None,
            "End_Time": None,
            "End_Station_Name": None,
            "Bike_Id": None,
            "User_Type": None,
            "Bike_Model": None,
        },
    ]
