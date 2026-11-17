"""Tests for bikesharetorontobot.services.station_service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from bikesharetorontobot.formatting import pretty_print_station
from bikesharetorontobot.models.station import Station
from bikesharetorontobot.services import station_service
from bikesharetorontobot.services.station_service import (
    build_station_map,
    clear_cache,
    fetch_all_stations,
    find_station,
    get_station,
    system_summary,
)


class TestBuildStationMap:
    """Tests for build_station_map — merging info + status."""

    def test_basic_merge(self, sample_station_info, sample_station_status) -> None:
        """Should merge info and status into Station objects by station_id."""
        stations = build_station_map(sample_station_info, sample_station_status)

        assert len(stations) == 3
        assert "7000" in stations
        assert "7001" in stations
        assert "7002" in stations

        # Station 7000 — fully populated
        s = stations["7000"]
        assert s.station_id == "7000"
        assert s.name == "Union Station"
        assert s.lat == 43.6453
        assert s.lon == -79.3806
        assert s.address == "65 Front St W"
        assert s.capacity == 30
        assert s.num_bikes_available == 12
        assert s.num_bikes_disabled == 1
        assert s.num_docks_available == 17
        assert s.num_docks_disabled == 0
        assert s.num_mechanical == 8
        assert s.num_ebike == 4
        assert s.is_installed is True
        assert s.is_renting is True
        assert s.is_returning is True
        assert s.status == "ACTIVE"
        assert s.last_reported == 1700000000
        assert "Downtown" in s.groups
        assert s.is_charging_station is False

    def test_empty_station(self, sample_station_info, sample_station_status) -> None:
        """Station 7001 has no bikes — should be empty."""
        stations = build_station_map(sample_station_info, sample_station_status)
        s = stations["7001"]
        assert s.num_bikes_available == 0
        assert s.num_docks_available == 20
        assert s.is_empty is True
        assert s.is_full is False

    def test_full_station(self, sample_station_info, sample_station_status) -> None:
        """Station 7002 has no free docks — should be full."""
        stations = build_station_map(sample_station_info, sample_station_status)
        s = stations["7002"]
        assert s.num_docks_available == 0
        assert s.is_full is True
        assert s.is_charging_station is True

    def test_info_without_status(self, sample_station_info) -> None:
        """Station info without matching status should have default live values."""
        stations = build_station_map(sample_station_info, [])
        s = stations["7000"]
        assert s.num_bikes_available == 0
        assert s.is_installed is False
        assert s.status == "UNKNOWN"

    def test_extra_status_ignored(self, sample_station_info) -> None:
        """Status entries without matching info should be ignored."""
        status_extra = [
            {"station_id": "9999", "num_bikes_available": 10, "status": "ACTIVE"}
        ]
        stations = build_station_map(sample_station_info, status_extra)
        assert "9999" not in stations
        assert len(stations) == 3

    def test_station_with_zero_capacity(self, sample_station_info, sample_station_status) -> None:
        """Station with capacity 0 should have 0 ratios."""
        stations = build_station_map(sample_station_info, sample_station_status)
        s = stations["7002"]
        assert s.capacity == 0
        assert s.bike_ratio == 0.0
        assert s.dock_ratio == 0.0
        assert s.ebike_ratio == 0.0


class TestSystemSummary:
    """Tests for system_summary."""

    def test_summary_basic(self, sample_station_info, sample_station_status) -> None:
        """Summary should correctly aggregate station data."""
        with patch(
            "bikesharetorontobot.services.station_service.fetch_all_stations",
            return_value=build_station_map(sample_station_info, sample_station_status),
        ):
            summary = system_summary()

        assert summary.total_stations == 3
        assert summary.active_stations == 3
        assert summary.total_capacity == 50  # 30 + 20 + 0
        assert summary.total_bikes_available == 32  # 12 + 0 + 20
        assert summary.total_docks_available == 37  # 17 + 20 + 0
        assert summary.mechanical_bikes == 18  # 8 + 0 + 10
        assert summary.ebikes == 14  # 4 + 0 + 10
        assert summary.empty_stations == 1  # 7001
        assert summary.full_stations == 1  # 7002
        assert summary.charging_stations == 1  # 7002
        assert summary.utilization_pct == 64.0  # (32/50) * 100

    def test_summary_dict_access(self, sample_station_info, sample_station_status) -> None:
        """SystemSummary should support both dict and attribute access."""
        with patch(
            "bikesharetorontobot.services.station_service.fetch_all_stations",
            return_value=build_station_map(sample_station_info, sample_station_status),
        ):
            summary = system_summary()

        # Dict access
        assert summary["total_stations"] == 3
        # Attribute access
        assert summary.total_stations == 3
        # __getattr__ raises AttributeError for missing keys
        with pytest.raises(AttributeError):
            _ = summary.nonexistent

    def test_summary_empty_system(self) -> None:
        """Summary with no stations should return zeros."""
        with patch(
            "bikesharetorontobot.services.station_service.fetch_all_stations",
            return_value={},
        ):
            summary = system_summary()

        assert summary.total_stations == 0
        assert summary.total_capacity == 0
        assert summary.total_bikes_available == 0
        assert summary.utilization_pct == 0.0


class TestSystemSummaryOffline:
    """Stations without a live status are not 'empty' or 'full'."""

    def test_no_status_is_not_empty_or_full(self, sample_station_info) -> None:
        """Stations present in the info feed but missing from status."""
        stations = build_station_map(sample_station_info, [])
        with patch(
            "bikesharetorontobot.services.station_service.fetch_all_stations",
            return_value=stations,
        ):
            summary = system_summary()

        assert summary.total_stations == 3
        assert summary.active_stations == 0
        assert summary.empty_stations == 0
        assert summary.full_stations == 0

    def test_offline_station_is_not_counted(
        self, sample_station_info, sample_station_status_offline
    ) -> None:
        """7000 is online; 7001 is installed/renting 0; 7002 has no status."""
        stations = build_station_map(
            sample_station_info, sample_station_status_offline
        )
        with patch(
            "bikesharetorontobot.services.station_service.fetch_all_stations",
            return_value=stations,
        ):
            summary = system_summary()

        assert summary.total_stations == 3
        assert summary.active_stations == 1
        assert summary.empty_stations == 0
        assert summary.full_stations == 0


class TestFindStation:
    """Tests for find_station."""

    def _make_stations(self) -> dict[str, Station]:
        """Helper to create a small station map."""
        return {
            "7000": Station(
                station_id="7000",
                name="Union Station",
                address="65 Front St W",
            ),
            "7001": Station(
                station_id="7001",
                name="Spadina Station",
                address="300 Spadina Ave",
            ),
            "7777": Station(
                station_id="7777",
                name="Union Station Bus Terminal",
                address="81 Bay St",
            ),
        }

    def test_search_by_name_exact(self) -> None:
        """Search should match station name."""
        stations = self._make_stations()
        results = find_station(stations, "Union Station")
        assert len(results) == 2  # "Union Station" and "Union Station Bus Terminal"

    def test_search_by_name_partial(self) -> None:
        """Search should do substring matching."""
        stations = self._make_stations()
        results = find_station(stations, "Spadina")
        assert len(results) == 1
        assert results[0].station_id == "7001"

    def test_search_by_address(self) -> None:
        """Search should match address."""
        stations = self._make_stations()
        results = find_station(stations, "Front")
        assert len(results) == 1
        assert results[0].station_id == "7000"

    def test_search_by_station_id(self) -> None:
        """Search should match station_id."""
        stations = self._make_stations()
        results = find_station(stations, "7777")
        assert len(results) == 1
        assert results[0].name == "Union Station Bus Terminal"

    def test_search_case_insensitive(self) -> None:
        """Search should be case-insensitive."""
        stations = self._make_stations()
        results = find_station(stations, "union")
        assert len(results) == 2

    def test_search_no_results(self) -> None:
        """Search with no matches should return empty list."""
        stations = self._make_stations()
        results = find_station(stations, "zzzzzz")
        assert results == []

    def test_search_empty_query(self) -> None:
        """Empty query should match everything (empty string in all strings)."""
        stations = self._make_stations()
        results = find_station(stations, "")
        assert len(results) == 3

    def test_search_empty_stations(self) -> None:
        """Search on empty dict should return empty list."""
        results = find_station({}, "anything")
        assert results == []


class TestGetStation:
    """Tests for get_station."""

    def test_get_existing(self) -> None:
        """get_station should return the station if it exists."""
        stations = {
            "7000": Station(station_id="7000", name="Union Station"),
        }
        s = get_station(stations, "7000")
        assert s is not None
        assert s.name == "Union Station"

    def test_get_missing(self) -> None:
        """get_station should return None for non-existent ID."""
        s = get_station({}, "9999")
        assert s is None


class TestPrettyPrintStation:
    """Tests for pretty_print_station."""

    def test_print_output(self, capsys) -> None:
        """pretty_print_station should print station details."""
        s = Station(
            station_id="7000",
            name="Union Station",
            lat=43.6453,
            lon=-79.3806,
            address="65 Front St W",
            capacity=30,
            num_bikes_available=12,
            num_bikes_disabled=1,
            num_docks_available=17,
            num_docks_disabled=0,
            num_mechanical=8,
            num_ebike=4,
            is_installed=True,
            is_renting=True,
            status="ACTIVE",
            groups=["Downtown", "Core"],
            last_reported=1700000000,
        )
        pretty_print_station(s)
        captured = capsys.readouterr()
        assert "Union Station" in captured.out
        assert "7000" in captured.out
        assert "65 Front St W" in captured.out
        assert "12 bikes" in captured.out
        assert "8 mech" in captured.out
        assert "4 ebike" in captured.out
        assert "17 free" in captured.out
        assert "30 total" in captured.out
        assert "ACTIVE" in captured.out
        assert "Downtown, Core" in captured.out

    def test_print_minimal_station(self, capsys) -> None:
        """pretty_print_station should handle minimal stations."""
        s = Station(station_id="9999", name="Test")
        pretty_print_station(s)
        captured = capsys.readouterr()
        assert "Test" in captured.out
        assert "9999" in captured.out
        assert "N/A" in captured.out  # for address and timestamp


class TestCache:
    """Tests for the in-memory cache (via clear_cache)."""

    def test_clear_cache(self) -> None:
        """clear_cache should not raise."""
        # Just verify it runs without error
        clear_cache()
        clear_cache()
        clear_cache()
        assert True


class TestCacheBehaviour:
    """Tests for the station cache TTL and bypass."""

    def setup_method(self) -> None:
        clear_cache()

    def test_second_call_uses_cache(self, sample_station_info, sample_station_status):
        with patch.object(
            station_service,
            "fetch_station_information",
            return_value=sample_station_info,
        ) as info_fetch, patch.object(
            station_service,
            "fetch_station_status",
            return_value=sample_station_status,
        ):
            first = fetch_all_stations()
            second = fetch_all_stations()

        assert info_fetch.call_count == 1
        assert first is second

    def test_use_cache_false_refetches(self, sample_station_info, sample_station_status):
        with patch.object(
            station_service,
            "fetch_station_information",
            return_value=sample_station_info,
        ) as info_fetch, patch.object(
            station_service,
            "fetch_station_status",
            return_value=sample_station_status,
        ):
            fetch_all_stations(use_cache=False)
            fetch_all_stations(use_cache=False)

        assert info_fetch.call_count == 2

    def test_expired_cache_refetches(self, sample_station_info, sample_station_status):
        with patch.object(
            station_service,
            "fetch_station_information",
            return_value=sample_station_info,
        ), patch.object(
            station_service,
            "fetch_station_status",
            return_value=sample_station_status,
        ):
            fetch_all_stations()

        stations, _ = station_service._cache[station_service._CACHE_KEY]
        station_service._cache[station_service._CACHE_KEY] = (
            stations,
            datetime.now(timezone.utc) - timedelta(seconds=120),
        )

        with patch.object(
            station_service,
            "fetch_station_information",
            return_value=sample_station_info,
        ) as info_fetch, patch.object(
            station_service,
            "fetch_station_status",
            return_value=sample_station_status,
        ):
            fetch_all_stations()

        assert info_fetch.call_count == 1

    def test_cache_ttl_is_configurable(
        self, monkeypatch, sample_station_info, sample_station_status
    ):
        monkeypatch.setattr(station_service, "CACHE_TTL_SECONDS", 0)
        with patch.object(
            station_service,
            "fetch_station_information",
            return_value=sample_station_info,
        ) as info_fetch, patch.object(
            station_service,
            "fetch_station_status",
            return_value=sample_station_status,
        ):
            fetch_all_stations()
            fetch_all_stations()

        assert info_fetch.call_count == 2
