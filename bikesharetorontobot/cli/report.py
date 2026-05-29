"""
Full report — combines live station snapshot and historical ridership sample.

This was the original behaviour of ``main.py``.
"""

from datetime import datetime, timezone

from ..api.ridership import list_available_years
from ..models.trip import load_ridership, ridership_summary
from ..models.station import fetch_all_stations, system_summary


def run() -> None:
    """Print a full system report to stdout."""
    print("=" * 54)
    print("        Bike Share Toronto Bot")
    print("=" * 54)

    # ---- Live system snapshot ----
    print("\n>> Fetching live station data ...")
    summary = system_summary()
    print(
        "   System snapshot "
        f"({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}):"
    )
    print(
        f"   {summary['total_stations']} stations  |  "
        f"{summary['total_bikes_available']:,} bikes available  |  "
        f"{summary['total_docks_available']:,} free docks"
    )
    print(
        f"   {summary['mechanical_bikes']} mechanical / "
        f"{summary['ebikes']} e-bikes  |  "
        f"{summary['empty_stations']} empty / "
        f"{summary['full_stations']} full"
    )
    print(
        f"   Utilization: {summary['utilization_pct']}%  |  "
        f"{summary['charging_stations']} charging stations"
    )

    # ---- Historical ridership sample ----
    years = list_available_years()
    latest = years[-1]
    print(f"\n>> Loading historical ridership sample ({latest}) ...")
    rows = load_ridership(latest, max_rows=5000)
    rs = ridership_summary(rows)
    print(
        f"   Sample of {rs['total_trips']:,} trips from {latest}:"
    )
    print(
        f"   {rs['members']:,} members  |  {rs['casual']:,} casual  |  "
        f"avg {rs['avg_duration_minutes']} min"
    )

    # ---- Top stations from live data ----
    print("\n>> Busiest stations right now (most bikes available):")
    stations = fetch_all_stations()
    sorted_stations = sorted(
        [s for s in stations.values() if s.get("is_installed")],
        key=lambda s: s.get("num_bikes_available", 0),
        reverse=True,
    )[:5]
    for s in sorted_stations:
        print(
            f"   {s.get('name', '?'):50s}  "
            f"{s.get('num_bikes_available', 0):>3d} bikes  "
            f"({s.get('num_mechanical', 0)}m / {s.get('num_ebike', 0)}e)"
        )

    # ---- Most empty stations ----
    print("\n>> Emptiest stations right now:")
    sorted_empty = sorted(
        [s for s in stations.values() if s.get("is_installed")],
        key=lambda s: s.get("num_bikes_available", 0),
    )[:5]
    for s in sorted_empty:
        print(
            f"   {s.get('name', '?'):50s}  "
            f"{s.get('num_bikes_available', 0):>3d} bikes  "
            f"({s.get('num_docks_available', 0)} free docks)"
        )

    print("\n" + "=" * 54)
    print("  Done!  Try:")
    print("    python3 -m bikesharetorontobot map          -- interactive station map")
    print("    python3 -m bikesharetorontobot stations     -- station tools")
    print("    python3 -m bikesharetorontobot ridership    -- ridership tools")
    print("=" * 54)
