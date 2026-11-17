"""
Full report — combines live station snapshot and historical ridership sample.

This was the original behaviour of ``main.py``.
"""

from datetime import datetime, timezone

from ..api.ridership import list_available_years
from ..services.station_service import (
    fetch_all_stations as fetch_all_stations,
)
from ..services.station_service import (
    system_summary as system_summary,
)
from ..services.trip_service import (
    load_ridership as load_ridership,
)
from ..services.trip_service import (
    ridership_summary as ridership_summary,
)


def run(args=None) -> int:
    """Print a full system report to stdout (default command)."""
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
    print("\n>> Most stocked stations right now (most bikes available):")
    stations = fetch_all_stations()
    sorted_stations = sorted(
        [s for s in stations.values() if s.is_installed],
        key=lambda s: s.num_bikes_available,
        reverse=True,
    )[:5]
    for s in sorted_stations:
        print(
            f"   {s.name:50s}  "
            f"{s.num_bikes_available:>3d} bikes  "
            f"({s.num_mechanical}m / {s.num_ebike}e)"
        )

    # ---- Most empty stations ----
    print("\n>> Emptiest stations right now:")
    sorted_empty = sorted(
        [s for s in stations.values() if s.is_installed],
        key=lambda s: s.num_bikes_available,
    )[:5]
    for s in sorted_empty:
        print(
            f"   {s.name:50s}  "
            f"{s.num_bikes_available:>3d} bikes  "
            f"({s.num_docks_available} free docks)"
        )

    print("\n" + "=" * 54)
    print("  Done!  Try:")
    print("    python3 -m bikesharetorontobot map          -- interactive station map")
    print("    python3 -m bikesharetorontobot stations     -- station tools")
    print("    python3 -m bikesharetorontobot ridership    -- ridership tools")
    print("=" * 54)
    return 0

