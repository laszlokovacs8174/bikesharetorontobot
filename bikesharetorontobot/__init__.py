"""
Bike Share Toronto Bot.

A Python toolbox for monitoring, analysing, and visualising
Bike Share Toronto data.
"""

from __future__ import annotations

__version__ = "1.4.0"

# ── Convenience re-exports for common use-cases ────────────────
# These make the package easier to use as a library:
#
#     from bikesharetorontobot import (
#         fetch_all_stations,
#         generate_station_map,
#         load_ridership,
#     )

from .api.ridership import download_ridership_data, list_available_years
from .formatting import pretty_print_station
from .models.station import Station
from .models.trip import Trip
from .services.capacity_service import analyse_capacity
from .services.geo_service import (
    haversine_metres,
    nearest_stations,
    od_flows,
    stations_to_geojson,
)
from .services.history_service import load_history
from .services.import_service import import_sources
from .services.station_service import (
    clear_cache as clear_station_cache,
)
from .services.station_service import (
    fetch_all_stations,
    find_station,
    system_summary,
)
from .services.trip_service import load_ridership, ridership_summary
from .viz.capacity_viz import generate_capacity_map
from .viz.map_viz import generate_station_map
from .viz.ridership_viz import generate_ridership_charts

__all__ = [
    "__version__",
    "Station",
    "Trip",
    "analyse_capacity",
    "clear_station_cache",
    "download_ridership_data",
    "fetch_all_stations",
    "find_station",
    "generate_capacity_map",
    "generate_ridership_charts",
    "generate_station_map",
    "haversine_metres",
    "import_sources",
    "list_available_years",
    "load_history",
    "load_ridership",
    "nearest_stations",
    "od_flows",
    "pretty_print_station",
    "ridership_summary",
    "stations_to_geojson",
    "system_summary",
]

