"""
Interactive HTML map of Bike Share Toronto stations.

Generates a standalone HTML page with three toggleable views:
- 🔍 Looking for a bike     — coloured by bike availability
- 🅿️ Looking for a dock     — coloured by free dock availability
- ⚡ Looking for an e-bike   — coloured by e-bike availability

Also includes a 📍 Find me button (bottom-right) that uses the browser's
Geolocation API to show your current position on the map with a blue dot
and accuracy circle, plus a "Nearest stations" panel with straight-line
distances and live counts. The map follows you as you move — tap again to stop.

When served via ``serve_map()``, the map auto-updates every 30 seconds by
polling a ``/api/stations`` JSON endpoint on the same server, so station
status refreshes without a full page reload.
"""

import html
import json
import webbrowser
from datetime import datetime, timezone, tzinfo
from importlib.resources import files
from pathlib import Path
from string import Template
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .._config import DATA_DIR
from ..services.station_service import (
    fetch_all_stations,
)
from ..services.station_service import (
    system_summary as fetch_system_summary,
)
from .colours import OFFLINE, bike_colour, dock_colour, ebike_colour
from .tiles import TileSource, resolve_tile_source

API_ENDPOINT = "/api/stations"

# The map shows timestamps in Toronto local time. ``ZoneInfo`` needs a system
# tz database; on platforms without one (e.g. Windows without ``tzdata``) fall
# back to UTC so map generation never crashes on a missing zone.
try:
    _TORONTO_TZ: tzinfo = ZoneInfo("America/Toronto")
except ZoneInfoNotFoundError:  # pragma: no cover - depends on host tzdata
    _TORONTO_TZ = timezone.utc


def _load_template(name: str) -> Template:
    """Load an HTML template from ``viz/templates``."""
    resource = files("bikesharetorontobot.viz").joinpath("templates").joinpath(name)
    return Template(resource.read_text(encoding="utf-8"))

def build_station_json(silent: bool = False) -> tuple[str, str, dict]:
    """
    Fetch fresh station data and return:
        - json_data (str): JSON string for the /api/stations endpoint
        - timestamp_str (str): human-readable timestamp
        - summary (dict): system summary

    Parameters
    ----------
    silent : bool
        Suppress the "[INFO] Preparing N stations ..." line (used by the
        auto-update endpoint, which is polled every 30 seconds).
    """
    stations = fetch_all_stations()
    summary = fetch_system_summary()
    timestamp_str = datetime.now(_TORONTO_TZ).strftime(
        "%Y-%m-%d %H:%M:%S %Z"
    )

    marker_data = []
    for sid, s in stations.items():
        if s.lat is None or s.lon is None:
            continue

        name = s.name or "?"
        capacity = s.capacity or 0
        radius_capacity = s.capacity or 1
        bikes = s.num_bikes_available
        docks = s.num_docks_available
        mechanical = s.num_mechanical
        ebike = s.num_ebike
        disabled_bikes = s.num_bikes_disabled
        groups = ", ".join(s.groups)
        online = s.is_online
        last_str = (
            datetime.fromtimestamp(s.last_reported, tz=_TORONTO_TZ).strftime("%H:%M %Z")
            if s.last_reported
            else "N/A"
        )

        bike_ratio = s.bike_ratio
        ebike_ratio = s.ebike_ratio
        radius = max(4, min(radius_capacity / 2, 30))
        safe_name = html.escape(name)
        safe_groups = html.escape(groups) if groups else "&mdash;"
        dock_line = (
            f"<b>{docks}</b> / {capacity}" if capacity else f"<b>{docks}</b>"
        )
        tooltip = html.escape(f"{name} — {bikes} bikes / {docks} docks")

        popup_html = f"""
        <div style="font-family:sans-serif;font-size:13px;min-width:200px;">
            <b>{safe_name}</b><br>
            <span style="color:#666;font-size:11px;">ID: {html.escape(sid)}</span>
            <hr style="margin:4px 0;">
            <table>
                <tr><td>🚲 Bikes available</td><td><b>{bikes}</b></td></tr>
                <tr><td>&nbsp;&nbsp;└ Mechanical</td><td>{mechanical}</td></tr>
                <tr><td>&nbsp;&nbsp;└ E-bike</td><td>{ebike}</td></tr>
                <tr><td>🅿️ Free docks</td><td>{dock_line}</td></tr>
                <tr><td>⚠️ Disabled bikes</td><td>{disabled_bikes}</td></tr>
                <tr><td>📍 Groups</td><td>{safe_groups}</td></tr>
                <tr><td>🕐 Last updated</td><td>{last_str}</td></tr>
            </table>
        </div>
        """.strip()

        marker_data.append({
            "lat": s.lat,
            "lon": s.lon,
            "radius": radius,
            "online": online,
            "bike_ratio": bike_ratio,
            "ebike_ratio": ebike_ratio,
            "bike_colour": bike_colour(bike_ratio) if online else OFFLINE,
            "dock_colour": dock_colour(s.dock_ratio) if online else OFFLINE,
            "ebike_colour": ebike_colour(ebike_ratio) if online else OFFLINE,
            "popup": popup_html,
            "tooltip": tooltip,
            # Plain fields for the "Nearest stations" panel (client-side maths).
            "station_id": sid,
            "name": name,
            "num_bikes_available": bikes,
            "num_docks_available": docks,
            "num_ebike": ebike,
        })

    json_data = json.dumps({
        "timestamp": timestamp_str,
        "stations": marker_data,
        "summary": {
            "total_stations": summary["total_stations"],
            "total_bikes_available": summary["total_bikes_available"],
            "mechanical_bikes": summary["mechanical_bikes"],
            "ebikes": summary["ebikes"],
            "total_docks_available": summary["total_docks_available"],
            "utilization_pct": summary["utilization_pct"],
            "empty_stations": summary["empty_stations"],
            "full_stations": summary["full_stations"],
        },
    })

    if not silent:
        print(f"[INFO] Preparing {len(marker_data)} stations ...")
    return json_data, timestamp_str, summary


def generate_station_map(
    output_path: Optional[str] = None,
    open_in_browser: bool = True,
) -> str:
    """
    Generate an interactive HTML map with bike-view / dock-view / e-bike-view toggle.

    Parameters
    ----------
    output_path : str or None
        Where to save the HTML file. Auto-generates a timestamped name
        inside ``data/`` if not provided.
    open_in_browser : bool
        If True, open the map in the default browser.

    Returns
    -------
    str
        Path to the saved HTML file (empty string on error).
    """
    print("[INFO] Fetching live station data ...")
    html = _build_map_html(auto_update=False)

    # ── Save ──────────────────────────────────────────────
    if output_path is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = str(DATA_DIR / f"bikeshare_map_{ts}.html")

    Path(output_path).write_text(html, encoding="utf-8")
    print(f"[INFO] Map saved → {output_path}")

    if open_in_browser:
        print("[INFO] Opening in browser ...")
        webbrowser.open(f"file://{Path(output_path).resolve()}")

    return output_path


def _build_map_html(
    auto_update: bool = False,
    api_endpoint: str = "",
    tile_source: Optional[TileSource] = None,
) -> str:
    """
    Build and return the complete HTML page as a string.

    Parameters
    ----------
    auto_update : bool
        If True, include JS polling logic that re-fetches station data
        from ``api_endpoint`` every 30 seconds.
    api_endpoint : str
        The URL path (e.g. "/api/stations") to poll for fresh data.
        Only used when ``auto_update`` is True.
    tile_source : TileSource or None
        Basemap tiles to use. Defaults to :func:`~.tiles.resolve_tile_source`
        (OpenStreetMap unless configured otherwise).
    """
    tile_source = tile_source or resolve_tile_source()
    json_data, timestamp_str, summary = build_station_json()
    data = json.loads(json_data)

    # ── Build initial JS data arrays (from the snapshot) ────
    colours_bike = "[" + ",".join(
        f"[{d['lat']},{d['lon']},{d['radius']},"
        f"'{d['bike_colour']}',"
        f"{json.dumps(d['popup'])},{json.dumps(d['tooltip'])}]"
        for d in data["stations"]
    ) + "]"

    colours_dock = "[" + ",".join(
        f"[{d['lat']},{d['lon']},{d['radius']},"
        f"'{d['dock_colour']}',"
        f"{json.dumps(d['popup'])},{json.dumps(d['tooltip'])}]"
        for d in data["stations"]
    ) + "]"

    colours_ebike = "[" + ",".join(
        f"[{d['lat']},{d['lon']},{d['radius']},"
        f"'{d['ebike_colour']}',"
        f"{json.dumps(d['popup'])},{json.dumps(d['tooltip'])}]"
        for d in data["stations"]
    ) + "]"

    # ── Lightweight metadata for the "Nearest stations" panel ──
    # [lat, lon, station_id, name, bikes, docks, e-bikes, online]
    stations_meta = "[" + ",".join(
        f"[{d['lat']},{d['lon']},{json.dumps(d['station_id'])},"
        f"{json.dumps(d['name'])},{d['num_bikes_available']},"
        f"{d['num_docks_available']},{d['num_ebike']},"
        f"{'true' if d['online'] else 'false'}]"
        for d in data["stations"]
    ) + "]"

    # ── Build auto-update JS snippet (only when serving) ────
    auto_update_js = ""
    auto_update_html = ""
    if auto_update and api_endpoint:
        auto_update_html = """
  <div id="auto-update-indicator" style="margin-top:4px;font-size:10px;color:#999;">
    <span class="live-indicator"></span> Live — updates every 30s
  </div>"""
        auto_update_js = f"""
// ---- Auto-update: poll server for fresh data every 30s ----
var API_ENDPOINT = '{api_endpoint}';
var POLL_INTERVAL_MS = 30000;
var pollTimer = null;

function refreshFromServer() {{
    fetch(API_ENDPOINT)
        .then(function(r) {{ return r.json(); }})
        .then(function(data) {{
            updateMapData(data);
        }})
        .catch(function(err) {{
            console.warn('Auto-update fetch failed:', err);
        }});
}}

function updateMapData(data) {{
    // Update summary card
    var s = data.summary;
    document.getElementById('summary-content').innerHTML =
        'Stations: <b>' + s.total_stations + '</b><br>' +
        'Bikes: <b>' + s.total_bikes_available.toLocaleString() + '</b>' +
        ' (' + s.mechanical_bikes + 'm / ' + s.ebikes + 'e)<br>' +
        'Free docks: <b>' + s.total_docks_available.toLocaleString() + '</b><br>' +
        'Utilization: <b>' + s.utilization_pct + '%</b><br>' +
        'Empty: <span style="color:#d9534f;">' + s.empty_stations + '</span>' +
        ' / Full: <span style="color:#5cb85c;">' + s.full_stations + '</span>';

    // Update timestamp
    document.getElementById('summary-timestamp').textContent = data.timestamp;

    // Rebuild marker data arrays
    var newBikeData = data.stations.map(function(d) {{
        return [d.lat, d.lon, d.radius, d.bike_colour, d.popup, d.tooltip];
    }});
    var newDockData = data.stations.map(function(d) {{
        return [d.lat, d.lon, d.radius, d.dock_colour, d.popup, d.tooltip];
    }});
    var newEbikeData = data.stations.map(function(d) {{
        return [d.lat, d.lon, d.radius, d.ebike_colour, d.popup, d.tooltip];
    }});

    // Clear and rebuild each layer
    function rebuildLayer(layer, newData) {{
        layer.clearLayers();
        newData.forEach(function(d) {{
            var marker = L.circleMarker([d[0], d[1]], {{
                radius: d[2],
                color: d[3],
                fillColor: d[3],
                fillOpacity: 0.7,
                weight: 1,
            }}).bindPopup(d[4]).bindTooltip(d[5]);
            layer.addLayer(marker);
        }});
    }}

    rebuildLayer(bikeLayer, newBikeData);
    rebuildLayer(dockLayer, newDockData);
    rebuildLayer(ebikeLayer, newEbikeData);

    // Update the global data arrays so layer toggling picks up new colours
    bikeData = newBikeData;
    dockData = newDockData;
    ebikeData = newEbikeData;

    // Refresh the nearest-stations panel metadata (and re-rank if visible)
    stationsMeta = data.stations.map(function(d) {{
        return [d.lat, d.lon, d.station_id, d.name, d.num_bikes_available,
                d.num_docks_available, d.num_ebike, d.online];
    }});
    refreshNearby();
}}

function startAutoUpdate() {{
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(refreshFromServer, POLL_INTERVAL_MS);
}}

function stopAutoUpdate() {{
    if (pollTimer) {{
        clearInterval(pollTimer);
        pollTimer = null;
    }}
}}

// Pause polling when tab is hidden
document.addEventListener('visibilitychange', function() {{
    if (document.hidden) {{
        stopAutoUpdate();
    }} else {{
        startAutoUpdate();
    }}
}});
"""

    # ── Render the HTML template ─────────────────────────────
    template = _load_template("map.html")
    html = template.substitute(
        bike_data=colours_bike,
        dock_data=colours_dock,
        ebike_data=colours_ebike,
        stations_meta=stations_meta,
        timestamp=timestamp_str,
        total_stations=f"{summary['total_stations']:,}",
        total_bikes=f"{summary['total_bikes_available']:,}",
        mechanical_bikes=f"{summary['mechanical_bikes']:,}",
        ebikes=f"{summary['ebikes']:,}",
        total_docks=f"{summary['total_docks_available']:,}",
        utilization=summary["utilization_pct"],
        empty_stations=f"{summary['empty_stations']:,}",
        full_stations=f"{summary['full_stations']:,}",
        auto_update_html=auto_update_html,
        auto_update_js=auto_update_js,
        tile_source=json.dumps(
            {
                "url": tile_source.url,
                "attribution": tile_source.attribution,
                "maxZoom": tile_source.max_zoom,
                "subdomains": tile_source.subdomains,
            }
        ),
    )

    return html


def serve_map(
    host: str = "0.0.0.0",
    port: int = 8080,
    tunnel: bool = False,
) -> None:
    """
    Deprecated alias — :func:`bikesharetorontobot.server.serve_map`.

    Kept so existing imports (``from ...viz.map_viz import serve_map``)
    keep working.
    """
    from ..server import serve_map as _serve_map

    _serve_map(host=host, port=port, tunnel=tunnel)
