# Changelog

All notable changes to this project are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `map --live`: generate a map page that polls the public GBFS feeds
  (`station_information` + `station_status`) directly from the browser every
  30 seconds. The GBFS API sends `Access-Control-Allow-Origin: *`, so a
  static page stays live without a server; the embedded snapshot remains as
  the first paint / fallback.
- **Live map on GitHub Pages**: `.github/workflows/pages.yml` builds the page
  with `map --live` and deploys it to GitHub Pages on every push to `main`
  and on an hourly schedule (the schedule only refreshes the embedded
  fallback snapshot), so the live map is reachable at
  <https://laszlokovacs8174.github.io/bikesharetorontobot/> without running
  `map serve` locally.

## [1.5.0] — 2026-12-21

### Added

- `capacity --focus {all,docks,bikes}`: steer the ranking toward one observed
  failure mode. `docks` ranks by observed Full% (0.3 turnover / 0.3 swing /
  0.4 full%) for dock-expansion candidates, `bikes` by Empty% for
  rebalancing/supply candidates; `all` (default) keeps the previous blend.
- **Bottleneck** column derived from recorded saturation: `docks` (full%
  >= 60% of saturation), `bikes` (empty% >= 60%), `both`, or `none` (rarely
  saturated); stations without history fall back to demand drift
  (`fills up` -> docks, `drains` -> bikes). Included in the table, the
  GeoJSON export and the map popup; the CLI prints a focus line and a
  bottleneck legend.

### Changed

- README quick start now creates/activates a virtual environment before any
  `pip install` (Homebrew/system Python rejects installs with
  `externally-managed-environment`, PEP 668), with a troubleshooting row for
  that error; the DuckDB hint likewise says to install into the interpreter
  you are running.

## [1.4.1] — 2026-12-21

### Added

- `parquet:` sources accept an `https://` URL: DuckDB's httpfs streams the
  remote parquet file with HTTP range requests, so the community release can
  be imported without downloading it first. Combine with `--since`/`--until`
  so the date filter prunes row groups (a two-day window takes seconds once
  the extension/footer are cached). Other source kinds still require local
  paths.

### Changed

- A missing source path now hints what to do: download the archive first, or
  pass an `https://` URL for parquet sources.

### Fixed

- Parquet imports now merge every station of a (day, hour, source) into one
  bucket; previously only the first station of each hour was stored and the
  rest were discarded by the precedence check.
- Parquet date filters (`--since`/`--until`) now apply to the raw `ts` column
  as UTC bounds, so DuckDB can prune row groups via parquet statistics. A
  one-day window from the remote release imports in ~10 s instead of scanning
  the whole 1.25 GB file.

## [1.4.0] — 2026-12-21

### Added

- **Historical snapshot import.** `stations import-history SOURCE ...`
  converts community GBFS availability archives into the local hourly history
  store, so `capacity` gets real observed Full%/Empty% percentages from
  2024-04 onward without waiting for `stations record` to accumulate:
  - `snapshots:<dir>` — `<unix_ts>.tar.xz` GBFS `station_status` snapshots
    (standard library only; ~5-minute cadence archives);
  - `parquet:<file>` — station-snapshot parquet aggregated inside DuckDB
    (optional `.[history]` extra: `duckdb>=1.4,<2`);
  - `csv:<file>` / `jsonl:<file>` — generic observations
    (`ts, station_id, bikes, docks [, ebike, installed, renting]`, GBFS
    column-name aliases accepted).
  - Options: `--since`/`--until` (Toronto-local dates), `--out`, `--force`
    (refresh hours owned by the same source), `--dry-run`.
  - One owning source per (day, hour): imports merge through the new
    `HistoryWriter` with source precedence (`record` > `parquet:live` >
    `snapshots` > `parquet:history` > `parquet:live_citybikes` > `generic`),
    so locally recorded hours are never overwritten and sources are not mixed
    within an hour.
- Day files now record an optional `sources` map (hour → owning source).
  Older files without it keep working and treat existing hours as `record`.
- New public API: `import_sources()`; `HistoryWriter`, `source_rank()` and
  `SOURCE_RANKS` in `history_service`. New `[history]` extra (with `duckdb`
  also added to `[dev]` so CI exercises the parquet path).

## [1.3.0] — 2026-12-21

### Added

- **Capacity-need analysis.** `capacity <year>` ranks stations by how much
  they need extra docks: dock turnover (trips per dock per day), the typical
  weekday/weekend daily net-flow swing versus capacity, net drift direction,
  peak-hour load and nearest-station distance, blended into a 0–100
  percentile score with a heuristic "est. docks to add". Options: `--top`,
  `--from`/`--to`, `--sample`, `--min-trips`, `--stations` (saved export),
  `--geojson`, and `--html` for an interactive Leaflet map coloured by score
  with an "all stations" / "top 20 candidates" layer switch.
- **Station snapshot recorder.** `stations record --interval 60` polls GBFS
  and persists compact hourly aggregates to
  `data/station_history/YYYY-MM-DD.json.gz`; `capacity` reads them
  automatically and adds observed Full%/Empty% columns plus a saturation term
  in the score. New `BST_HISTORY_DIR` environment override.
- `load_stations_from_geojson()` rebuilds `Station` objects from a
  `stations export` file, so capacity/OD analyses can run offline and include
  stations captured in an older snapshot.
- New public API: `analyse_capacity()`, `load_history()`,
  `generate_capacity_map()`; `capacity_colour()` in `viz.colours`.

## [1.2.0] — 2026-12-21

### Added

- `map serve --domain <name>` reuses a stable ngrok domain (claimed in the
  ngrok dashboard) for the public tunnel URL, so the address can be bookmarked
  across sessions instead of changing on every launch. `serve_map()` accepts a
  matching `domain=` argument.
- **Geospatial tools with no new dependencies.** `stations near --lat --lon`
  lists the closest stations with straight-line distance (`--limit`,
  `--radius`, `--online-only`); `stations export` writes the live network as
  RFC 7946 GeoJSON; `ridership od <year>` ranks origin → destination station
  pairs (`--top`, `--sample`, `--min-trips`) with optional GeoJSON LineString
  export (`--geojson`, `--coords`). The service layer adds `iter_ridership()`
  for streaming a year's trips and `services/geo_service.py`
  (`haversine_metres`, `nearest_stations`, `od_flows`, `stations_to_geojson`),
  re-exported from the package root.
- The map's **📍 Find me** button now shows a **Nearest stations** panel — the
  five closest stations with straight-line distance and live bike / dock /
  e-bike counts, refreshed after each geolocation update and on every
  30-second auto-update refresh.
- `BST_STATION_COORDS` points `ridership od` at a saved stations GeoJSON so
  retired or re-IDed stations can still be resolved offline.

### Changed

- `load_ridership()` now delegates to the streaming `iter_ridership()`; the
  returned trips and error behaviour are unchanged.

## [1.1.3] — 2026-12-07

### Fixed

- Map generation no longer crashes on platforms without a system tz database
  (e.g. Windows). `America/Toronto` timestamps now fall back to UTC if the zone
  is unavailable, and `tzdata` is installed automatically on Windows.

### Added

- `py.typed` marker (PEP 561) so downstream users and type checkers get the
  package's type hints.

### Changed

- The `stations station <id>` command now uses the service-layer `get_station()`
  helper instead of reading the dict directly.
- README architecture notes and project tree now list the previously
  undocumented tests (`test_main`, `test_report`, `test_tiles`), `viz/tiles.py`
  and `py.typed`, and describe the `[INFO]`/`[WARN]` progress output that the
  service/api layers emit.

## [1.1.2] — 2026-11-17

### Fixed

- **Scroll-wheel zoom on the map.** Wheel zoom is now explicitly enabled after
  map creation, and a fallback handler zooms manually if Leaflet's own handler
  is disabled or does not run (some extensions/embeds consume wheel events).
  Scrolling over the summary/legend cards now zooms too (they sit outside the
  map, so Leaflet never saw those events), and the page is scroll-locked so the
  wheel cannot move the document instead.
- **Tile `maxZoom` was `undefined` in the generated page** (JSON snake_case
  `max_zoom` vs JS `TILE.maxZoom`), so the map had no maximum zoom and could
  zoom past level 19 into blank tiles. It is now a number and clamps at 19.

### Changed

- The map container is focusable (`tabindex="0"`) so keyboard `+`/`−` zoom works
  after clicking the map; zoom buttons are larger, and the legend shows the
  zoom/pan controls.
- A dismissible notice appears when the page is embedded in a preview, where
  the host may intercept wheel events.

## [1.1.1] — 2026-11-17

### Fixed

- The station map no longer shows CARTO's “API KEY REQUIRED” watermark. CARTO
  now requires a key for its basemap tiles, so the map defaults to
  OpenStreetMap tiles, which need no account or key (attribution included).

### Added

- Configurable basemap provider: `BST_MAP_TILES` (`osm` default, `carto`,
  `custom`), `BST_CARTO_API_KEY` / `BST_CARTO_STYLE` for CARTO, and
  `BST_MAP_TILE_URL` / `BST_MAP_TILE_ATTRIBUTION` / `BST_MAP_TILE_MAX_ZOOM` for
  any custom tile service. Misconfiguration falls back to OpenStreetMap with a
  warning instead of rendering a blank map.

## [1.1.0] — 2026-11-17

### Fixed

- **Ridership archives are now read in full.** Every CSV in a year's ZIP is
  loaded (quarterly for 2017–2019, monthly for 2020–2025, yearly for 2024/2026)
  instead of only the first member. Previously "a year" was really one
  month/quarter, and the 2025 archive silently returned December only.
- **2016 workbook** now reads both quarterly sheets and maps its legacy columns
  (`trip_start_time`, `from_station_name`, …); text timestamps are read
  day-first (D/M/YYYY).
- **2014/2015 workbook** raises `UnsupportedDatasetError` instead of returning
  trip objects with every field empty (it is an aggregate OD matrix).
- **Float-formatted station IDs** (`"7130.0"`) are parsed; `End_Station_Id` was
  being dropped for the 2024+ exports.
- **Mixed historical column layouts** (`trip_id`, `Trip Id`, `Trip  Duration`,
  `from_station_name`, …) are normalised, and 2014–2017 day-first dates are
  handled alongside 2018+ month-first dates (including 2017 Q4, `10/01/17`).
- **User types** `Annual Member` / `Casual Member` are classified correctly, and
  unrecognised values go into an `unknown` bucket so counts always add up.
- **Offline stations** are no longer counted as both "empty" and "full";
  `active_stations` was added to the system summary.
- **Dock colours** now use the free-dock ratio (fixes 80% free docks rendering
  as "no docks" due to `1.0 - 0.8 == 0.1999…`).
- **Map popups** no longer show `/ 1` for stations with unknown capacity, and
  station names/groups are HTML-escaped.
- `load_ridership` returned `None` for unsupported file types; it now returns `[]`.
- The ridership charts show an `Unknown` column when applicable and label the
  totals chart as sample-based.

### Changed

- Sampling (`--sample N`) is spread across the year's files instead of taking the
  first N rows of the first file; it is deterministic and documented as such.
- HTTP calls now use a shared session with retries/backoff and a User-Agent.
- Station cache TTL is configurable via `BST_CACHE_TTL` (default 30 s).
- CLI rewritten around a single argparse tree: `--help`, `--version`, the
  `bikesharetorontobot` console script, exit codes, and friendly errors when the
  live feed is unreachable or a dataset cannot be read.
- The live map server moved to `bikesharetorontobot.server`, uses
  `ThreadingHTTPServer` and caches the `/api/stations` payload between polls.
- Map and chart HTML/CSS/JS moved out of Python f-strings into
  `viz/templates/*.html` (`$placeholders`), so they can be edited and linted as
  HTML/JS.
- `pretty_print_station` moved from the service layer to `formatting.py`
  (still re-exported from the package root).
- Requires Python 3.9+ (previously declared 3.8, which never worked).

### Removed

- `folium` is no longer a dependency (the map has always been generated with
  hand-written Leaflet HTML; the import was only an unused availability check).
- `StationInfo` / `StationStatus` were folded into `Station.from_gbfs()`.
- `GBFS_JSON` config constant, the unused `_ci_get` helper and unused test
  fixtures were deleted.

## [1.0.0] — 2025-05-29

Initial packaged release: GBFS station tools, historical ridership loader,
interactive Leaflet map and Chart.js ridership visualisations.
