"""Tests for the default full report."""

from __future__ import annotations

from bikesharetorontobot.cli import report
from bikesharetorontobot.models.station import Station
from bikesharetorontobot.models.trip import Trip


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


def test_run_prints_report(monkeypatch, capsys) -> None:
    stations = {
        "7000": Station(
            station_id="7000",
            name="Union Station",
            capacity=30,
            num_bikes_available=12,
            num_docks_available=17,
            num_mechanical=8,
            num_ebike=4,
            is_installed=True,
            is_renting=True,
        ),
        "7001": Station(
            station_id="7001",
            name="Spadina Station",
            capacity=20,
            num_bikes_available=0,
            num_docks_available=20,
            is_installed=True,
            is_renting=True,
        ),
    }
    trips = [Trip(trip_id=1, user_type="Member", trip_duration_seconds=600)]

    monkeypatch.setattr(report, "system_summary", _summary)
    monkeypatch.setattr(report, "fetch_all_stations", lambda: stations)
    monkeypatch.setattr(report, "list_available_years", lambda: [2024, 2025])
    monkeypatch.setattr(report, "load_ridership", lambda year, max_rows=None: trips)
    monkeypatch.setattr(
        report,
        "ridership_summary",
        lambda rows: {
            "total_trips": 1,
            "members": 1,
            "casual": 0,
            "avg_duration_minutes": 10.0,
        },
    )

    assert report.run() == 0
    out = capsys.readouterr().out
    assert "Bike Share Toronto Bot" in out
    assert "3 stations" in out
    assert "1,234 bikes available" in out
    assert "Sample of 1 trips from 2025" in out
    assert "Most stocked stations" in out
    assert "Union Station" in out
    assert "Emptiest stations" in out
