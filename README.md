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

# Or install the package in editable mode (recommended)
pip install -e .

# See everything in action
python3 -m bikesharetorontobot
```

## Requirements

- Python 3.8+
- [requests](https://pypi.org/project/requests/) — HTTP downloads
- [openpyxl](https://pypi.org/project/openpyxl/) — XLSX parsing (2014–2016 ridership data)
- [folium](https://pypi.org/project/folium/) — interactive map visualisation
- [pyngrok](https://pypi.org/project/pyngrok/) — *(optional)* public URL tunnel for mobile access from anywhere

## Usage

### Full report (live snapshot + historical sample)

```bash
python3 -m bikesharetorontobot
```

Prints a system-wide live snapshot (total stations, bikes, e-bikes, docks,
utilization) and a sample of historical ridership for the latest year, plus
the top busiest and emptiest stations right now.

### Interactive station map

Generates a standalone HTML map of all 1,000+ Bike Share Toronto stations,
coloured by real-time availability and superimposed on Toronto. Three
toggleable views: looking for a bike, looking for a dock, or looking for an
e‑bike.

#### Generate and save

```bash
python3 -m bikesharetorontobot map
python3 -m bikesharetorontobot map --no-browser
python3 -m bikesharetorontobot map -o ~/Desktop/todays_map.html
```

#### Serve live — access on your phone

Serve the map via a lightweight HTTP server and open it on your phone:

```bash
# On the same Wi-Fi network
python3 -m bikesharetorontobot map serve

# From anywhere (phone on cellular/LTE/5G) via Ngrok tunnel
# First install: pip install pyngrok
python3 -m bikesharetorontobot map serve --tunnel

# Custom port
python3 -m bikesharetorontobot map serve --port 9090
```

When using `--tunnel`, a public URL like `https://abc123.ngrok-free.app` is
printed — open that on your phone to see the live map wherever you are.

**Map features**

| Feature | Description |
|---|---|
| Colour (bike view) | Green 🟢 = plenty (&gt;60%), Amber 🟡 = some (20–60%), Red 🔴 = few (&lt;20%), Dark red 🔴 = none (empty) |
| Colour (dock view) | Green 🟢 = plenty of free docks (&gt;60%), Amber 🟡 = some (20–60%), Red 🔴 = few left (&lt;20%), Dark red 🔴 = no free docks (full) |
| Colour (e‑bike view) | Green 🟢 = plenty of e‑bikes (&gt;20% of capacity), Amber 🟡 = some (5–20%), Red 🔴 = few (&lt;5%), Dark red 🔴 = none |
| Grey ⚪ | Station offline / not renting |
| Circle size | Proportional to station capacity |
| Click popup | Live details: bikes, docks, e‑bikes, disabled bikes, last updated (EST/EDT) |
| Layer toggle | Radio buttons in top-right corner to switch bike / dock / e‑bike view |
| Legend | Updates automatically when you switch views |
| System card | Top-left overlay with total stations, bikes (mechanical / e‑bike), docks, utilization, empty & full counts |

**Key functions:**

```python
from bikesharetorontobot.viz.map_viz import generate_station_map, serve_map

generate_station_map()                                         # auto-named file + open browser
generate_station_map(output_path="map.html", open_in_browser=False)

serve_map()                                                    # serve on http://0.0.0.0:8080
serve_map(port=9090, tunnel=True)                              # serve with Ngrok public URL
```

### Live station data (GBFS)

```bash
# System-wide snapshot
python3 -m bikesharetorontobot stations system

# Search stations by name or address
python3 -m bikesharetorontobot stations search "Union Station"
python3 -m bikesharetorontobot stations search "Spadina"

# Details for a specific station
python3 -m bikesharetorontobot stations station 7033
```

**Key functions:**

```python
from bikesharetorontobot import (
    fetch_all_stations,       # dict[str, Station] — typed station objects
    system_summary,           # SystemSummary (dict-like + attr access)
    find_station,             # case-insensitive search by name/address/ID
    clear_station_cache,      # clear 30-second in-memory cache
)
from bikesharetorontobot.services.station_service import (
    get_station,              # lookup a single station by ID
    pretty_print_station,     # human-readable station details
    build_station_map,        # merge raw GBFS info + status into Station objects
)
```

### Historical ridership data

```bash
# Download a year's data
python3 -m bikesharetorontobot ridership download 2025

# Summarise a year (with optional sample size)
python3 -m bikesharetorontobot ridership summary 2025
python3 -m bikesharetorontobot ridership summary 2025 --sample 5000
```

**Key functions:**

```python
from bikesharetorontobot import (
    list_available_years,      # [2014, 2015, ..., 2026]
    download_ridership_data,   # download ZIP/XLSX to data/
    load_ridership,            # list[Trip] — typed trip objects
    ridership_summary,         # TripSummary (dict-like + attr access)
)
```

## Project structure

```
bikesharetorontobot/
├── bikesharetorontobot/          # Main Python package
│   ├── __init__.py               # Package metadata & convenience re-exports
│   ├── __main__.py               # python3 -m entry point (dispatcher)
│   ├── _config.py                # Central configuration (URLs, paths, constants)
│   ├── api/                      # Network layer
│   │   ├── __init__.py
│   │   ├── gbfs.py               # GBFS live feed fetching (station_info, station_status)
│   │   └── ridership.py          # Ridership data downloader (ZIP/XLSX)
│   ├── models/                   # Pure dataclasses (no business logic)
│   │   ├── __init__.py
│   │   ├── station.py            # Station, StationInfo, StationStatus dataclasses
│   │   └── trip.py               # Trip dataclass
│   ├── services/                 # Business logic layer
│   │   ├── __init__.py
│   │   ├── station_service.py    # Station merging, search, summary, caching
│   │   └── trip_service.py       # Trip loading, CSV/XLSX parsing, summary
│   ├── viz/                      # Visualisation
│   │   ├── __init__.py
│   │   ├── map_viz.py            # Interactive HTML map generation (3 views)
│   │   └── colours.py            # Colour helpers: bike, dock, e-bike
│   └── cli/                      # Command-line interfaces
│       ├── __init__.py
│       ├── report.py             # Full system report (default behaviour)
│       ├── stations_cli.py       # stations subcommand
│       ├── ridership_cli.py      # ridership subcommand
│       └── map_cli.py            # map subcommand
├── pyproject.toml                # Build config (pip install -e .)
├── requirements.txt              # Python dependencies
├── data/                         # Downloaded datasets & generated maps (.gitignored)
└── README.md
```

## Architecture

The codebase follows a clean layered architecture:

| Layer | Module(s) | Purpose |
|---|---|---|
| **API** | ``api/gbfs.py``, ``api/ridership.py`` | Raw HTTP fetches — returns plain dicts |
| **Models** | ``models/station.py``, ``models/trip.py`` | Pure dataclasses — no logic, just data |
| **Services** | ``services/station_service.py``, ``services/trip_service.py`` | Business logic — merging, filtering, summarising, caching |
| **Visualisation** | ``viz/map_viz.py``, ``viz/colours.py`` | Map generation & colour helpers |
| **CLI** | ``cli/report.py``, ``cli/stations_cli.py``, etc. | Command-line interface layer |
| **Re-exports** | ``__init__.py`` | Convenience imports for common use-cases |

### In-memory caching

The station service maintains a 30-second TTL cache so repeated calls
(e.g. running multiple CLI commands in quick succession) don't hammer
the GBFS API. Clear it explicitly:

```python
from bikesharetorontobot import clear_station_cache
clear_station_cache()
```

## Data source details

### GBFS live feed

The [General Bikeshare Feed Specification](https://github.com/NABSA/gbfs) provides
real-time station data via two JSON feeds:

- **station_information** — static metadata (names, coordinates, capacities)
- **station_status** — live availability (bikes, docks, e‑bikes, status)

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

> **Older formats:** 2014–2015 uses an aggregated schema with `Casual`/`Registered`/`Total`
> columns. 2016 uses per-trip XLSX with slightly different column names. Both are handled
> automatically by `load_ridership()`.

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

## API reference

### `bikesharetorontobot` (package-level convenience re-exports)

| Import | Type | Description |
|---|---|---|
| `fetch_all_stations()` | `dict[str, Station]` | Fetch + merge GBFS data into typed Station objects |
| `system_summary()` | `SystemSummary` | High-level snapshot (dict-like + attr access) |
| `find_station(stations, query)` | `list[Station]` | Case-insensitive search by name, address, or ID |
| `clear_station_cache()` | — | Clear 30-second in-memory station cache |
| `load_ridership(year, ...)` | `list[Trip]` | Load ridership data for a year (XLSX/ZIP auto-detected) |
| `ridership_summary(trips)` | `TripSummary` | Summary counts (dict-like + attr access) |
| `list_available_years()` | `list[int]` | Years with defined data files on the portal |
| `download_ridership_data(year)` | `Path \| None` | Download ridership data file |
| `generate_station_map(...)` | `str` | Generate interactive HTML station map |
| `Station` | *class* | Typed dataclass for a merged station |
| `StationInfo` | *class* | Typed dataclass for static station metadata |
| `StationStatus` | *class* | Typed dataclass for live station status |
| `Trip` | *class* | Typed dataclass for a trip record |

### `bikesharetorontobot.api.gbfs`

| Function | Returns | Description |
|---|---|---|
| `fetch_station_information()` | `list[dict]` | Station metadata (name, coords, capacity, etc.) |
| `fetch_station_status()` | `list[dict]` | Live availability (bikes, docks, e-bikes, status) |

### `bikesharetorontobot.api.ridership`

| Function | Returns | Description |
|---|---|---|
| `list_available_years()` | `list[int]` | Sorted years with defined data files |
| `download_ridership_data(year, dest_dir)` | `Path \| None` | Download ZIP/XLSX for a year to `data/` |

### `bikesharetorontobot.models.station`

| Dataclass | Fields |
|---|---|
| `StationInfo` | `station_id`, `name`, `lat`, `lon`, `address`, `capacity`, `physical_configuration`, `is_charging_station`, `groups` |
| `StationStatus` | `station_id`, `num_bikes_available`, `num_bikes_disabled`, `num_docks_available`, `num_docks_disabled`, `num_mechanical`, `num_ebike`, `status`, `is_installed`, `is_renting`, `is_returning`, `last_reported` |
| `Station` | All of the above combined, plus computed properties: `is_online`, `bike_ratio`, `dock_ratio`, `ebike_ratio`, `is_empty`, `is_full`, `last_reported_dt` |

### `bikesharetorontobot.models.trip`

| Dataclass | Fields |
|---|---|
| `Trip` | `trip_id`, `trip_duration_seconds`, `start_station_id`, `start_time`, `start_station_name`, `end_station_id`, `end_time`, `end_station_name`, `bike_id`, `user_type`, `bike_model` |

**Method:** `Trip.from_dict(row)` — Construct a Trip from a dictionary (handles both CSV and XLSX column naming conventions).

### `bikesharetorontobot.services.station_service`

| Function | Returns | Description |
|---|---|---|
| `build_station_map(info, status)` | `dict[str, Station]` | Merge raw GBFS info + status into typed Station objects |
| `fetch_all_stations(use_cache=True)` | `dict[str, Station]` | Fetch + merge with 30-second in-memory cache |
| `system_summary()` | `SystemSummary` | High-level snapshot (total stations, bikes, e-bikes, docks, utilization, empty/full counts, charging stations) |
| `find_station(stations, query)` | `list[Station]` | Case-insensitive substring search by name, address, or station ID |
| `get_station(stations, station_id)` | `Station \| None` | Look up a single station by ID |
| `pretty_print_station(station)` | `None` | Print a station's details in human-readable format |
| `clear_cache()` | `None` | Clear the in-memory station cache |

**`SystemSummary`** behaves like a dict but also provides attribute access:

```python
summary = system_summary()
summary["total_stations"]   # dict-style
summary.total_stations      # attribute-style — both work
```

### `bikesharetorontobot.services.trip_service`

| Function | Returns | Description |
|---|---|---|
| `load_ridership(year, download_if_missing, max_rows)` | `list[Trip]` | Load trip rows for a year (auto-detects XLSX/ZIP/CSV) |
| `ridership_summary(trips)` | `TripSummary` | Counts: total_trips, members, casual, avg_duration_seconds, avg_duration_minutes |

**`TripSummary`** behaves like a dict but also provides attribute access:

```python
summary = ridership_summary(trips)
summary["total_trips"]    # dict-style
summary.total_trips       # attribute-style — both work
```

### `bikesharetorontobot.viz.map_viz`

| Function | Returns | Description |
|---|---|---|
| `generate_station_map(output_path, open_in_browser)` | `str` | Generate interactive HTML map with 3 toggleable views |
| `serve_map(host, port, tunnel)` | `None` | Generate + serve live map via HTTP; set `tunnel=True` for Ngrok public URL |
| `_build_map_html()` | `tuple[str, dict, str]` | *(internal)* Build HTML, summary dict, and timestamp |

### `bikesharetorontobot.viz.colours`

| Function | Returns | Description |
|---|---|---|
| `bike_colour(ratio)` | `str` | Hex colour for bike availability (ratio ≥ 0.6 / 0.2 / > 0 / 0) |
| `dock_colour(ratio)` | `str` | Hex colour for dock availability (free ratio ≥ 0.6 / 0.2 / > 0 / 0) |
| `ebike_colour(ratio)` | `str` | Hex colour for e-bike availability (ratio ≥ 0.2 / 0.05 / > 0 / 0) |

**Constants:** `OFFLINE = "#999999"`, `NONE = "#b30000"`

### `bikesharetorontobot.cli.report`

| Function | Description |
|---|---|
| `run()` | Full system report (default command — live snapshot + ridership sample + busiest/emptiest stations) |

### `bikesharetorontobot.cli.map_cli`

| Subcommand | Arguments | Description |
|---|---|---|
| *(none)* | `-o, --output`, `--no-browser` | Generate & save HTML map file |
| `serve` | `--host`, `--port`, `--tunnel` | Serve live map via HTTP (access from phone) |

**`serve` options:**

| Argument | Description |
|---|---|
| `--host HOST` | Bind address (default: `0.0.0.0` — all interfaces) |
| `--port PORT` | Port to listen on (default: `8080`) |
| `--tunnel` | Create a public Ngrok URL for access from anywhere (requires `pip install pyngrok`) |

### `bikesharetorontobot.cli.stations_cli`

| Subcommand | Arguments | Description |
|---|---|---|
| `system` | — | System-wide live snapshot |
| `search` | `query` | Search stations by name/address substring |
| `station` | `station_id` | Live details for a specific station |

### `bikesharetorontobot.cli.ridership_cli`

| Subcommand | Arguments | Description |
|---|---|---|
| `download` | `year` | Download data file for a year (2014–2026) |
| `summary` | `year`, `--sample N` | Summarise trips for a year (optional sample size) |

## Licence

The data used by this project is provided under the  
[Open Government Licence – Toronto](https://open.toronto.ca/open-data-licence/).
