"""
Capacity-need visualisation — GeoJSON export and an interactive Leaflet map.

The map is a standalone HTML page (Leaflet from CDN, basemap via
:func:`~.tiles.resolve_tile_source`) with one circle marker per scored
station: size = dock capacity, colour = capacity-need score (red = needs
docks most), click for the full metric breakdown. A layer control switches
between all scored stations and the top 20 candidates.
"""

from __future__ import annotations

import html
import json
import webbrowser
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from string import Template
from typing import Optional

from .._config import DATA_DIR
from ..services.capacity_service import CapacityReport, StationPressure
from .colours import capacity_colour
from .tiles import TileSource, resolve_tile_source

TOP_CANDIDATES = 20

_BOTTLENECK_LABELS = {
    "docks": "docks (fills up)",
    "bikes": "bikes (empties)",
    "both": "both full & empty",
    "none": "no clear bottleneck",
}


def _load_template(name: str) -> Template:
    """Load an HTML template from ``viz/templates``."""
    resource = files("bikesharetorontobot.viz").joinpath("templates").joinpath(name)
    return Template(resource.read_text(encoding="utf-8"))


def capacity_to_geojson(
    report: CapacityReport,
    generated_at: Optional[str] = None,
) -> dict:
    """
    Build an RFC 7946 FeatureCollection of the capacity-need ranking.

    Every scored station with coordinates becomes a Point feature carrying
    the full metric set as properties (including ``None`` for observed
    saturation when no history covers that station).
    """
    features = []
    for pressure in report.station_pressures:
        if pressure.lat is None or pressure.lon is None:
            continue
        features.append({
            "type": "Feature",
            "id": pressure.station_id,
            "geometry": {
                "type": "Point",
                "coordinates": [pressure.lon, pressure.lat],
            },
            "properties": {
                "station_id": pressure.station_id,
                "name": pressure.name,
                "capacity": pressure.capacity,
                "departures": pressure.departures,
                "arrivals": pressure.arrivals,
                "trips_per_dock_day": pressure.trips_per_dock_day,
                "daily_swing_bikes": pressure.daily_swing_bikes,
                "swing_ratio": pressure.swing_ratio,
                "net_daily": pressure.net_daily,
                "direction": pressure.direction,
                "peak_hour_trips": pressure.peak_hour_trips,
                "nearest_station_m": pressure.nearest_station_m,
                "score": pressure.score,
                "est_docks_to_add": pressure.est_docks_to_add,
                "observed_full_pct": pressure.observed_full_pct,
                "observed_empty_pct": pressure.observed_empty_pct,
                "observed_offline_pct": pressure.observed_offline_pct,
                "observed_samples": pressure.observed_samples,
                "bottleneck": pressure.bottleneck,
                "days": report.days,
            },
        })
    collection: dict = {"type": "FeatureCollection", "features": features}
    if generated_at:
        collection["metadata"] = {"generated_at": generated_at}
    return collection


def _popup_html(pressure: StationPressure) -> str:
    """Popup markup for one station's capacity-need breakdown."""
    name = html.escape(pressure.name or pressure.station_id)
    rows = [
        ("🚲 Trips / dock / day", f"{pressure.trips_per_dock_day:.2f}"),
        (
            "📈 Daily swing",
            f"{pressure.daily_swing_bikes:.1f} bikes "
            f"({pressure.swing_ratio:.2f}× docks)",
        ),
        (
            "🧩 Bottleneck",
            _BOTTLENECK_LABELS.get(pressure.bottleneck, pressure.bottleneck),
        ),
        (
            "➡️ Net / day",
            f"{pressure.net_daily:+.1f} ({html.escape(pressure.direction)})",
        ),
        ("⏱️ Peak-hour trips", f"{pressure.peak_hour_trips:.1f}"),
        ("🧮 Need score", f"<b>{pressure.score:.1f}</b> / 100"),
        ("➕ Est. docks to add", f"{pressure.est_docks_to_add}"),
    ]
    if pressure.observed_samples:
        rows.append((
            "📊 Observed full / empty",
            f"{pressure.observed_full_pct or 0.0:.1f}% / "
            f"{pressure.observed_empty_pct or 0.0:.1f}% "
            f"({pressure.observed_samples:,} snapshots)",
        ))
    if pressure.nearest_station_m is not None:
        rows.append(("📍 Nearest station", f"{pressure.nearest_station_m:.0f} m"))
    table = "".join(
        f"<tr><td>{label}</td><td>{value}</td></tr>" for label, value in rows
    )
    return (
        '<div style="font-family:sans-serif;font-size:12px;min-width:230px;">'
        f"<b>{name}</b><br>"
        f'<span style="color:#666;font-size:11px;">ID: '
        f"{html.escape(pressure.station_id)} · {pressure.capacity} docks</span>"
        '<hr style="margin:4px 0;">'
        f"<table>{table}</table>"
        "</div>"
    )


def _marker_rows(pressures: list[StationPressure]) -> list[list]:
    """JS-friendly marker tuples: ``[lat, lon, radius, colour, popup, tip, score]``."""
    rows: list[list] = []
    for pressure in pressures:
        if pressure.lat is None or pressure.lon is None:
            continue
        rows.append([
            pressure.lat,
            pressure.lon,
            round(max(4.0, min(pressure.capacity / 2.0, 30.0)), 1),
            capacity_colour(pressure.score),
            _popup_html(pressure),
            f"{pressure.name} — score {pressure.score:.0f} · "
            f"{pressure.capacity} docks",
            pressure.score,
        ])
    return rows


def _summary_html(report: CapacityReport) -> str:
    """Short summary card content for the capacity map."""
    parts = []
    if report.first_date and report.last_date:
        parts.append(
            f"Window: <b>{report.first_date.isoformat()} → "
            f"{report.last_date.isoformat()}</b> ({report.days} days)"
        )
    parts.append(f"Trips read: <b>{report.total_trips:,}</b>")
    parts.append(f"Stations scored: <b>{len(report.station_pressures):,}</b>")
    if report.history_days:
        parts.append(
            f"Recorded history: <b>{report.history_days}</b> day(s) · "
            f"{report.history_stations} station(s)"
        )
    return "<br>".join(parts)


def generate_capacity_map(
    report: CapacityReport,
    *,
    title: Optional[str] = None,
    output_path: Optional[str] = None,
    open_in_browser: bool = True,
    tile_source: Optional[TileSource] = None,
) -> str:
    """
    Write the interactive capacity-need map and return the saved path.

    Parameters
    ----------
    report : CapacityReport
        Result of :func:`~bikesharetorontobot.services.capacity_service.analyse_capacity`.
    title : str or None
        Heading for the summary card (default: "Capacity need").
    output_path : str or None
        Where to save the HTML. Defaults to ``data/capacity_TIMESTAMP.html``.
    open_in_browser : bool
        Open the saved page in the default browser.
    tile_source : TileSource or None
        Basemap tiles (default: the configured provider, i.e. OpenStreetMap).
    """
    tile_source = tile_source or resolve_tile_source()
    all_rows = _marker_rows(report.station_pressures)
    full_js = json.dumps(all_rows, ensure_ascii=False).replace("</", "<\\/")
    top_js = json.dumps(
        all_rows[:TOP_CANDIDATES], ensure_ascii=False
    ).replace("</", "<\\/")

    template = _load_template("capacity.html")
    html_text = template.substitute(
        title=html.escape(title or "Capacity need"),
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        summary_html=_summary_html(report),
        all_data=full_js,
        top_data=top_js,
        tile_source=json.dumps(
            {
                "url": tile_source.url,
                "attribution": tile_source.attribution,
                "maxZoom": tile_source.max_zoom,
                "subdomains": tile_source.subdomains,
            }
        ),
    )

    if output_path is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = str(DATA_DIR / f"capacity_{ts}.html")
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html_text, encoding="utf-8")
    print(f"[INFO] Capacity map saved → {output_path}")
    if open_in_browser:
        print("[INFO] Opening in browser ...")
        webbrowser.open(f"file://{target.resolve()}")
    return str(target)
