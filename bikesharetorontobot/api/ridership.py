"""
Low-level ridership data downloader.

Downloads trip data ZIP/XLSX files from the City of Toronto Open Data portal.
Data source: https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/
"""

from pathlib import Path
from typing import Optional

from .._config import DATA_DIR, OPENDATA_BASE, RIDERSHIP_DOWNLOAD_TIMEOUT, YEAR_FILES
from ._http import session


def list_available_years() -> list[int]:
    """Return sorted list of years available from the portal definition."""
    return sorted(YEAR_FILES.keys())


def download_ridership_data(
    year: int,
    dest_dir: Optional[Path] = None,
) -> Optional[Path]:
    """
    Download the ridership data file for the given year.

    Parameters
    ----------
    year : int
        Year to download (2014–2026).
    dest_dir : Path or None
        Destination directory. Defaults to ``data/``.

    Returns
    -------
    Path or None
        Path to the downloaded file, or None on failure.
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
    resp = session.get(url, timeout=RIDERSHIP_DOWNLOAD_TIMEOUT)
    resp.raise_for_status()

    dest_path.write_bytes(resp.content)
    print(f"[INFO] Saved to {dest_path} ({len(resp.content):,} bytes)")
    return dest_path
