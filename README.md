# Bike Share Toronto Bot

A Python toolbox for monitoring, analysing, and visualising [Bike Share Toronto](https://bikesharetoronto.com/) data.

Pulls from two City of Toronto Open Data datasets:

| Dataset | Description | Refresh rate |
|---|---|---|
| [Ridership Data](https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/) | 10+ years of historical trip records (2014–2026) | Monthly |
| [Bike Share Toronto (GBFS)](https://open.toronto.ca/dataset/bike-share-toronto/) | Real-time station locations, capacities & live availability | Real-time |

## Quick start

```bash
# Install dependencies
pip install -r requirements.txt

# See everything in action
python3 main.py

# Open an interactive live station map
python3 map_viz.py
```

## Requirements

- Python 3.8+
- [requests](https://pypi.org/project/requests/) — HTTP downloads
- [openpyxl](https://pypi.org/project/openpyxl/) — XLSX parsing (2014–2016 ridership data)
- [folium](https://pypi.org/project/folium/) — interactive map visualisation

## Modules

### `main.py` — Bot entry point

Combines a live system snapshot with a historical ridership sample:

```bash
python3 main.py
```

### `map_viz.py` — Interactive station map

Generates a standalone HTML map of all 1,000+ Bike Share Toronto stations,
coloured by real-time availability and superimposed on Toronto.

**Toggle between two views:**
- **🔍 Looking for a bike** — stations coloured by bike availability (green = plenty, red = empty)
- **🅿️ Looking for a dock** — stations coloured by free dock availability (green = lots of free docks, red = full)

```bash
# Generate and open in browser
python3 map_viz.py

# Save without auto-open
python3 map_viz.py --no-browser

# Custom output path
python3 map_viz.py -o ~/Desktop/todays_map.html
```

**Map features**

| Feature | Description |
|---|---|
| Colour (bike view) | Green 🟢 = plenty, Amber 🟡 = some, Red 🔴 = few/empty |
| Colour (dock view) | Green 🟢 = plenty of docks, Amber 🟡 = some, Red 🔴 = few left |
| Grey ⚪ | Station offline / not renting |
| Circle size | Proportional to station capacity |
| Click popup | Live details: bikes, docks, e‑bikes, disabled bikes, last updated |
| Layer toggle | Radio buttons in top-right corner to switch bike/dock view |
| Legend | Updates automatically when you switch views |
| System card | Top-left overlay with total bikes, docks, utilization |

### `stations.py` — Live station data (GBFS)

Fetches real-time data from the General Bikeshare Feed Specification.

```bash
# System-wide snapshot
python3 stations.py system

# Search stations by name or address
python3 stations.py search "Union Station"
python3 stations.py search "Spadina"

# Details for a specific station
python3 stations.py station 7033
```

**Key functions:**

```python
from stations import (
    fetch_all_stations,      # dict[station_id, merged info + status]
    system_summary,          # high-level system statistics
    find_station,            # search by name/address substring
    pretty_print_station,    # human-readable station details
)
```

### `ridership.py` — Historical ridership data

Downloads and parses trip data from the Open Data portal.

```bash
# Download a year's data
python3 ridership.py download 2025

# Summarise a year
python3 ridership.py summary 2025

# Quick peek (first N rows)
python3 ridership.py summary 2025 --sample 5000
```

**Key functions:**

```python
from ridership import (
    list_available_years,    # [2014, 2015, ..., 2026]
    download_ridership_data,  # download ZIP/XLSX to data/
    load_ridership,           # list[dict] — rows as dictionaries
    ridership_summary,        # total_trips, members, casual, avg duration
)
```

## Project structure

```
bikesharetorontobot/
├── main.py          # Entry point — live snapshot + historical summary
├── stations.py      # GBFS live station info and availability
├── ridership.py     # Historical ridership data download & analysis
├── map_viz.py       # Interactive folium map of live station data
├── requirements.txt # Python dependencies
├── data/            # Downloaded datasets & generated maps (gitignored)
└── README.md
```

## Data source details

### GBFS live feed

The [General Bikeshare Feed Specification](https://github.com/NABSA/gbfs) provides real-time station data via two JSON feeds:

- **station_information** — static metadata (names, coordinates, capacities)
- **station_status** — live availability (bikes, docks, status)

Bike Share Toronto's GBFS root:  
`https://tor.publicbikesystem.net/ube/gbfs/v1/en/`

### Ridership schema (2017+ CSV)

| Column | Type | Description |
|---|---|---|
| `Trip_Id` | integer | Unique trip identifier |
| `Trip_Duration` | integer | Duration in seconds |
| `Start_Station_Id` | integer | Origin station ID |
| `Start_Time` | datetime | Trip start time |
| `Start_Station_Name` | text | Origin station name |
| `End_Station_Id` | integer | Destination station ID |
| `End_Time` | datetime | Trip end time |
| `End_Station_Name` | text | Destination station name |
| `Bike_Id` | integer | Bike identifier |
| `User_Type` | text | `Member` (annual pass) or `Casual` (24/72 hr pass) |
| `Bike_Model` | text | Bike model name |

> **Older formats:** 2014–2015 uses an aggregated schema with `Casual`/`Registered`/`Total` columns. 2016 uses per-trip XLSX with slightly different column names. Both are handled automatically by `ridership.py`.

### Station schema (GBFS)

**station_information**

| Field | Description |
|---|---|
| `station_id` | Unique station ID |
| `name` | Intersection / landmark name |
| `lat`, `lon` | Coordinates |
| `address` | Street address |
| `capacity` | Total docking points |
| `physical_configuration` | REGULAR, VAULT, ELECTRICBIKESTATION, SMARTMAPFRAME |
| `is_charging_station` | Has e-bike charging |
| `groups` | Neighbourhood / district tags |

**station_status**

| Field | Description |
|---|---|
| `num_bikes_available` | Bikes currently docked |
| `num_bikes_available_types` | Breakdown: `mechanical`, `ebike` |
| `num_docks_available` | Free docks |
| `num_bikes_disabled`, `num_docks_disabled` | Out-of-service equipment |
| `status` | IN_SERVICE, etc. |
| `is_installed`, `is_renting`, `is_returning` | Operational flags |
| `last_reported` | Unix timestamp |

## Licence

The data used by this project is provided under the  
[Open Government Licence – Toronto](https://open.toronto.ca/open-data-licence/).
