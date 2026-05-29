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
from pathlib import Path
from typing import Optional

from .._config import DATA_DIR
from ..api.ridership import list_available_years
from ..services.trip_service import (
    load_ridership,
    ridership_summary,
    TripSummary,
)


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
        Number of trips to sample per year (for quicker generation).
        Set to None to load all trips (may be very slow for large years).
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
    avg_duration_data = [summaries[y].avg_duration_minutes for y in chart_years]

    sampled = sample_size is not None

    # ── Render HTML template ─────────────────────────────────
    html = _build_html(
        chart_years=chart_years,
        total_trips_data=total_trips_data,
        members_data=members_data,
        casual_data=casual_data,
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
    avg_dur_json = str(avg_duration_data)

    # ── Build the data table rows ─────────────────────────────
    table_rows = ""
    for i, year in enumerate(chart_years):
        total = total_trips_data[i]
        members = members_data[i]
        casual = casual_data[i]
        pct_member = round(members / total * 100, 1) if total else 0
        pct_casual = round(casual / total * 100, 1) if total else 0
        avg_dur = avg_duration_data[i]
        table_rows += f"""
            <tr>
                <td><b>{year}</b></td>
                <td>{total:,}</td>
                <td>{members:,}</td>
                <td>{casual:,}</td>
                <td>{pct_member}%</td>
                <td>{pct_casual}%</td>
                <td>{avg_dur} min</td>
            </tr>"""

    # Warning about sampling
    sample_warning = ""
    if sampled:
        sample_warning = f"""
    <div class="info-banner">
        ⚠️ Showing a sample of up to <b>{sample_size:,}</b> trips per year.
        Totals reflect the sample, not the full year.
        <a href="#" onclick="document.getElementById('sample-note').style.display='none'; return false;">Dismiss</a>
    </div>"""

    failed_note = ""
    if failed_years:
        failed_note = f"""
    <div class="info-banner" style="background:#fff3cd;border-left-color:#856404;">
        ⚠️ No data available for year(s): {', '.join(str(y) for y in failed_years)}
    </div>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Bike Share Toronto — Ridership by Year</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: #f5f5f5;
    color: #333;
    padding: 20px;
  }}
  .container {{ max-width: 1200px; margin: 0 auto; }}
  h1 {{
    font-size: 1.8rem;
    margin-bottom: 4px;
    color: #1a1a2e;
  }}
  .subtitle {{
    color: #666;
    font-size: 0.95rem;
    margin-bottom: 24px;
  }}
  .info-banner {{
    background: #e8f4fd;
    border-left: 4px solid #2196f3;
    padding: 12px 16px;
    border-radius: 6px;
    margin-bottom: 20px;
    font-size: 0.9rem;
  }}
  .charts-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 20px;
    margin-bottom: 30px;
  }}
  @media (max-width: 800px) {{
    .charts-grid {{ grid-template-columns: 1fr; }}
  }}
  .chart-card {{
    background: white;
    border-radius: 10px;
    padding: 20px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
  }}
  .chart-card h2 {{
    font-size: 1.1rem;
    margin-bottom: 12px;
    color: #444;
  }}
  .chart-card.full-width {{
    grid-column: 1 / -1;
  }}
  .chart-wrapper {{
    position: relative;
    height: 320px;
  }}
  .data-table {{
    background: white;
    border-radius: 10px;
    padding: 20px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
    overflow-x: auto;
    margin-bottom: 20px;
  }}
  .data-table h2 {{
    font-size: 1.1rem;
    margin-bottom: 12px;
    color: #444;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.9rem;
  }}
  th {{
    background: #f8f9fa;
    text-align: left;
    padding: 10px 12px;
    border-bottom: 2px solid #dee2e6;
    white-space: nowrap;
  }}
  td {{
    padding: 8px 12px;
    border-bottom: 1px solid #eee;
  }}
  tr:hover {{ background: #f8f9fa; }}
  .member-badge {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 10px;
    font-size: 0.8rem;
    background: #e3f2fd;
    color: #1565c0;
  }}
  .casual-badge {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 10px;
    font-size: 0.8rem;
    background: #fff3e0;
    color: #e65100;
  }}
  .footer {{
    text-align: center;
    color: #999;
    font-size: 0.85rem;
    padding: 20px 0;
  }}
</style>
</head>
<body>
<div class="container">

<h1>🚲 Bike Share Toronto — Ridership by Year</h1>
<p class="subtitle">Data from Toronto Open Data portal &mdash; Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>

{sample_warning}
{failed_note}

<div class="charts-grid">
  <div class="chart-card">
    <h2>📊 Total Trips per Year</h2>
    <div class="chart-wrapper">
      <canvas id="totalTripsChart"></canvas>
    </div>
  </div>
  <div class="chart-card">
    <h2>👥 Member vs Casual</h2>
    <div class="chart-wrapper">
      <canvas id="memberCasualChart"></canvas>
    </div>
  </div>
  <div class="chart-card full-width">
    <h2>⏱️ Average Trip Duration</h2>
    <div class="chart-wrapper" style="height:280px;">
      <canvas id="avgDurationChart"></canvas>
    </div>
  </div>
</div>

<div class="data-table">
  <h2>📋 Data Table</h2>
  <table>
    <thead>
      <tr>
        <th>Year</th>
        <th>Total Trips</th>
        <th><span class="member-badge">Members</span></th>
        <th><span class="casual-badge">Casual</span></th>
        <th>% Member</th>
        <th>% Casual</th>
        <th>Avg Duration</th>
      </tr>
    </thead>
    <tbody>
      {table_rows}
    </tbody>
  </table>
</div>

<div class="footer">
  Generated by <b>Bike Share Toronto Bot</b> &mdash;
  <a href="https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/" target="_blank">Data source</a>
</div>

</div>

<script>
// ── Data ─────────────────────────────────────────────────────
var years = {years_json};
var totalTripsData = {total_json};
var membersData = {members_json};
var casualData = {casual_json};
var avgDurationData = {avg_dur_json};

// ── Shared chart defaults ────────────────────────────────────
Chart.defaults.font.family = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";
Chart.defaults.color = '#666';

// ── Chart 1: Total Trips per Year ────────────────────────────
new Chart(document.getElementById('totalTripsChart'), {{
    type: 'bar',
    data: {{
        labels: years,
        datasets: [{{
            label: 'Total Trips',
            data: totalTripsData,
            backgroundColor: 'rgba(66, 133, 244, 0.7)',
            borderColor: 'rgba(66, 133, 244, 1)',
            borderWidth: 1,
            borderRadius: 4,
        }}]
    }},
    options: {{
        responsive: true,
        maintainAspectRatio: false,
        plugins: {{
            legend: {{ display: false }},
            tooltip: {{
                callbacks: {{
                    label: function(ctx) {{
                        return ctx.parsed.y.toLocaleString() + ' trips';
                    }}
                }}
            }}
        }},
        scales: {{
            y: {{
                beginAtZero: true,
                ticks: {{
                    callback: function(value) {{
                        return value.toLocaleString();
                    }}
                }}
            }}
        }}
    }}
}});

// ── Chart 2: Member vs Casual (stacked bar) ──────────────────
new Chart(document.getElementById('memberCasualChart'), {{
    type: 'bar',
    data: {{
        labels: years,
        datasets: [{{
            label: 'Members',
            data: membersData,
            backgroundColor: 'rgba(66, 133, 244, 0.8)',
            borderColor: 'rgba(66, 133, 244, 1)',
            borderWidth: 1,
            borderRadius: 2,
        }}, {{
            label: 'Casual',
            data: casualData,
            backgroundColor: 'rgba(255, 152, 0, 0.7)',
            borderColor: 'rgba(255, 152, 0, 1)',
            borderWidth: 1,
            borderRadius: 2,
        }}]
    }},
    options: {{
        responsive: true,
        maintainAspectRatio: false,
        plugins: {{
            legend: {{
                position: 'top',
                labels: {{ boxWidth: 12, padding: 12 }}
            }},
            tooltip: {{
                callbacks: {{
                    label: function(ctx) {{
                        return ctx.dataset.label + ': ' + ctx.parsed.y.toLocaleString();
                    }}
                }}
            }}
        }},
        scales: {{
            x: {{ stacked: true }},
            y: {{
                stacked: true,
                beginAtZero: true,
                ticks: {{
                    callback: function(value) {{
                        return value.toLocaleString();
                    }}
                }}
            }}
        }}
    }}
}});

// ── Chart 3: Average Trip Duration ────────────────────────────
new Chart(document.getElementById('avgDurationChart'), {{
    type: 'line',
    data: {{
        labels: years,
        datasets: [{{
            label: 'Avg Duration (min)',
            data: avgDurationData,
            borderColor: 'rgba(76, 175, 80, 1)',
            backgroundColor: 'rgba(76, 175, 80, 0.1)',
            fill: true,
            tension: 0.3,
            pointRadius: 5,
            pointBackgroundColor: 'rgba(76, 175, 80, 1)',
            pointBorderColor: 'white',
            pointBorderWidth: 2,
        }}]
    }},
    options: {{
        responsive: true,
        maintainAspectRatio: false,
        plugins: {{
            legend: {{ display: false }},
            tooltip: {{
                callbacks: {{
                    label: function(ctx) {{
                        return ctx.parsed.y + ' minutes';
                    }}
                }}
            }}
        }},
        scales: {{
            y: {{
                beginAtZero: true,
                title: {{
                    display: true,
                    text: 'Minutes',
                }}
            }}
        }}
    }}
}});
</script>
</body>
</html>"""
