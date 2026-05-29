# Bike Share Toronto Bot

A bot for monitoring, downloading, and analysing [Bike Share Toronto](https://bikesharetoronto.com/) ridership data from the [City of Toronto Open Data portal](https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/).

## Features

- **Download** historical ridership data (2014–2026) directly from the open data portal
- **Parse** both older XLSX (2014–2016) and newer ZIP/CSV (2017+) formats automatically
- **Summarise** ridership stats: total trips, member vs casual breakdown, average trip duration
- Case-insensitive column handling — works with varying CSV headers across different years

## Requirements

- Python 3.8+
- [requests](https://pypi.org/project/requests/) — HTTP downloads
- [openpyxl](https://pypi.org/project/openpyxl/) — XLSX parsing (for 2014–2016 data)

```bash
pip install -r requirements.txt
```

## Usage

### Quick summary (latest year sample)

```bash
python3 main.py
```

### Download data for a specific year

```bash
python3 ridership.py download 2024
```

### Summarise a year's data

```bash
# Full year
python3 ridership.py summary 2024

# Quick peek (first 1000 rows)
python3 ridership.py summary 2024 --sample 1000
```

### As a library in your own code

```python
from ridership import load_ridership, ridership_summary

rows = load_ridership(2025, max_rows=5000)
summary = ridership_summary(rows)

print(f"Trips: {summary['total_trips']:,}")
print(f"Members: {summary['members']:,}")
print(f"Casual: {summary['casual']:,}")
print(f"Avg duration: {summary['avg_duration_minutes']} min")
```

## Data source

| Detail | Info |
|---|---|
| Dataset | Bike Share Toronto Ridership Data |
| Publisher | Toronto Parking Authority |
| Licence | [Open Government Licence – Toronto](https://open.toronto.ca/open-data-licence/) |
| Portal | [open.toronto.ca](https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/) |
| Refresh rate | Monthly |

### Schema (2017+ CSV)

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

> **Note:** 2014–2015 data uses an older schema with aggregated counts per route and separate `Casual`/`Registered`/`Total` columns. 2016 data (XLSX) uses a per-trip format but with slightly different column naming.
