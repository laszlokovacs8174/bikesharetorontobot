"""
Bike Share Toronto Bot.

A Python toolbox for monitoring, analysing, and visualising
Bike Share Toronto data.
"""

from __future__ import annotations

__version__ = "1.0.0"

# ── Convenience re-exports for common use-cases ────────────────
# These make the package easier to use as a library:
#
#     from bikesharetorontobot import (
#         fetch_all_stations,
#         generate_station_map,
#         load_ridership,
#     )

from .services.station_service import (
    fetch_all_stations as fetch_all_stations,
    system_summary as system_summary,
    find_station as find_station,
    pretty_print_station as pretty_print_station,
    clear_cache as clear_station_cache,
)
from .services.trip_service import (
    load_ridership as load_ridership,
    ridership_summary as ridership_summary,
)
from .viz.map_viz import generate_station_map as generate_station_map
from .viz.ridership_viz import generate_ridership_charts as generate_ridership_charts
from .api.ridership import (
    list_available_years as list_available_years,
    download_ridership_data as download_ridership_data,
)
from .models.station import (
    Station as Station,
    StationInfo as StationInfo,
    StationStatus as StationStatus,
)
from .models.trip import Trip as Trip

