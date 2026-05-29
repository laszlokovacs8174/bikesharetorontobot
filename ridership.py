# -*- coding: utf-8 -*-
"""
Bike Share Toronto Ridership Data Fetcher.

Downloads and parses ridership data from the City of Toronto's Open Data portal.
Data available at: https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/
"""

import csv
import io
import zipfile
from pathlib import Path
from typing import Optional

import requests

# --- Constants ---

DATA_DIR = Path(__file__).parent / "data"

OPENDATA_BASE = (
    "https://opendata.toronto.ca"
    "/toronto.parking.authority/bike-share-toronto-ridership-data"
)

# Mapping of year -> filename on the open data portal
YEAR_FILES = {
    2014: "bikeshare-ridership-2014-2015.xlsx",
    2015: "bikeshare-ridership-2014-2015.xlsx",
    2016: "bikeshare-ridership-2016.xlsx",
    2017: "bikeshare-ridership-2017.zip",
    2018: "bikeshare-ridership-2018.zip",
    2019: "bikeshare-ridership-2019.zip",
    2020: "bikeshare-ridership-2020.zip",
    2021: "bikeshare-ridership-2021.zip",
    2022: "bikeshare-ridership-2022.zip",
    2023: "bikeshare-ridership-2023.zip",
    2024: "bikeshare-ridership-2024.zip",
    2025: "bikeshare-ridership-2025.zip",
    2026: "bikeshare-ridership-2026.zip",
}


def list_available_years() -> list[int]:
    """Return sorted list of years available from the portal definition."""
    return sorted(YEAR_FILES.keys())


def download_ridership_data(
    year: int,
    dest_dir: Optional[Path] = None,
) -> Optional[Path]:
    """
    Download the ridership data ZIP for the given year.

    Returns the path to the downloaded file, or None on failure.
    """
    if year not in YEAR_FILES:
        print(f"[WARN] No data file defined for year {year}")
        return None

    filename = YEAR_FILES[year]
    url = f"{OPENDATA_BASE}/{filename}"

    if dest_dir is None:
        dest_dir = DATA_DIR

    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / filename

    print(f"[INFO] Downloading {url} ...")
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()

    dest_path.write_bytes(resp.content)
    print(f"[INFO] Saved to {dest_path} ({len(resp.content):,} bytes)")
    return dest_path


def _parse_csv_from_zip(zip_path: Path) -> list[dict]:
    """Extract and parse a CSV from a zip archive containing a single CSV."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        csv_names = [n for n in zf.namelist() if n.endswith(".csv")]
        if not csv_names:
            print(f"[ERROR] No CSV found in {zip_path}")
            return []
        with zf.open(csv_names[0]) as f:
            text = f.read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            return list(reader)


def load_ridership(
    year: int,
    download_if_missing: bool = True,
    max_rows: Optional[int] = None,
) -> list[dict]:
    """
    Load ridership data for a given year.

    Parameters
    ----------
    year : int
        The year to load (2014-2026).
    download_if_missing : bool
        If True, automatically download the data file if it's not local.
    max_rows : int or None
        If set, only return the first N rows (useful for sampling).

    Returns
    -------
    list[dict]
        Each dict is one trip row.
    """
    filename = YEAR_FILES.get(year)
    if not filename:
        raise ValueError(f"Unknown year: {year}")

    local_path = DATA_DIR / filename

    if not local_path.exists():
        if download_if_missing:
            print(f"[INFO] File not found locally; downloading {year} data ...")
            local_path = download_ridership_data(year)
            if local_path is None:
                return []
        else:
            print(f"[WARN] {local_path} not found and download_if_missing=False")
            return []

    # 2014-2015 & 2016 are .xlsx files
    if local_path.suffix == ".xlsx":
        return _load_ridership_xlsx(local_path, max_rows)

    # 2017+ are ZIPs containing CSVs
    if local_path.suffix == ".zip":
        rows = _parse_csv_from_zip(local_path)
        if max_rows is not None:
            rows = rows[:max_rows]
        return rows

    print(f"[ERROR] Unsupported file format: {local_path.suffix}")
    return []


def _load_ridership_xlsx(
    path: Path, max_rows: Optional[int] = None
) -> list[dict]:
    """
    Load ridership data from an XLSX file.

    2014-2015 and 2016 files are in XLSX format, but with different schemas.
    """
    try:
        import openpyxl
    except ImportError:
        print("[ERROR] openpyxl is required to read .xlsx files.")
        print("        Install it: pip install openpyxl")
        return []

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = wb.active
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        return []

    # Use the first row as header
    header = [str(c).lower().replace(" ", "_") if c else f"col_{i}"
              for i, c in enumerate(rows[0])]

    result = []
    for row in rows[1:]:
        if max_rows is not None and len(result) >= max_rows:
            break
        d = {}
        for i, val in enumerate(row):
            key = header[i] if i < len(header) else f"col_{i}"
            d[key] = val
        result.append(d)

    wb.close()
    return result


# ---------------------------------------------------------------------------
#  Case-insensitive helpers (CSV headers vary by year: Trip_Duration vs
#  trip_duration_seconds, User_Type vs user_type, etc.)
# ---------------------------------------------------------------------------

def _ci_get(row: dict, *keys: str):
    """Case-insensitive dict lookup.  Returns the first matching value."""
    for key in keys:
        if key in row:
            return row[key]
        for k in row:
            if k.lower() == key.lower():
                return row[k]
    return None


def ridership_summary(rows: list[dict]) -> dict:
    """
    Compute a quick summary of ridership data.
    """
    total = len(rows)
    if total == 0:
        return {"total_trips": 0}

    members = 0
    casuals = 0
    durations = []

    for r in rows:
        ut = str(_ci_get(r, "user_type", "User_Type") or "").lower()
        if ut == "member":
            members += 1
        elif ut in ("casual", ""):
            casuals += 1

        dur = _ci_get(r, "trip_duration_seconds", "Trip_Duration", "trip_duration")
        try:
            durations.append(int(dur))
        except (ValueError, TypeError):
            pass

    avg_duration = (sum(durations) / len(durations)) if durations else 0.0

    return {
        "total_trips": total,
        "members": members,
        "casual": casuals,
        "avg_duration_seconds": round(avg_duration, 1),
        "avg_duration_minutes": round(avg_duration / 60, 1),
    }


# ---------------------------- CLI ----------------------------

def main():
    """CLI entry point for the ridership data tool."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Bike Share Toronto Ridership Data Tool"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    dl = sub.add_parser("download", help="Download data for a given year")
    dl.add_argument("year", type=int, help="Year to download (2014-2026)")

    sm = sub.add_parser("summary", help="Show a quick summary for a year")
    sm.add_argument("year", type=int, help="Year to summarise")
    sm.add_argument("--sample", type=int, default=None,
                    help="Only load first N rows for a quick peek")

    args = parser.parse_args()

    if args.command == "download":
        path = download_ridership_data(args.year)
        if path:
            print(f"Downloaded -> {path}")
        else:
            print("Download failed.")

    elif args.command == "summary":
        rows = load_ridership(args.year, max_rows=args.sample)
        summary = ridership_summary(rows)
        print(f"\n--- {args.year} Ridership Summary ---")
        for k, v in summary.items():
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
