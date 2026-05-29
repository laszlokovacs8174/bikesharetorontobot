# Bike Share Toronto Bot

A bot for monitoring, downloading, analysing, and **visualising** [Bike Share Toronto](https://bikesharetoronto.com/) data.

Integrates two datasets from the [City of Toronto Open Data portal](https://open.toronto.ca/):

| Dataset | Description | Refresh |
|---|---|---|
| [Ridership Data](https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/) | Historical trip data (2014–2026) | Monthly |
| [Bike Share Toronto (GBFS)](https://open.toronto.ca/dataset/bike-share-toronto/) | Real-time station locations & live availability | Real-time |

## Requirements

```bash
pip install -r requirements.txt
```

Dependencies: `requests`, `openpyxl`, `folium`.

## Usage

### Interactive station map 🗺️

Generates a live HTML map of all 1,000+ Bike Share Toronto stations, coloured by availability:

```bash
python3 map_viz.py
```

- **Green** 🟢 — plenty of bikes (> 60%)
- **Amber** 🟡 — moderate (20–60%)
- **Red** 🔴 — nearly empty (< 20%)
- **Grey** ⚪ — offline / temporarily out of service
- Circle size = station capacity
- Click any station for a popup with live details (bikes, docks, e-bikes, last updated)
- System summary and legend are overlaid on the map

```bash
# Save to a custom location without auto-opening
python3 map_viz.py -o ~/Desktop/my_map.html --no-browser
```

### Run the bot (historical + live snapshot)

```bash
python3 main.py
```

### Live station data (`stations.py`)

```bash
# System-wide snapshot
python3 stations.py system

# Search stations by name
python3 stations.py search Union
python3 stations.py search "Spadina"

# Live info for a specific station by ID
python3 stations.py station 7033
```

### Historical ridership data (`ridership.py`)

```bash
# Download data for a specific year
python3 ridership.py download 2024

# Summarise a year
python3 ridership.py summary 2024

# Quick peek (first 1000 rows)
python3 ridership.py summary 2024 --sample 1000
```

### As a library

```python
from ridership import load_ridership, ridership_summary
from stations import fetch_all_stations, system_summary, find_station

# Historical
rows = load_ridership(2025, max_rows=5000)
summary = ridership_summary(rows)

# Live
live = system_summary()
stations = fetch_all_stations()
union = find_station(stations, "Union")
```

## Data source details

### GBFS Live Feed

The live station data uses the [General Bikeshare Feed Specification](https://github.com/NABSA/gbfs):

| Feed | URL |
|---|---|
| GBFS discovery | `https://tor.publicbikesystem.net/ube/gbfs/v1/en` |
| Station information | `station_information` — names, locations, capacities |
| Station status | `station_status` — real-time bike/dock counts |

### Schema (GBFS station_information)

| Field | Description |
|---|---|
| `station_id` | Unique station identifier |
| `name` | Station name (intersection / landmark) |
| `lat` / `lon` | Coordinates |
| `address` | Street address |
| `capacity` | Total docking points |
| `physical_configuration` | REGULAR, VAULT, ELECTRICBIKESTATION, SMARTMAPFRAME |
| `is_charging_station` | Whether it has e-bike charging |
| `groups` | Neighbourhood / district tags |

### Schema (GBFS station_status)

| Field | Description |
|---|---|
| `num_bikes_available` | Total bikes currently at the station |
| `num_bikes_available_types` | Breakdown: `mechanical` and `ebike` |
| `num_docks_available` | Free docking points |
| `num_bikes_disabled` | Broken / unrideable bikes |
| `num_docks_disabled` | Broken docks |
| `status` | IN_SERVICE, etc. |
| `is_renting` / `is_returning` | Whether the station can rent/return |
| `last_reported` | Unix timestamp of last update |

### Schema (Ridership CSV — 2017+)

| Column | Description |
|---|---|
| `Trip_Id` | Unique trip identifier |
| `Trip_Duration` | Duration in seconds |
| `Start_Station_Id` | Origin station ID |
| `Start_Time` | Trip start time |
| `Start_Station_Name` | Origin station name |
| `End_Station_Id` | Destination station ID |
| `End_Time` | Trip end time |
| `End_Station_Name` | Destination station name |
| `Bike_Id` | Bike identifier |
| `User_Type` | `Member` (annual pass) or `Casual` (24/72 hr pass) |
| `Bike_Model` | Bike model name |

> **Note:** 2014–2015 uses older schema with aggregated counts. 2016 uses per-trip XLSX with slightly different column naming.

## Project structure

```
bikesharetorontobot/
├── main.py          # Bot entry point — combines live + historical data
├── stations.py      # GBFS live station information & status
├── ridership.py     # Historical ridership download & analysis
├── map_viz.py       # Interactive HTML map of live station data
├── requirements.txt # Python dependencies
├── data/            # Downloaded data files & generated maps (gitignored)
└── README.md
```

## Licence

Data: [Open Government Licence – Toronto](https://open.toronto.ca/open-data-licence/)
