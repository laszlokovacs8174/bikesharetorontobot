"""
Interactive HTML visualisation of Bike Share Toronto ridership data by year.

Generates a standalone HTML page using Chart.js (loaded from CDN) with:
- Bar chart: total trips per year
- Stacked bar chart: Member vs Casual breakdown
- Line chart: average trip duration per year
- Data table with all metrics

Usage
-----
    python3 -m bikesharetorontobot ridership viz
    python3 -m bikesharetorontobot ridership viz --sample 10000
    python3 -m bikesharetorontobot ridership viz --years 2022 2023 2024
    python3 -m bikesharetorontobot ridership viz -o ~/Desktop/ridership.html
"""

from __future__ import annotations

import webbrowser
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from string import Template
from typing import Optional

from .._config import DATA_DIR
from ..api.ridership import list_available_years
from ..services.trip_service import (
    TripSummary,
    load_ridership,
    ridership_summary,
)


def _load_template(name: str) -> Template:
    """Load an HTML template from ``viz/templates``."""
    resource = files("bikesharetorontobot.viz").joinpath("templates").joinpath(name)
    return Template(resource.read_text(encoding="utf-8"))

def generate_ridership_charts(
    years: Optional[list[int]] = None,
    sample_size: Optional[int] = 5000,
    output_path: Optional[str] = None,
    open_in_browser: bool = True,
) -> str:
    """
    Generate an interactive HTML page with ridership charts across years.

    Parameters
    ----------
    years : list[int] or None
        Years to include. Defaults to all available years (2014–2026).
    sample_size : int or None
        Number of trips to sample per year (for quicker generation). The cap
        is spread across the year's monthly/quarterly files. Set to None to
        load all trips (may be very slow and memory-hungry for large years).
    output_path : str or None
        Where to save the HTML file. Auto-generates a timestamped name
        inside ``data/`` if not provided.
    open_in_browser : bool
        If True, open the visualisation in the default browser.

    Returns
    -------
    str
        Path to the saved HTML file (empty string on error).
    """
    if years is None:
        years = list_available_years()
    if not years:
        print("[ERROR] No years selected.")
        return ""

    print(f"[INFO] Loading ridership data for {len(years)} year(s): {years[0]}–{years[-1]} ...")
    if sample_size:
        print(f"[INFO] Sampling up to {sample_size:,} trips per year ...")

    # ── Load data for each year ──────────────────────────────
    summaries: dict[int, TripSummary] = {}
    failed_years: list[int] = []

    for year in years:
        print(f"   {year} ... ", end="", flush=True)
        try:
            trips = load_ridership(year, max_rows=sample_size)
            if not trips:
                print("no data")
                failed_years.append(year)
                continue
            summary = ridership_summary(trips)
            summaries[year] = summary
            print(
                f"{summary.total_trips:,} trips, "
                f"{summary.members:,} members, "
                f"{summary.casual:,} casual, "
                f"avg {summary.avg_duration_minutes} min"
            )
        except Exception as e:
            print(f"error: {e}")
            failed_years.append(year)

    if not summaries:
        print("[ERROR] No ridership data could be loaded for any year.")
        return ""

    # ── Build JavaScript data arrays ────────────────────────
    chart_years = sorted(summaries.keys())
    total_trips_data = [summaries[y].total_trips for y in chart_years]
    members_data = [summaries[y].members for y in chart_years]
    casual_data = [summaries[y].casual for y in chart_years]
    unknown_data = [summaries[y].unknown for y in chart_years]
    avg_duration_data = [summaries[y].avg_duration_minutes for y in chart_years]

    # Only warn about sampling when the cap actually truncated a year.
    sampled = sample_size is not None and any(
        s.total_trips >= sample_size for s in summaries.values()
    )

    # ── Render HTML template ─────────────────────────────────
    html = _build_html(
        chart_years=chart_years,
        total_trips_data=total_trips_data,
        members_data=members_data,
        casual_data=casual_data,
        unknown_data=unknown_data,
        avg_duration_data=avg_duration_data,
        sampled=sampled,
        sample_size=sample_size or 0,
        failed_years=failed_years,
    )

    # ── Save ─────────────────────────────────────────────────
    if output_path is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = str(DATA_DIR / f"ridership_charts_{ts}.html")

    Path(output_path).write_text(html, encoding="utf-8")
    print(f"\n[INFO] Charts saved → {output_path}")

    if open_in_browser:
        print("[INFO] Opening in browser ...")
        webbrowser.open(f"file://{Path(output_path).resolve()}")

    return output_path


def _build_html(
    chart_years: list[int],
    total_trips_data: list[int],
    members_data: list[int],
    casual_data: list[int],
    unknown_data: list[int],
    avg_duration_data: list[float],
    sampled: bool,
    sample_size: int,
    failed_years: list[int],
) -> str:
    """Build the complete HTML page as a string."""
    years_json = str(chart_years)
    total_json = str(total_trips_data)
    members_json = str(members_data)
    casual_json = str(casual_data)
    unknown_json = str(unknown_data)
    avg_dur_json = str(avg_duration_data)
    has_unknown = any(unknown_data)

    # ── Build the data table rows ─────────────────────────────
    table_rows = ""
    for i, year in enumerate(chart_years):
        total = total_trips_data[i]
        members = members_data[i]
        casual = casual_data[i]
        unknown = unknown_data[i]
        pct_member = round(members / total * 100, 1) if total else 0
        pct_casual = round(casual / total * 100, 1) if total else 0
        pct_unknown = round(unknown / total * 100, 1) if total else 0
        avg_dur = avg_duration_data[i]
        unknown_cells = (
            f"<td>{unknown:,}</td><td>{pct_unknown}%</td>" if has_unknown else ""
        )
        table_rows += f"""
            <tr>
                <td><b>{year}</b></td>
                <td>{total:,}</td>
                <td>{members:,}</td>
                <td>{casual:,}</td>
                <td>{pct_member}%</td>
                <td>{pct_casual}%</td>
                {unknown_cells}
                <td>{avg_dur} min</td>
            </tr>"""

    # Warning about sampling
    total_chart_title = (
        "📊 Total Trips in Sample per Year" if sampled else "📊 Total Trips per Year"
    )
    sample_warning = ""
    if sampled:
        sample_warning = f"""
    <div class="info-banner">
        ⚠️ Showing a deterministic sample of up to <b>{sample_size:,}</b> trips per
        year, spread across each year's monthly/quarterly files (not a random
        sample). <b>Trips</b> and <b>Members/Casual</b> figures are sample counts,
        not yearly totals — use <code>--sample 0</code> to count every trip.
    </div>"""

    failed_note = ""
    if failed_years:
        failed_note = f"""
    <div class="info-banner" style="background:#fff3cd;border-left-color:#856404;">
        ⚠️ No data available for year(s): {', '.join(str(y) for y in failed_years)}
    </div>"""

    unknown_header = (
        '<th><span class="unknown-badge">Unknown</span></th><th>% Unknown</th>'
        if has_unknown
        else ""
    )
    unknown_dataset = (
        """, {{
            label: 'Unknown',
            data: unknownData,
            backgroundColor: 'rgba(120, 120, 120, 0.6)',
            borderColor: 'rgba(120, 120, 120, 1)',
            borderWidth: 1,
            borderRadius: 2,
        }}"""
        if has_unknown
        else ""
    )

    template = _load_template("ridership.html")
    return template.substitute(
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        sample_warning=sample_warning,
        failed_note=failed_note,
        total_chart_title=total_chart_title,
        unknown_header=unknown_header,
        table_rows=table_rows,
        years=years_json,
        total_trips=total_json,
        members=members_json,
        casual=casual_json,
        unknown=unknown_json,
        avg_duration=avg_dur_json,
        unknown_dataset=unknown_dataset,
    )
