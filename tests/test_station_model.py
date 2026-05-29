"""Tests for bikesharetorontobot.models.station."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from bikesharetorontobot.models.station import Station, StationInfo, StationStatus


class TestStationInfo:
    """Tests for the StationInfo dataclass."""

    def test_defaults(self) -> None:
        """StationInfo should have sensible defaults."""
        info = StationInfo(station_id="7000", name="Test")
        assert info.station_id == "7000"
        assert info.name == "Test"
        assert info.lat is None
        assert info.lon is None
        assert info.address == ""
        assert info.capacity == 0
        assert info.physical_configuration == ""
        assert info.is_charging_station is False
        assert info.groups == []

    def test_with_all_fields(self) -> None:
        """StationInfo should accept all fields."""
        info = StationInfo(
            station_id="7000",
            name="Union Station",
            lat=43.6453,
            lon=-79.3806,
            address="65 Front St W",
            capacity=30,
            physical_configuration="classic",
            is_charging_station=True,
            groups=["Downtown", "Core"],
        )
        assert info.capacity == 30
        assert info.is_charging_station is True
        assert "Downtown" in info.groups

    def test_groups_are_independent(self) -> None:
        """Each StationInfo should have its own groups list (no shared mutable default)."""
        a = StationInfo(station_id="1", name="A", groups=["Downtown"])
        b = StationInfo(station_id="2", name="B")
        assert b.groups == []
        a.groups.append("Midtown")
        assert "Midtown" not in b.groups


class TestStationStatus:
    """Tests for the StationStatus dataclass."""

    def test_defaults(self) -> None:
        """StationStatus should have sensible defaults."""
        status = StationStatus(station_id="7000")
        assert status.station_id == "7000"
        assert status.num_bikes_available == 0
        assert status.num_bikes_disabled == 0
        assert status.num_docks_available == 0
        assert status.num_mechanical == 0
        assert status.num_ebike == 0
        assert status.status == "UNKNOWN"
        assert status.is_installed is False
        assert status.is_renting is False
        assert status.is_returning is False

    def test_with_values(self) -> None:
        """StationStatus should accept all fields."""
        status = StationStatus(
            station_id="7000",
            num_bikes_available=12,
            num_bikes_disabled=1,
            num_docks_available=17,
            num_mechanical=8,
            num_ebike=4,
            status="ACTIVE",
            is_installed=True,
            is_renting=True,
            is_returning=True,
            last_reported=1700000000,
        )
        assert status.num_bikes_available == 12
        assert status.is_installed is True


class TestStation:
    """Tests for the Station (combined) dataclass."""

    # ── Factory ────────────────────────────────────────────

    def test_from_dict(self) -> None:
        """from_dict should correctly create a Station from a merged dict."""
        data = {
            "station_id": "7000",
            "name": "Union Station",
            "lat": 43.6453,
            "lon": -79.3806,
            "address": "65 Front St W",
            "capacity": 30,
            "physical_configuration": "classic",
            "is_charging_station": True,
            "groups": ["Downtown"],
            "num_bikes_available": 12,
            "num_bikes_disabled": 1,
            "num_docks_available": 17,
            "num_docks_disabled": 0,
            "num_mechanical": 8,
            "num_ebike": 4,
            "status": "ACTIVE",
            "is_installed": True,
            "is_renting": True,
            "is_returning": True,
            "last_reported": 1700000000,
        }
        station = Station.from_dict(data)
        assert station.station_id == "7000"
        assert station.name == "Union Station"
        assert station.lat == 43.6453
        assert station.num_bikes_available == 12
        assert station.capacity == 30
        assert station.is_charging_station is True

    def test_from_dict_with_missing_fields(self) -> None:
        """from_dict should handle missing keys gracefully."""
        station = Station.from_dict({"station_id": "9999"})
        assert station.station_id == "9999"
        assert station.name == ""
        assert station.lat is None
        assert station.capacity == 0
        assert station.num_bikes_available == 0
        assert station.is_installed is False

    def test_from_dict_with_none_capacity(self) -> None:
        """from_dict should handle None capacity (treat as 0)."""
        station = Station.from_dict({"station_id": "1", "name": "X", "capacity": None})
        assert station.capacity == 0

    # ── is_online ──────────────────────────────────────────

    def test_is_online_when_installed_and_renting(self) -> None:
        """is_online should be True when both installed and renting."""
        s = Station(station_id="1", name="X", is_installed=True, is_renting=True)
        assert s.is_online is True

    def test_is_online_when_not_installed(self) -> None:
        """is_online should be False when not installed."""
        s = Station(station_id="1", name="X", is_installed=False, is_renting=True)
        assert s.is_online is False

    def test_is_online_when_not_renting(self) -> None:
        """is_online should be False when not renting."""
        s = Station(station_id="1", name="X", is_installed=True, is_renting=False)
        assert s.is_online is False

    # ── bike_ratio ─────────────────────────────────────────

    def test_bike_ratio_normal(self) -> None:
        """bike_ratio should be bikes / capacity."""
        s = Station(station_id="1", name="X", capacity=20, num_bikes_available=5)
        assert s.bike_ratio == 0.25

    def test_bike_ratio_zero_capacity(self) -> None:
        """bike_ratio should be 0 when capacity is 0."""
        s = Station(station_id="1", name="X", capacity=0, num_bikes_available=5)
        assert s.bike_ratio == 0.0

    def test_bike_ratio_full(self) -> None:
        """bike_ratio should be 1.0 when capacity equals bikes."""
        s = Station(station_id="1", name="X", capacity=10, num_bikes_available=10)
        assert s.bike_ratio == 1.0

    # ── dock_ratio ─────────────────────────────────────────

    def test_dock_ratio_normal(self) -> None:
        """dock_ratio should be free_docks / capacity."""
        s = Station(station_id="1", name="X", capacity=20, num_docks_available=15)
        assert s.dock_ratio == 0.75

    def test_dock_ratio_zero_capacity(self) -> None:
        """dock_ratio should be 0 when capacity is 0."""
        s = Station(station_id="1", name="X", capacity=0, num_docks_available=5)
        assert s.dock_ratio == 0.0

    # ── ebike_ratio ────────────────────────────────────────

    def test_ebike_ratio_normal(self) -> None:
        """ebike_ratio should be ebikes / capacity."""
        s = Station(station_id="1", name="X", capacity=20, num_ebike=4)
        assert s.ebike_ratio == 0.2

    def test_ebike_ratio_zero(self) -> None:
        """ebike_ratio should be 0 when capacity is 0."""
        s = Station(station_id="1", name="X", capacity=0, num_ebike=10)
        assert s.ebike_ratio == 0.0

    # ── is_empty / is_full ─────────────────────────────────

    def test_is_empty_true(self) -> None:
        """is_empty should be True when no bikes available."""
        s = Station(station_id="1", name="X", num_bikes_available=0)
        assert s.is_empty is True

    def test_is_empty_false(self) -> None:
        """is_empty should be False when bikes are available."""
        s = Station(station_id="1", name="X", num_bikes_available=1)
        assert s.is_empty is False

    def test_is_full_true(self) -> None:
        """is_full should be True when no docks available."""
        s = Station(station_id="1", name="X", num_docks_available=0)
        assert s.is_full is True

    def test_is_full_false(self) -> None:
        """is_full should be False when docks are available."""
        s = Station(station_id="1", name="X", num_docks_available=1)
        assert s.is_full is False

    # ── last_reported_dt ───────────────────────────────────

    def test_last_reported_dt_with_timestamp(self) -> None:
        """last_reported_dt should convert Unix timestamp to UTC datetime."""
        s = Station(station_id="1", name="X", last_reported=1700000000)
        dt = s.last_reported_dt
        assert dt is not None
        assert isinstance(dt, datetime)
        assert dt.tzinfo is timezone.utc

    def test_last_reported_dt_zero(self) -> None:
        """last_reported_dt should be None when last_reported is 0."""
        s = Station(station_id="1", name="X", last_reported=0)
        assert s.last_reported_dt is None

    # ── Edge cases ─────────────────────────────────────────

    def test_default_construction(self) -> None:
        """A Station created with no args should have sensible defaults."""
        s = Station(station_id="1", name="X")
        assert s.capacity == 0
        assert s.num_bikes_available == 0
        assert s.num_docks_available == 0
        assert s.num_mechanical == 0
        assert s.num_ebike == 0
        assert s.status == "UNKNOWN"
        assert s.is_installed is False
        assert s.is_renting is False
        assert s.groups == []

    def test_groups_independence(self) -> None:
        """Each Station should have its own groups list."""
        a = Station(station_id="1", name="A", groups=["Core"])
        b = Station(station_id="2", name="B")
        assert b.groups == []
        a.groups.append("Extra")
        assert "Extra" not in b.groups
