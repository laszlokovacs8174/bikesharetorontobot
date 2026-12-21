"""
Trip service — loads, parses and summarises ridership records.

This replaces the old ``models/trip.py`` which mixed data parsing with
business logic. Now pure data structures live in ``models/trip.py`` and
the loading/summary logic lives here.

Archive layouts handled here
----------------------------
* **ZIP (2017–2026)** — the archives usually contain several CSVs, not one:
  2017–2019 ship four quarterly files, 2020–2025 ship monthly files, while
  2024 and 2026 ship a single yearly file. Every CSV in the archive is read.
* **XLSX (2014–2016)** — the 2016 workbook has two quarterly sheets with
  ``trip_start_time`` / ``from_station_name`` style columns; the
  2014/2015 workbook only contains aggregate origin-destination matrices
  and cannot be expanded into individual trips, so it raises
  :class:`UnsupportedDatasetError`.
"""

from __future__ import annotations

import csv
import io
import math
import re
import zipfile
from pathlib import Path
from typing import Iterator, Optional

from .._config import DATA_DIR, YEAR_FILES
from ..api.ridership import download_ridership_data
from ..models.trip import Trip


class UnsupportedDatasetError(ValueError):
    """Raised when a data file uses a layout that cannot be read as trips."""


def _csv_member_names(zf: zipfile.ZipFile) -> list[str]:
    """
    Return the CSV members of an archive, sorted so that month/quarter
    files are read in chronological order when their names allow it.
    """
    return sorted(n for n in zf.namelist() if n.lower().endswith(".csv"))


def _member_month_range(name: str) -> Optional[range]:
    """
    Infer the months covered by an archive member from its filename.

    Examples: ``... (2017 Q4).csv`` -> Oct–Dec, ``bikeshare_2025_12.csv``
    -> December. Returns None when the name carries no period information.
    """
    quarter = re.search(r"[Qq]([1-4])", name)
    if quarter:
        q = int(quarter.group(1))
        return range((q - 1) * 3 + 1, q * 3 + 1)

    month = re.search(r"(?:^|[^0-9])20\d{2}[-_ ]?(0[1-9]|1[0-2])(?:[^0-9]|$)", name)
    if month:
        m = int(month.group(1))
        return range(m, m + 1)
    return None


def _iter_csv_from_zip(
    zip_path: Path,
    max_rows: Optional[int] = None,
) -> Iterator[tuple[Optional[range], dict]]:
    """
    Stream ``(month_range, row)`` tuples from **every** CSV in the archive.

    Parameters
    ----------
    zip_path : Path
        Archive to read.
    max_rows : int or None
        Total row cap. When set, the cap is spread evenly over the archive
        members (one month/quarter each) instead of stopping after the
        first member, so a sample still covers the whole year.

    Yields
    ------
    tuple[range or None, dict]
        The months covered by the member (from its filename) and one dict
        per CSV row.
    """
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = _csv_member_names(zf)
        if not names:
            print(f"[ERROR] No CSV found in {zip_path}")
            return

        per_member = 0
        if max_rows is not None:
            per_member = max(1, math.ceil(max_rows / len(names)))

        produced = 0
        for name in names:
            month_range = _member_month_range(name)
            in_member = 0
            with zf.open(name) as raw:
                # Stream instead of decoding the whole file: the 2024 CSV is
                # ~1 GB uncompressed.
                text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
                for row in csv.DictReader(text):
                    yield month_range, row
                    produced += 1
                    in_member += 1
                    if max_rows is not None and (
                        produced >= max_rows or in_member >= per_member
                    ):
                        break
            if max_rows is not None and produced >= max_rows:
                return


def _parse_csv_from_zip(
    zip_path: Path,
    max_rows: Optional[int] = None,
) -> list[dict]:
    """Return the rows of every CSV in a zip archive (see :func:`_iter_csv_from_zip`)."""
    return [row for _, row in _iter_csv_from_zip(zip_path, max_rows=max_rows)]


# Years whose slash-separated timestamps are usually day-first (D/M/YYYY).
# The City changed software providers in July 2016: the 2016 text cells and
# most 2017 files are day-first, while 2018+ files are month-first. 2017 Q4 is
# the exception (M/D/YY); the per-file month hint from
# _member_month_range() resolves such ambiguous dates.
_DAY_FIRST_YEARS = frozenset({2014, 2015, 2016, 2017})

# The 2014/2015 workbook is an aggregate origin-destination matrix.
_OD_MATRIX_HEADERS = {"start_terminal", "end_terminal"}

# Columns that mark a worksheet as trip-level data.
_TRIP_HEADER_KEYS = {
    "trip_id",
    "start_time",
    "start_station_name",
    "trip_duration_seconds",
}


def _normalise_column(name, index: int) -> str:
    """Normalise an XLSX header cell to a snake_case key."""
    if name is None or str(name).strip() == "":
        return f"col_{index}"
    return re.sub(r"\s+", "_", str(name).strip().lower())


def _canonical_row(header: list[str], values) -> dict:
    """Zip a worksheet header with one row."""
    row = {}
    for i, value in enumerate(values):
        key = header[i] if i < len(header) else f"col_{i}"
        row[key] = value
    return row


def _load_ridership_xlsx(
    path: Path,
    max_rows: Optional[int] = None,
) -> list[dict]:
    """
    Load trip-level rows from every sheet of an XLSX ridership file.

    The 2014/2015 workbook only contains aggregate origin-destination
    counts (``Start Terminal`` / ``End Terminal``) and cannot be expanded
    into individual trips, so it raises :class:`UnsupportedDatasetError`
    rather than returning rows with no usable fields.

    Parameters
    ----------
    path : Path
        Workbook to read.
    max_rows : int or None
        Total row cap, spread evenly over the workbook's sheets.

    Returns
    -------
    list[dict]
        Rows keyed by canonical snake_case column names.
    """
    try:
        import openpyxl
    except ImportError:
        print("[ERROR] openpyxl is required to read .xlsx files.")
        print("        Install it: pip install openpyxl")
        return []

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

    per_sheet = 0
    if max_rows is not None:
        per_sheet = max(1, math.ceil(max_rows / max(1, len(wb.worksheets))))

    result: list[dict] = []
    try:
        for sheet in wb.worksheets:
            rows = sheet.iter_rows(values_only=True)

            # Find the header row: some sheets have a merged title row above it.
            header: Optional[list[str]] = None
            for raw_row in rows:
                if sum(1 for v in raw_row if v not in (None, "")) < 2:
                    continue
                header = [_normalise_column(c, i) for i, c in enumerate(raw_row)]
                break

            if header is None:
                continue  # empty sheet

            keys = set(header)
            if keys & _OD_MATRIX_HEADERS:
                raise UnsupportedDatasetError(
                    f"{path.name} contains the 2014/2015 aggregate "
                    "origin-destination layout (Start Terminal / End Terminal "
                    "counts), which cannot be expanded into individual trips."
                )
            if not (keys & _TRIP_HEADER_KEYS):
                continue  # not a trip sheet (station keys, demographics, ...)

            taken = 0
            for raw_row in rows:
                if max_rows is not None and (
                    len(result) >= max_rows or taken >= per_sheet
                ):
                    break
                if raw_row is None or all(v is None for v in raw_row):
                    continue
                result.append(_canonical_row(header, raw_row))
                taken += 1

            if max_rows is not None and len(result) >= max_rows:
                break
    finally:
        wb.close()

    return result


# ── Public API ──────────────────────────────────────────────────


def iter_ridership(
    year: int,
    download_if_missing: bool = True,
    max_rows: Optional[int] = None,
) -> Iterator[Trip]:
    """
    Lazily yield Trip objects for a given year.

    Same sources and error behaviour as :func:`load_ridership`, but rows are
    streamed instead of materialised: use this when aggregating over a full
    year (e.g. OD pair counting), where the 2026 file holds millions of
    trips. Errors (unknown year, unsupported layouts) surface when iteration
    starts, not when the generator is created.

    Parameters
    ----------
    year : int
        The year to load (2014–2026).
    download_if_missing : bool
        If True, automatically download the data file if it's not local.
    max_rows : int or None
        If set, cap the number of yielded trips (spread across the archive
        members exactly like :func:`load_ridership`).
    """
    filename = YEAR_FILES.get(year)
    if not filename:
        raise ValueError(f"Unknown year: {year}")

    local_path = DATA_DIR / filename

    # 2014–2017 timestamps are day-first; 2018+ are month-first.
    day_first = year in _DAY_FIRST_YEARS

    if not local_path.exists():
        if download_if_missing:
            print(f"[INFO] File not found locally; downloading {year} data ...")
            downloaded = download_ridership_data(year)
            if downloaded is None:
                return
            local_path = downloaded
        else:
            print(f"[WARN] {local_path} not found and download_if_missing=False")
            return

    # 2014-2015 & 2016 are .xlsx files
    if local_path.suffix == ".xlsx":
        for row in _load_ridership_xlsx(local_path, max_rows):
            yield Trip.from_dict(row, day_first=day_first)
        return

    # 2017+ are ZIPs containing one or more CSVs
    if local_path.suffix == ".zip":
        for month_range, row in _iter_csv_from_zip(local_path, max_rows=max_rows):
            yield Trip.from_dict(row, day_first=day_first, month_range=month_range)
        return

    print(f"[ERROR] Unsupported file format: {local_path.suffix}")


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
        If set, cap the number of returned trips. The cap is spread evenly
        over the archive members (months/quarters) or workbook sheets, so
        the result still covers the whole year rather than only January.
        Note this is a deterministic "head of each file" sample, not a
        random sample.

    Returns
    -------
    list[Trip]
        Each element is a typed Trip object.

    Raises
    ------
    ValueError
        If the year is unknown.
    UnsupportedDatasetError
        If the year's file uses a layout that cannot be read as trips
        (currently the 2014/2015 aggregate workbook).
    """
    return list(
        iter_ridership(
            year, download_if_missing=download_if_missing, max_rows=max_rows
        )
    )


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
        "unknown": int,
        "avg_duration_seconds": float,
        "avg_duration_minutes": float,
    }


def _classify_user_type(value: Optional[str]) -> str:
    """
    Map the year-specific user-type labels onto ``member``/``casual``/``unknown``.

    The portal has used "Member", "Annual Member", "Casual" and
    "Casual Member" over the years. "Casual Member" is a casual rider, so
    the casual check comes first.
    """
    text = (value or "").strip().lower()
    if "casual" in text:
        return "casual"
    if "member" in text:
        return "member"
    return "unknown"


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
        Dict-like summary with attribute access. ``members + casual +
        unknown == total_trips`` always holds.
    """
    total = len(trips)
    if total == 0:
        return TripSummary(
            total_trips=0,
            members=0,
            casual=0,
            unknown=0,
            avg_duration_seconds=0.0,
            avg_duration_minutes=0.0,
        )

    members = 0
    casuals = 0
    unknown = 0
    durations = [t.trip_duration_seconds for t in trips if t.trip_duration_seconds is not None]

    for t in trips:
        kind = _classify_user_type(t.user_type)
        if kind == "member":
            members += 1
        elif kind == "casual":
            casuals += 1
        else:
            unknown += 1

    avg_duration = (sum(durations) / len(durations)) if durations else 0.0

    return TripSummary(
        total_trips=total,
        members=members,
        casual=casuals,
        unknown=unknown,
        avg_duration_seconds=round(avg_duration, 1),
        avg_duration_minutes=round(avg_duration / 60, 1),
    )
