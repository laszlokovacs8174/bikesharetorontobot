#!/usr/bin/env python3
"""
Bike Share Toronto Bot.

A bot for monitoring, analysing, and visualising Bike Share Toronto data.

Modules
-------
ridership
    Historical trip data (2014-2026) from the City of Toronto Open Data portal.
stations
    Live station information and availability via the GBFS feed.
map_viz
    Interactive HTML map of live station data (folium).

Data sources
------------
- Ridership: https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/
- Stations:  https://open.toronto.ca/dataset/bike-share-toronto/
"""

from datetime import datetime, timezone

from ridership import (
    list_available_years,
    load_ridership,
    ridership_summary,
)
from stations import fetch_all_stations, system_summary, pretty_print_station


def main():
    print("=" * 54)
    print("        Bike Share Toronto Bot")
    print("=" * 54)

    # ---- Live system snapshot ----
    print("\n>> Fetching live station data ...")
    summary = system_summary()
    print(f"   System snapshot ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}):")
    print(f"   {summary['total_stations']} stations  |  "
          f"{summary['total_bikes_available']:,} bikes available  |  "
          f"{summary['total_docks_available']:,} free docks")
    print(f"   {summary['mechanical_bikes']} mechanical / {summary['ebikes']} e-bikes  |  "
          f"{summary['empty_stations']} empty / {summary['full_stations']} full")
    print(f"   Utilization: {summary['utilization_pct']}%  |  "
          f"{summary['charging_stations']} charging stations")

    # ---- Historical ridership sample ----
    years = list_available_years()
    latest = years[-1]
    print(f"\n>> Loading historical ridership sample ({latest}) ...")
    rows = load_ridership(latest, max_rows=5000)
    rs = ridership_summary(rows)
    print(f"   Sample of {rs['total_trips']:,} trips from {latest}:")
    print(f"   {rs['members']:,} members  |  {rs['casual']:,} casual  |  "
          f"avg {rs['avg_duration_minutes']} min")

    # ---- Top stations from live data ----
    print("\n>> Busiest stations right now (most bikes available):")
    stations = fetch_all_stations()
    sorted_stations = sorted(
        [s for s in stations.values() if s.get("is_installed")],
        key=lambda s: s.get("num_bikes_available", 0),
        reverse=True,
    )[:5]
    for s in sorted_stations:
        print(f"   {s.get('name', '?'):50s}  {s.get('num_bikes_available', 0):>3d} bikes  "
              f"({s.get('num_mechanical', 0)}m / {s.get('num_ebike', 0)}e)")

    # ---- Most empty stations ----
    print("\n>> Emptiest stations right now:")
    sorted_empty = sorted(
        [s for s in stations.values() if s.get("is_installed")],
        key=lambda s: s.get("num_bikes_available", 0),
    )[:5]
    for s in sorted_empty:
        print(f"   {s.get('name', '?'):50s}  {s.get('num_bikes_available', 0):>3d} bikes  "
              f"({s.get('num_docks_available', 0)} free docks)")

    print("\n" + "=" * 54)
    print("  Done!  Try:")
    print("    python3 map_viz.py          -- interactive station map (bike/dock toggle)")
    print("    python3 stations.py system  -- system snapshot")
    print("    python3 stations.py search  -- find a station by name")
    print("    python3 ridership.py summary 2025 -- historical trip data")
    print("=" * 54)


if __name__ == "__main__":
    main()
