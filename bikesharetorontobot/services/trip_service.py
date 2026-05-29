"""
Trip service — loads, parses and summarises ridership records.

This replaces the old ``models/trip.py`` which mixed data parsing with
business logic. Now pure data structures live in ``models/trip.py`` and
the loading/summary logic lives here.
"""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path
from typing import Optional

from .._config import YEAR_FILES, DATA_DIR
from ..api.ridership import download_ridership_data
from ..models.trip import Trip


def _ci_get(row: dict, *keys: str):
    """
    Case-insensitive dict lookup. Returns the first matching value.

    Handles varying CSV column names across years
    (e.g. ``Trip_Duration`` vs ``trip_duration_seconds``).
    """
    for key in keys:
        if key in row:
            return row[key]
        for k in row:
            if k.lower() == key.lower():
                return row[k]
    return None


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


def _load_ridership_xlsx(
    path: Path,
    max_rows: Optional[int] = None,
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

    header = [
        str(c).lower().replace(" ", "_") if c else f"col_{i}"
        for i, c in enumerate(rows[0])
    ]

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


# ── Public API ──────────────────────────────────────────────────


def load_ridership(
    year: int,
    download_if_missing: bool = True,
    max_rows: Optional[int] = None,
) -> list[Trip]:
    """
    Load ridership data for a given year.

    Parameters
    ----------
    year : int
        The year to load (2014–2026).
    download_if_missing : bool
        If True, automatically download the data file if it's not local.
    max_rows : int or None
        If set, only return the first N rows (useful for sampling).

    Returns
    -------
    list[Trip]
        Each element is a typed Trip object.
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
        raw_rows = _load_ridership_xlsx(local_path, max_rows)
        return [Trip.from_dict(r) for r in raw_rows]

    # 2017+ are ZIPs containing CSVs
    if local_path.suffix == ".zip":
        raw_rows = _parse_csv_from_zip(local_path)
        if max_rows is not None:
            raw_rows = raw_rows[:max_rows]
        return [Trip.from_dict(r) for r in raw_rows]

    print(f"[ERROR] Unsupported file format: {local_path.suffix}")
    []


class TripSummary(dict):
    """
    Quick summary of ridership data.

    Behaves like a dict for backward compatibility but provides
    attribute access for convenience.

    Notes
    -----
    Attribute access delegates to dict lookup via ``__getattr__``,
    so these class annotations are informational only (they are NOT
    set as real class attributes to avoid shadowing ``__getattr__``).
    """

    def __getattr__(self, name: str):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(f"TripSummary has no attribute '{name}'")

    # NOTE: Type annotations only — intentionally NOT assigned as class
    # attributes to avoid shadowing ``__getattr__``.
    __annotations__ = {
        "total_trips": int,
        "members": int,
        "casual": int,
        "avg_duration_seconds": float,
        "avg_duration_minutes": float,
    }


def ridership_summary(trips: list[Trip]) -> TripSummary:
    """
    Compute a quick summary of ridership data.

    Parameters
    ----------
    trips : list[Trip]
        Trip objects from :func:`load_ridership`.

    Returns
    -------
    TripSummary
        Dict-like summary with attribute access.
    """
    total = len(trips)
    if total == 0:
        return TripSummary(
            total_trips=0,
            members=0,
            casual=0,
            avg_duration_seconds=0.0,
            avg_duration_minutes=0.0,
        )

    members = 0
    casuals = 0
    durations = [t.trip_duration_seconds for t in trips if t.trip_duration_seconds is not None]

    for t in trips:
        ut = (t.user_type or "").lower()
        if ut == "member":
            members += 1
        elif ut in ("casual", ""):
            casuals += 1

    avg_duration = (sum(durations) / len(durations)) if durations else 0.0

    return TripSummary(
        total_trips=total,
        members=members,
        casual=casuals,
        avg_duration_seconds=round(avg_duration, 1),
        avg_duration_minutes=round(avg_duration / 60, 1),
    )
