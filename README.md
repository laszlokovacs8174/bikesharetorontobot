# 🚲 Bike Share Toronto Bot

A Python toolbox for monitoring, analysing, and visualising **Bike Share Toronto** data.

Uses live station data from the [GBFS feed](https://open.toronto.ca/dataset/bike-share-toronto/) and historical ridership from the [Toronto Open Data portal](https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/).

---

## Quick start

Requires **Python 3.9+**.

```bash
# Use a virtual environment (required on Homebrew/system Python — PEP 668)
python3 -m venv .venv && source .venv/bin/activate

# Install the package and its runtime dependencies
pip install -e .

# Run the full system report
python3 -m bikesharetorontobot

# …or use the console script
bikesharetorontobot

# Open the interactive map
python3 -m bikesharetorontobot map
```

Optional extras (install into the same virtualenv you run the tool from):

```bash
pip install -e ".[tunnel]"   # public ngrok URL for "map serve --tunnel"
pip install -e ".[history]"  # DuckDB parquet import for "stations import-history"
pip install -e ".[dev]"      # pytest, ruff, mypy
```

---

## Usage

```
python3 -m bikesharetorontobot [command] [options]
bikesharetorontobot [command] [options]      # console script
bikesharetorontobot --help                  # list commands
bikesharetorontobot --version
```

| Command | Description |
|---|---|
| *(no arguments)* | Full system report — live snapshot + historical sample |
| `stations system` | Live Bike Share Toronto system summary |
| `stations search <query>` | Search stations by name, address, or ID |
| `stations station <id>` | Show live info for a specific station |
| `stations near --lat 43.6453 --lon -79.3806` | Nearest stations with straight-line distance |
| `stations export -o stations.geojson` | Export live stations as GeoJSON (for QGIS etc.) |
| `stations record --interval 60` | Record GBFS snapshots over time (feeds `capacity`) |
| `stations import-history snapshots:station_status` | Import community GBFS snapshot archives into the history store |
| `stations import-history parquet:snapshots.parquet` | …from the daily parquet release (needs `.[history]`) |
| `ridership download <year>` | Download historical trip data for a year (2014–2026) |
| `ridership summary <year>` | Summarise trips for a year (all quarters/months in the archive) |
| `ridership summary <year> --sample 5000` | Read a capped sample spread evenly across the year's files |
| **`ridership viz`** | **Interactive ridership charts by year (opens in browser)** |
| `ridership viz --years 2022 2023 2024` | Charts for specific years only |
| `ridership viz --sample 10000` | Cap the trip sample per year (spread across months) |
| `ridership viz --sample 0` | Count every trip in every year (slow, memory-heavy) |
| `ridership viz -o ~/Desktop/charts.html` | Save charts to a custom path |
| `ridership viz --no-browser` | Generate charts without opening browser |
| `ridership od 2026` | Rank origin → destination station pairs for a year |
| `ridership od 2026 --geojson flows.geojson` | …and export the flows as GeoJSON LineStrings |
| **`capacity 2026`** | **Rank stations by how much they need more docks** |
| `capacity 2026 --top 25` | Show more rows of the ranking |
| `capacity 2026 --focus docks` | Rank by observed Full% (docks filling up); `bikes` for Empty% |
| `capacity 2026 --from 2026-06-01 --to 2026-09-30` | Restrict the analysis to a date window |
| `capacity 2026 --geojson capacity.geojson` | Export all scored stations as GeoJSON |
| `capacity 2026 --html capacity.html` | Write an interactive capacity-need map |
| `capacity 2026 --stations stations.geojson` | Use a saved stations export instead of live GBFS |
| **`map`** | **Interactive live station map (opens in browser)** |
| `map -o ~/Desktop/map.html` | Save map to a custom path |
| `map --no-browser` | Generate map without opening browser |
| **`map --live`** | **Poll the public GBFS feed directly from the browser (static hosting, e.g. GitHub Pages)** |
| **`map serve`** | **Serve the map via HTTP (accessible from your phone)** |
| `map serve --port 9090` | Serve on a custom port |
| `map serve --host 127.0.0.1` | Serve on localhost only |
| **`map serve --tunnel`** | **Create a public Ngrok URL for access anywhere** |
| `map serve --tunnel --domain my-map.ngrok-free.app` | Reuse a stable ngrok domain for the public URL |

---

## 🗺️ Interactive Map

The interactive map is the centrepiece of the toolbox. It generates a standalone HTML page using **Leaflet** with **OpenStreetMap** tiles by default (CARTO's basemap is optional — see [Basemaps](#basemaps)).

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
- **Scroll** or **double-click** to zoom, **drag** to pan, or use the +/− buttons / keyboard `+` `−`

### Basemaps

The map uses **OpenStreetMap** tiles by default — no account or key, with the
required “© OpenStreetMap contributors” attribution.

CARTO's pale basemap needs an API key now (keyless requests only return an
“API KEY REQUIRED” placeholder tile). If you prefer it:

1. Request a free key at <https://carto.com/basemaps/apikey> (free up to
   5M requests/month for non-commercial use).
2. Export it before generating/serving the map:

```bash
export BST_MAP_TILES=carto
export BST_CARTO_API_KEY=your-key
# optional: BST_CARTO_STYLE=voyager (default: light_all)
```

Any other tile service can be used with `BST_MAP_TILES=custom` plus
`BST_MAP_TILE_URL` / `BST_MAP_TILE_ATTRIBUTION` (e.g. a self-hosted or Esri
layer). If a key is missing or the provider is unknown, the map falls back to
OpenStreetMap with a warning instead of showing a blank/watermarked map.

**Note:** generated HTML embeds the tile URL (and CARTO key, if set). `data/` is
gitignored, and regenerating maps/serving again is required after changing the
configuration.

### 📍 My Location

Tap the **"📍 Find me"** button (bottom-right of the map, above the legend) to:

1. **Show your current location** — a blue dot with an accuracy circle appears on the map
2. **Follow you as you move** — the map auto-pans to keep your position centred
3. **See the nearest stations** — a panel lists the five closest stations with straight-line distance and live bike / dock / e-bike counts (tap a row to zoom to it)
4. **Tap again** to stop tracking and remove the dot

This uses your browser's built-in **Geolocation API** (uses GPS on phones). Works great with the `map serve --tunnel` command — open the public URL on your phone while biking to see nearby stations in real time!

### Map server

The `map serve` command starts a lightweight HTTP server so you can access the map from any device on your network. The map **auto-updates every 30 seconds** by polling a JSON endpoint, so station availability refreshes without reloading the page.

```bash
# Serve on your local network (default)
python3 -m bikesharetorontobot map serve

# Serve with a public URL (requires `pip install "bikesharetorontobot[tunnel]"`)
python3 -m bikesharetorontobot map serve --tunnel

# Keep the same public URL across restarts (claim a free static domain at
# https://dashboard.ngrok.com/domains, then pass it with --domain)
python3 -m bikesharetorontobot map serve --tunnel --domain my-map.ngrok-free.app
```

You'll see URLs printed:
- **Local** — http://127.0.0.1:8080 (your machine only)
- **Network** — http://192.168.x.x:8080 (any device on your Wi-Fi)
- **API** — http://127.0.0.1:8080/api/stations (JSON data feed)
- **Public** (with `--tunnel`) — https://xxxx.ngrok.io (anywhere, even cellular)

The tunnel only works while this machine stays awake, online, and the server
process is running. Free ngrok URLs are random on every launch unless you pass
`--domain` with a static domain from your ngrok dashboard. On macOS, wrap the
command in `caffeinate -s` to stop the machine from sleeping while it serves.

### Live map on GitHub Pages

A live map is published to GitHub Pages:

**<https://laszlokovacs8174.github.io/bikesharetorontobot/>**

The page is built with `map --live`, so it polls the public GBFS feeds
(`station_information` + `station_status`) **directly from the browser every
30 seconds** — no server needed, and the data is as fresh as `map serve` even
though GitHub Pages only serves static files (the GBFS API allows
cross-origin requests). The timestamp in the top-left summary card shows
when the data was last fetched.

The `.github/workflows/pages.yml` workflow builds and deploys the page on
every push to `main` and on an hourly schedule; the schedule only refreshes
the snapshot embedded in the page (first paint / no-JS fallback), because
GitHub Actions cron can run late and must not gate the live data.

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

### How the ridership files are read

The City publishes each year as a ZIP that usually contains **several CSVs** — four
quarterly files for 2017–2019, twelve (occasionally eleven) monthly files for
2020–2023 and 2025, and a single yearly CSV for 2024 and 2026. The loader reads
**every file in the archive**, so "year" really means the whole year.

`--sample N` caps the number of trips but spreads the cap across the archive:
with a 5 000-trip sample of a monthly year you get roughly 400 trips from each
month, not the first 5 000 rows of January. Samples are deterministic, not random.
Because the charts then show sample counts rather than yearly totals, the totals
chart is labelled accordingly — use `--sample 0` when you need real annual totals.

Two more data quirks are handled for you:

- 2014/2015 is published as an **aggregate origin–destination matrix** rather than
  trip records. Those years cannot be expanded into trips, so the loader raises a
  clear `UnsupportedDatasetError` instead of returning empty trips.
- 2016–2023 exports use different column names (`trip_start_time`,
  `from_station_name`, `Trip  Duration`, …), and 2014–2017 timestamps are mostly
  day-first (`D/M/YYYY`) while 2018+ are month-first (`M/D/YYYY`). Column aliases
  and per-file date handling are applied automatically.

---

## 🧭 GIS & data export

Everything geospatial uses only the Python standard library (haversine
great-circle maths) — no GIS packages are required. Exports are RFC 7946
GeoJSON (coordinates in `[lon, lat]` order), ready for QGIS, ArcGIS,
kepler.gl or geojson.io.

### Nearest stations (CLI)

```bash
python3 -m bikesharetorontobot stations near --lat 43.6453 --lon -79.3806
python3 -m bikesharetorontobot stations near --lat 43.6453 --lon -79.3806 \
    --limit 10 --radius 500 --online-only
```

Distances are straight-line ("as the crow flies") and accurate to roughly
0.5%. The map's **📍 Find me** panel shows the same five nearest stations,
computed in the browser.

### Stations as GeoJSON

```bash
python3 -m bikesharetorontobot stations export -o stations.geojson
```

Point features carry live properties (`num_bikes_available`,
`num_docks_available`, `num_ebike`, `capacity`, `is_online`, `bike_ratio`, …).
A saved export doubles as a station-coordinate snapshot for
`ridership od --coords` (see below).

### Origin → destination flows

```bash
# Top 25 pairs for 2026 (streams every row — nothing held in memory)
python3 -m bikesharetorontobot ridership od 2026 --top 25

# Faster sample plus GeoJSON output
python3 -m bikesharetorontobot ridership od 2026 --sample 20000 --geojson flows.geojson

# Resolve station IDs from a saved export (offline — no live GBFS call)
python3 -m bikesharetorontobot ridership od 2026 --coords stations.geojson --geojson flows.geojson
```

Trips are joined to coordinates by station ID. Trip exports mix `7037`,
`7037.0` and empty IDs, so IDs are normalised before matching, and the command
prints how many trips resolved, were skipped (no coordinates), or were
excluded because start == destination. Live GBFS only knows **current**
stations: in a 20 000-trip 2026 sample about 94% of trips resolved, and most
of the rest reference retired stations or carry an empty ID. Retired IDs are
resolved by exact station name when live GBFS is used, or by passing
`--coords` with a stations export (or setting `BST_STATION_COORDS`). Flow
GeoJSON uses straight-line LineStrings with `trips` and `distance_m`
properties — it is not a cycling route.

Use `--min-trips` to drop noisy pairs and `--sample 0` to read every row.

---

## 📈 Which stations need more docks?

`capacity <year>` combines historical trip demand with live station capacity to
rank stations that would benefit most from extra dock capacity.

```bash
python3 -m bikesharetorontobot capacity 2026                      # full-year ranking
python3 -m bikesharetorontobot capacity 2026 --top 25
python3 -m bikesharetorontobot capacity 2026 --focus docks        # docks-filling ranking
python3 -m bikesharetorontobot capacity 2026 --from 2026-06-01 --to 2026-09-30
python3 -m bikesharetorontobot capacity 2026 --sample 300000      # quick run
python3 -m bikesharetorontobot capacity 2026 --geojson capacity.geojson
python3 -m bikesharetorontobot capacity 2026 --html capacity.html
python3 -m bikesharetorontobot capacity 2026 --stations stations.geojson
```

### How "need" is measured

GBFS only describes *now* and the City publishes no station-status history, so
need is inferred from trip demand (optionally sharpened by recorded snapshots):

| Metric | Definition |
|---|---|
| **Trips / dock / day** | (starts + ends at the station) ÷ docks ÷ days observed |
| **Daily swing** | range of a typical weekday/weekend day's cumulative net flow (arrivals − departures), in bikes — how many bikes a normal day forces in or out |
| **Swing / docks** | daily swing ÷ capacity; **≥ 1** means a normal day cannot fit without the station hitting full or empty |
| **Net / day** | (arrivals − departures) ÷ days: positive = *fills up*, negative = *drains*, within ±2 = *balanced* |
| **Score (0–100)** | percentile blend of trips/dock/day and swing/docks (0.5 / 0.5), or 0.4 / 0.3 / 0.3 when recorded history covers the station |
| **Bottleneck** | from recorded snapshots: `docks` (full% ≥ 60 % of saturation), `bikes` (empty% ≥ 60 %), `both` (mixed), `none` (rarely saturated); without history, demand drift is used (`fills up` → docks, `drains` → bikes) |
| **Est. +docks** | heuristic: `ceil(1.25 × daily swing) − capacity`, never negative |

With recorded history, `--focus docks` ranks by observed **Full%** (weights
0.3 turnover / 0.3 swing / 0.4 full%) — the direct answer to "who needs more
docks" — while `--focus bikes` uses **Empty%** for bike-supply / rebalancing
candidates. The default `--focus all` keeps the 0.4 / 0.3 / 0.3 blend of
turnover, swing and max(full%, empty%).

The output header prints the covered date window, days observed, trips read and
excluded stations (no capacity, unknown/retired IDs, fewer than `--min-trips`
trips). `--geojson` writes all scored stations as Points with every metric as
properties; `--html` writes an interactive Leaflet map (marker size = docks,
colour = score, click for details) with an "all scored stations" / "top 20
candidates" layer switch.

### Recording station history (real full/empty percentages)

Run this in the background (a machine that stays on) to accumulate observed
saturation:

```bash
python3 -m bikesharetorontobot stations record --interval 60
```

It polls GBFS on the interval and writes compact hourly aggregates to
`data/station_history/YYYY-MM-DD.json.gz` (one small file per local day:
`samples`, `full`, `empty`, `offline` counts plus sums of bikes / docks /
e-bikes per station-hour). `capacity` picks the files up automatically and adds
**Full%** / **Empty%** columns, blending observed saturation into the score
once a station has at least 120 recorded snapshots. Locally recorded hours are
the highest-priority source and are never overwritten by imports.

### Importing historical snapshots (community archives)

The City does not publish dock-availability history, but community archives of
the GBFS `station_status` feed exist. `stations import-history` converts them
into the same hourly files, so `capacity` can use years of observed full/empty
percentages immediately:

```bash
# Daily-refreshed parquet release (2024-04-10 → now, ~1.25 GB, ~12-min then ~1-min
# cadence): https://github.com/ThatRandomUser23/toronto-bikeshare-data/releases/tag/data-latest
pip install -e ".[history]"          # DuckDB — only needed for parquet

# Stream it straight over HTTPS (use --since/--until so DuckDB can skip row groups)…
python3 -m bikesharetorontobot stations import-history \
    "parquet:https://github.com/ThatRandomUser23/toronto-bikeshare-data/releases/download/data-latest/toronto_bikeshare_snapshots.parquet" \
    --since 2025-01-01

# …or download it once and import the local file
curl -L -o toronto_bikeshare_snapshots.parquet \
    https://github.com/ThatRandomUser23/toronto-bikeshare-data/releases/download/data-latest/toronto_bikeshare_snapshots.parquet
python3 -m bikesharetorontobot stations import-history \
    parquet:toronto_bikeshare_snapshots.parquet

# Raw GBFS snapshots every ~5 min since 2024-06-24 (stdlib only, no extra)
python3 -m bikesharetorontobot stations import-history \
    snapshots:toronto-bikeshare-data/station_status

# Your own CSV / JSONL: ts, station_id, bikes, docks [, ebike, installed, renting]
python3 -m bikesharetorontobot stations import-history csv:observations.csv --since 2025-01-01

python3 -m bikesharetorontobot capacity 2026   # Full% / Empty% now populated
```

Sources are `kind:path` — `parquet:`, `snapshots:` (a directory of
`<unix_ts>.tar.xz` files), `csv:` or `jsonl:`. `parquet:` also accepts an
`https://` URL (DuckDB streams the file with HTTP range requests; combine with
`--since`/`--until` to keep it fast). `snapshots:`, `csv:` and `jsonl:` read
local paths only. Options: `--since` / `--until`
(Toronto-local dates, inclusive), `--out DIR`, `--force` (refresh hours owned
by the same source), `--dry-run`. Timestamps are converted from UTC to Toronto
local hours; naive timestamps are treated as UTC. Unix seconds or ISO-8601 are
accepted, and a handful of GBFS column names (`num_bikes_available`,
`is_installed`, …) are aliased to the generic ones.

One source owns each (day, hour) bucket — sources are never mixed inside an
hour, and the highest-ranked wins:

| Rank | Source | Origin |
|---|---|---|
| 100 | `record` | local `stations record` (never overwritten) |
| 90 | `parquet:live` | parquet rows from ~1-min polls (since 2026-09-29) |
| 80 | `snapshots` | `.tar.xz` GBFS snapshots (~5 min) |
| 70 | `parquet:history` | parquet rows from the Max Halford archive (~12 min) |
| 60 | `parquet:live_citybikes` | CityBikes mirror rows in the parquet |
| 50 | `generic` | `csv:` / `jsonl:` imports |

Known public archives (unofficial — expect gaps and cadence changes; the
underlying GBFS data is OGL-Toronto):

- **Parquet release** — `ThatRandomUser23/toronto-bikeshare-data` GitHub
  release `data-latest`: `toronto_bikeshare_snapshots.parquet` (~260M rows,
  2024-04-10 → present, refreshed daily; history from Max Halford's archive,
  then live polls).
- **`.tar.xz` snapshots** — `siefkenj/toronto-bikeshare-data`: raw GBFS
  `station_status` every ~5 min since 2024-06-24 (`station_status/` directory,
  ~1 GB; read with the standard library only).
- **Upstream git-scrape** — `MaxHalford/bike-sharing-history`
  (`city/toronto` branch).
- **Wayback Machine** — ~15 captures of `station_information` (2017 → 2026)
  give a capacity timeline (200 stations / 3,513 docks in 2017 → 1,015 /
  19,261 in 2026-03).

Notes:

- The demand metrics are **typical-day averages** (weather and event spikes are
  smoothed); recorded history becomes the more direct signal as it accumulates.
- `--sample` on single-file years (2024, 2026) reads head-of-file rows, so the
  window shrinks to the early months — the header always prints the covered
  window.
- `capacity` is nominal GBFS docks (live `bikes + docks` is used only when
  `capacity` is 0). Retired/unknown trip IDs are excluded and counted.
- `Est. +docks` is a prioritisation hint, not a forecast — rebalancing may be
  the cheaper fix for a station that drains every morning.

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
├── LICENSE                     # MIT
├── CHANGELOG.md                # Release history
├── pyproject.toml              # Package metadata, deps, ruff/mypy/pytest config
├── requirements.txt            # Runtime dependencies only
├── data/                       # Downloaded ridership data & map exports
├── .github/workflows/ci.yml    # Lint, type-check, tests (3.9–3.13)
├── .github/workflows/pages.yml # Rebuild + deploy the live map to GitHub Pages (hourly fallback)
├── tests/                      # pytest suite (offline by default)
│   ├── conftest.py             # Shared fixtures (stations, trips)
│   ├── test_api_gbfs.py        # GBFS client + retry session
│   ├── test_api_ridership.py   # Downloader
│   ├── test_capacity_service.py # Capacity-need metrics, scoring, history blend
│   ├── test_capacity_viz.py    # Capacity GeoJSON + HTML map
│   ├── test_cli.py             # Argument tree, dispatch, exit codes
│   ├── test_colours.py         # Marker colour thresholds
│   ├── test_config.py          # URLs, paths, timeouts, cache, year→file map
│   ├── test_geo_service.py     # Distances, nearest stations, OD flows, GeoJSON
│   ├── test_history_service.py # Snapshot recorder, saturation reader, writer
│   ├── test_import_service.py  # Importers: parquet, .tar.xz, CSV/JSONL, precedence
│   ├── test_main.py            # `python -m` entry point + console script
│   ├── test_map_viz.py         # Map payload / colour wiring / escaping
│   ├── test_network.py         # Live-data contract tests (`-m network`)
│   ├── test_report.py          # Full system report (default command)
│   ├── test_ridership_viz.py   # Charts HTML builder
│   ├── test_server.py          # HTTP server + /api/stations caching
│   ├── test_station_model.py   # Station dataclass, GBFS merge, ratios
│   ├── test_station_service.py # Merge, summary, search, cache
│   ├── test_tiles.py           # Basemap provider resolution (OSM/CARTO/custom)
│   ├── test_trip_model.py      # Trip parsing (all historical schemas)
│   ├── test_trip_service.py    # Archives, sampling, summaries
│   ├── test_trip_xlsx.py       # 2016 workbook / 2014-2015 rejection
│   └── test_viz_html.py        # Generated page smoke tests
└── bikesharetorontobot/
    ├── __init__.py             # Package root — public re-exports (`__all__`)
    ├── __main__.py             # `python3 -m` entry point
    ├── py.typed                # PEP 561 marker — ships type information
    ├── _config.py              # Central config — URLs, timeouts, cache, paths
    ├── formatting.py           # Human-readable station output (CLI only)
    ├── server.py               # Threaded map server + /api/stations feed
    ├── api/
    │   ├── _http.py            # Shared requests session (retries, UA)
    │   ├── gbfs.py             # GBFS live station API client
    │   └── ridership.py        # Historical ridership downloader
    ├── models/
    │   ├── station.py          # Station dataclass + GBFS merge
    │   └── trip.py             # Trip dataclass + schema normalisation
    ├── services/
    │   ├── capacity_service.py # Capacity-need metrics, scoring, history blend
    │   ├── geo_service.py      # Distances, nearest stations, OD flows, GeoJSON
    │   ├── history_service.py  # Snapshot recorder, saturation reader, writer
    │   ├── import_service.py   # Import community archives (parquet/.tar.xz/CSV)
    │   ├── station_service.py  # Station logic — fetch, merge, cache, search
    │   └── trip_service.py     # Trip logic — stream, parse, summarise
    ├── cli/
    │   ├── __init__.py         # Single argparse tree + main() + errors
    │   ├── report.py           # Full system report (default command)
    │   ├── stations_cli.py     # "stations" subcommand
    │   ├── ridership_cli.py    # "ridership" subcommand
    │   ├── capacity_cli.py     # "capacity" subcommand
    │   └── map_cli.py          # "map" subcommand
    └── viz/
        ├── colours.py          # Marker colour helpers
        ├── tiles.py            # Basemap tile providers (OSM/CARTO/custom)
        ├── map_viz.py          # Map payload + HTML rendering
        ├── ridership_viz.py    # Ridership chart data + HTML rendering
        ├── capacity_viz.py     # Capacity GeoJSON + HTML map rendering
        ├── templates/
        │   ├── map.html        # Map page ($placeholders)
        │   ├── ridership.html  # Charts page ($placeholders)
        │   └── capacity.html   # Capacity-need map page ($placeholders)
```

### Architecture

Dependencies flow one way: `cli`/`viz` → `services` → `api`/`models` → `_config`.
The `cli` package also calls two thin `api.ridership` helpers directly
(`list_available_years`, `download_ridership_data`) for year metadata and
file downloads, since these need no orchestration.

- **`api/`** performs network I/O only (no business rules).
- **`services/`** orchestrates: merge GBFS rows, cache, summarise, load archives.
- **`models/`** are pure dataclasses with parsing helpers.
- **`viz/`** turns data into HTML; templates live outside Python so they can be
  edited/linted as HTML/JS.
- **`cli/`** and **`server.py`** own user-facing output and serving. The
  `services/` and `api/` layers emit occasional `[INFO]`/`[WARN]`/`[ERROR]`
  progress lines (e.g. "downloading …", "openpyxl missing") but hold no
  presentation/reporting logic.

---

## Requirements

- **Python 3.9+**

| Package | Version | Purpose |
|---|---|---|
| `requests` | >= 2.28.0 | HTTP requests (GBFS API, ridership downloads) |
| `openpyxl` | >= 3.1.0 | Read the 2016 XLSX ridership workbook |
| `tzdata` (Windows only) | latest | System time-zone data for `America/Toronto` timestamps |
| `pyngrok` (extra) | >= 8.0.0 | Public tunnel for remote map access (`.[tunnel]`) |
| `duckdb` (extra) | >= 1.4, < 2 | Parquet import for `stations import-history` (`.[history]`) |

The map is generated as standalone HTML with **Leaflet** loaded from a CDN —
no Python mapping library is required. The map prints `America/Toronto`
timestamps via `zoneinfo`; on Windows (which ships no system tz database) the
`tzdata` package is installed automatically, and the code falls back to UTC if
a zone is ever unavailable.

---

## Development

```bash
# Install with test/lint dependencies
pip install -e ".[dev]"

# Tests (offline; network contract tests are deselected)
pytest

# Coverage
pytest --cov=bikesharetorontobot --cov-report=term-missing

# Live-data contract tests (GBFS schema, year-file availability)
pytest -m network

# Lint / type-check
ruff check .
mypy
```

The XLSX tests are skipped automatically when `openpyxl` is not installed.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `[ERROR] Could not reach the data source` | The GBFS feed or Open Data portal is unreachable/rate-limited. Requests retry 3× with backoff; try again shortly. |
| `UnsupportedDatasetError` for 2014/2015 | Those years are published as an aggregate origin–destination matrix, not trip records, and cannot be expanded into trips. |
| `map serve --tunnel` warns that pyngrok is missing | `pip install -e ".[tunnel]"` (and set an ngrok auth token). |
| `error: externally-managed-environment` when running `pip install` | Homebrew/system Python blocks pip (PEP 668). Activate the project virtualenv first (`source .venv/bin/activate`, or create one with `python3 -m venv .venv`), then rerun the install. |
| Map shows every station as grey | The station has no live status entry (installed/renting = 0). Offline stations are excluded from the empty/full counts. |
| Charts show low "Total Trips" values | You are looking at a sample. Use `ridership viz --sample 0` for full-year totals (slow, memory-heavy). |
| Map shows “API KEY REQUIRED” tiles | An old generated map (before 1.1.1) or `BST_MAP_TILES=carto` without a key. Regenerate the map; set `BST_CARTO_API_KEY`, or unset `BST_MAP_TILES` to use OpenStreetMap. |
| Mouse wheel does not zoom the map | Regenerate the map and hard-reload the tab (pre-1.1.2 pages lacked the fallback). Wheel zoom now works over the map **and** over the info cards; use +/− or double-click if a browser extension hijacks scrolling. Trackpad *pinch* is browser page-zoom, not map zoom. |

---

## Configuration

All settings can be overridden via environment variables:

| Variable | Default | Description |
|---|---|---|
| `BST_DATA_DIR` | `./data` | Directory for downloaded files |
| `BST_STATION_TIMEOUT` | `15` | Station data fetch timeout (seconds) |
| `BST_DOWNLOAD_TIMEOUT` | `120` | Ridership download timeout (seconds) |
| `BST_CACHE_TTL` | `30` | In-memory station cache lifetime (seconds) |
| `BST_MAP_TILES` | `osm` | Basemap provider: `osm`, `carto`, or `custom` |
| `BST_CARTO_API_KEY` | *(empty)* | CARTO basemap key (required for `carto`) |
| `BST_CARTO_STYLE` | `light_all` | CARTO raster style (`light_all`, `voyager`, …) |
| `BST_MAP_TILE_URL` | *(empty)* | Custom Leaflet tile URL (for `custom`) |
| `BST_MAP_TILE_ATTRIBUTION` | *(empty)* | Attribution for the custom provider |
| `BST_MAP_TILE_MAX_ZOOM` | `19` | Zoom ceiling for the custom provider |
| `BST_STATION_COORDS` | *(empty)* | Station GeoJSON (from `stations export`) used to resolve station IDs in `ridership od` instead of live GBFS |
| `BST_HISTORY_DIR` | `./data/station_history` | Recorded station history directory (written by `stations record`, read by `capacity`) |

---

## Data sources

- **Live stations**: [Bike Share Toronto GBFS feed](https://open.toronto.ca/dataset/bike-share-toronto/) (real-time)
- **Historical trips**: [Bike Share Toronto Ridership Data](https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/) (2016–2026 readable; 2014/2015 are published only as aggregate origin–destination matrices)

---

## License

MIT — see [LICENSE](LICENSE).
