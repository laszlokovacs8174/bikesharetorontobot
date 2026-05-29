# 🚲 Bike Share Toronto Bot

A Python toolbox for monitoring, analysing, and visualising **Bike Share Toronto** data.

Uses live station data from the [GBFS feed](https://open.toronto.ca/dataset/bike-share-toronto/) and historical ridership from the [Toronto Open Data portal](https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/).

---

## Quick start

```bash
# Install
pip install -r requirements.txt

# Run the full system report
python3 -m bikesharetorontobot

# Open the interactive map
python3 -m bikesharetorontobot map
```

---

## Usage

```
python3 -m bikesharetorontobot [command] [options]
```

| Command | Description |
|---|---|
| *(no arguments)* | Full system report — live snapshot + historical sample |
| `stations system` | Live Bike Share Toronto system summary |
| `stations search <query>` | Search stations by name, address, or ID |
| `stations station <id>` | Show live info for a specific station |
| `ridership download <year>` | Download historical trip data for a year (2014–2026) |
| `ridership summary <year>` | Summarise trips for a year |
| `ridership summary <year> --sample 5000` | Sample the first N trips for a quick peek |
| **`ridership viz`** | **Interactive ridership charts by year (opens in browser)** |
| `ridership viz --years 2022 2023 2024` | Charts for specific years only |
| `ridership viz --sample 10000` | Sample a different number of trips per year |
| `ridership viz -o ~/Desktop/charts.html` | Save charts to a custom path |
| `ridership viz --no-browser` | Generate charts without opening browser |
| **`map`** | **Interactive live station map (opens in browser)** |
| `map -o ~/Desktop/map.html` | Save map to a custom path |
| `map --no-browser` | Generate map without opening browser |
| **`map serve`** | **Serve the map via HTTP (accessible from your phone)** |
| `map serve --port 9090` | Serve on a custom port |
| `map serve --host 127.0.0.1` | Serve on localhost only |
| **`map serve --tunnel`** | **Create a public Ngrok URL for access anywhere** |

---

## 🗺️ Interactive Map

The interactive map is the centrepiece of the toolbox. It generates a standalone HTML page using **Leaflet** and **CartoDB** tiles.

### Three toggleable views

| View | Icon | What's coloured |
|---|---|---|
| Looking for a bike | 🔍 | Stations by **bike availability** ratio |
| Looking for a dock | 🅿️ | Stations by **free dock** ratio |
| Looking for an e-bike | ⚡ | Stations by **e-bike availability** ratio |

### Station markers

- **Colour** indicates availability (green = plenty, yellow = some, red = few, dark red = none, grey = offline)
- **Size** indicates station capacity (bigger circle = more docks)
- **Click** any marker for a detailed popup with live counts
- **Hover** shows a quick tooltip

### 📍 My Location

Tap the **"📍 Find me"** button (bottom-right of the map, above the legend) to:

1. **Show your current location** — a blue dot with an accuracy circle appears on the map
2. **Follow you as you move** — the map auto-pans to keep your position centred
3. **Tap again** to stop tracking and remove the dot

This uses your browser's built-in **Geolocation API** (uses GPS on phones). Works great with the `map serve --tunnel` command — open the public URL on your phone while biking to see nearby stations in real time!

### Map server

The `map serve` command starts a lightweight HTTP server so you can access the map from any device on your network. The map **auto-updates every 30 seconds** by polling a JSON endpoint, so station availability refreshes without reloading the page.

```bash
# Serve on your local network (default)
python3 -m bikesharetorontobot map serve

# Serve with a public URL (requires ngrok auth token)
python3 -m bikesharetorontobot map serve --tunnel
```

You'll see URLs printed:
- **Local** — http://127.0.0.1:8080 (your machine only)
- **Network** — http://192.168.x.x:8080 (any device on your Wi-Fi)
- **API** — http://127.0.0.1:8080/api/stations (JSON data feed)
- **Public** (with `--tunnel`) — https://xxxx.ngrok.io (anywhere, even cellular)

---

## 📊 Ridership Visualisation

The `ridership viz` command generates a standalone HTML page with interactive **Chart.js** charts comparing ridership across years.

### Charts included

| Chart | Description |
|---|---|
| 📊 Total Trips per Year | Bar chart showing trip volume over time |
| 👥 Member vs Casual | Stacked bar chart breaking down members vs casual riders |
| ⏱️ Average Trip Duration | Line chart showing how trip lengths have changed |

### Data table

A full data table accompanies the charts with all metrics per year — total trips, member/casual counts, percentages, and average durations.

### Usage

```bash
# Generate charts for all years (samples 5000 trips per year)
python3 -m bikesharetorontobot ridership viz

# Generate for specific years
python3 -m bikesharetorontobot ridership viz --years 2022 2023 2024

# Sample more trips per year for better accuracy
python3 -m bikesharetorontobot ridership viz --sample 20000

# Save to a specific location
python3 -m bikesharetorontobot ridership viz -o ~/Desktop/ridership.html
```

The chart page loads **Chart.js** from CDN (no extra Python dependencies needed) and opens automatically in your browser.

---

## 📋 Full Report Example

```
$ python3 -m bikesharetorontobot

======================================================
        Bike Share Toronto Bot
======================================================

>> Fetching live station data ...
   System snapshot (2025-05-28 22:00:00 UTC):
   703 stations  |  4,213 bikes available  |  6,512 free docks
   3,102 mechanical / 1,111 e-bikes  |  12 empty / 8 full
   Utilization: 39.3%  |  45 charging stations

>> Loading historical ridership sample (2025) ...
   Sample of 5,000 trips from 2025:
   3,824 members  |  1,176 casual  |  avg 14.3 min

>> Busiest stations right now (most bikes available):
   ...

>> Emptiest stations right now:
   ...

======================================================
  Done!  Try:
    python3 -m bikesharetorontobot map          -- interactive station map
    python3 -m bikesharetorontobot stations     -- station tools
    python3 -m bikesharetorontobot ridership    -- ridership tools
======================================================
```

---

## Project structure

```
bikesharetorontobot/
├── README.md
├── pyproject.toml              # Package metadata & build config
├── requirements.txt            # Dependencies
├── data/                       # Downloaded ridership data & map exports
└── bikesharetorontobot/
    ├── __init__.py             # Package root — convenience re-exports
    ├── __main__.py             # CLI entry point (python3 -m)
    ├── _config.py              # Central config — URLs, timeouts, paths
    ├── api/
    │   ├── gbfs.py             # GBFS live station API client
    │   └── ridership.py        # Historical ridership downloader
    ├── models/
    │   ├── station.py          # Station data model (dataclass)
    │   └── trip.py             # Trip data model (dataclass)
    ├── services/
    │   ├── station_service.py  # Station logic — fetch, merge, cache, search
    │   └── trip_service.py     # Trip logic — load, parse, summarise
    ├── cli/
    │   ├── report.py           # Full system report (default command)
    │   ├── stations_cli.py     # "stations" subcommand
    │   ├── ridership_cli.py    # "ridership" subcommand
    │   └── map_cli.py          # "map" subcommand
    └── viz/
        ├── colours.py          # Marker colour helpers
        ├── map_viz.py          # Interactive HTML map generator
        └── ridership_viz.py    # Interactive ridership charts by year
```

---

## Dependencies

| Package | Version | Purpose |
|---|---|---|
| `requests` | >= 2.28.0 | HTTP requests (GBFS API, ridership downloads) |
| `openpyxl` | >= 3.1.0 | Read XLSX ridership files (2014–2016) |
| `folium` | >= 0.15.0 | Map generation (Leaflet wrapper) |
| `pyngrok` (optional) | >= 8.0.0 | Public tunnel for remote map access |

---

## Configuration

All settings can be overridden via environment variables:

| Variable | Default | Description |
|---|---|---|
| `BST_DATA_DIR` | `./data` | Directory for downloaded files |
| `BST_STATION_TIMEOUT` | `15` | Station data fetch timeout (seconds) |
| `BST_DOWNLOAD_TIMEOUT` | `120` | Ridership download timeout (seconds) |

---

## Data sources

- **Live stations**: [Bike Share Toronto GBFS feed](https://open.toronto.ca/dataset/bike-share-toronto/) (real-time)
- **Historical trips**: [Bike Share Toronto Ridership Data](https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/) (2014–2026)

---

## License

MIT
