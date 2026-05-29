"""
Interactive HTML map of Bike Share Toronto stations.

Generates a standalone HTML page with three toggleable views:
- 🔍 Looking for a bike     — coloured by bike availability
- 🅿️ Looking for a dock     — coloured by free dock availability
- ⚡ Looking for an e-bike   — coloured by e-bike availability

Also includes a 📍 Find me button (bottom-right) that uses the browser's
Geolocation API to show your current position on the map with a blue dot
and accuracy circle. The map follows you as you move — tap again to stop.

When served via ``serve_map()``, the map auto-updates every 30 seconds by
polling a ``/api/stations`` JSON endpoint on the same server, so station
status refreshes without a full page reload.
"""

import json
import webbrowser
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Optional

from ..services.station_service import (
    fetch_all_stations,
    system_summary as fetch_system_summary,
    clear_cache,
)
from .._config import DATA_DIR
from .colours import bike_colour, dock_colour, ebike_colour, OFFLINE


API_ENDPOINT = "/api/stations"


def build_station_json() -> tuple[str, str, dict]:
    """
    Fetch fresh station data and return:
        - json_data (str): JSON string for the /api/stations endpoint
        - timestamp_str (str): human-readable timestamp
        - summary (dict): system summary
    """
    stations = fetch_all_stations()
    summary = fetch_system_summary()
    timestamp_str = datetime.now(ZoneInfo("America/Toronto")).strftime(
        "%Y-%m-%d %H:%M:%S %Z"
    )

    marker_data = []
    for sid, s in stations.items():
        if s.lat is None or s.lon is None:
            continue

        name = s.name or "?"
        capacity = s.capacity or 1
        bikes = s.num_bikes_available
        docks = s.num_docks_available
        mechanical = s.num_mechanical
        ebike = s.num_ebike
        disabled_bikes = s.num_bikes_disabled
        groups = ", ".join(s.groups)
        online = s.is_online
        last_str = (
            datetime.fromtimestamp(s.last_reported, tz=ZoneInfo("America/Toronto")).strftime("%H:%M %Z")
            if s.last_reported
            else "N/A"
        )

        bike_ratio = s.bike_ratio
        ebike_ratio = s.ebike_ratio
        radius = max(4, min(capacity / 2, 30))
        tooltip = f"{name} — {bikes} bikes / {docks} docks"

        popup_html = f"""
        <div style="font-family:sans-serif;font-size:13px;min-width:200px;">
            <b>{name}</b><br>
            <span style="color:#666;font-size:11px;">ID: {sid}</span>
            <hr style="margin:4px 0;">
            <table>
                <tr><td>🚲 Bikes available</td><td><b>{bikes}</b></td></tr>
                <tr><td>&nbsp;&nbsp;└ Mechanical</td><td>{mechanical}</td></tr>
                <tr><td>&nbsp;&nbsp;└ E-bike</td><td>{ebike}</td></tr>
                <tr><td>🅿️ Free docks</td><td><b>{docks}</b> / {capacity}</td></tr>
                <tr><td>⚠️ Disabled bikes</td><td>{disabled_bikes}</td></tr>
                <tr><td>📍 Groups</td><td>{groups}</td></tr>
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
            "dock_colour": dock_colour(bike_ratio) if online else OFFLINE,
            "ebike_colour": ebike_colour(ebike_ratio) if online else OFFLINE,
            "popup": popup_html,
            "tooltip": tooltip,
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
    try:
        import folium  # noqa: F401
    except ImportError:
        print("[ERROR] folium is required.  Install it: pip install folium")
        return ""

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


def _build_map_html(auto_update: bool = False, api_endpoint: str = "") -> str:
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
    """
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

    summary_data = summary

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
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Bike Share Toronto Live Map</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  body {{ margin:0; padding:0; }}
  #map {{ width:100vw; height:100vh; }}
  .legend-card {{
    position: fixed; bottom: 30px; right: 14px; z-index: 9999;
    background: white; padding: 10px 14px; border-radius: 8px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.2); font-family: sans-serif;
    font-size: 12px; line-height: 1.5; min-width: 160px;
  }}
  .summary-card {{
    position: fixed; top: 10px; left: 10px; z-index: 9999;
    background: white; padding: 12px 18px; border-radius: 8px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.2); font-family: sans-serif;
    font-size: 13px; max-width: 280px;
  }}
  .live-indicator {{
    display: inline-block; width: 8px; height: 8px;
    border-radius: 50%; background: #4caf50;
    margin-right: 4px; animation: pulse-dot 2s infinite;
  }}
  @keyframes pulse-dot {{
    0%, 100% {{ opacity: 1; }}
    50% {{ opacity: 0.3; }}
  }}
  .locate-btn {{
    position: fixed; bottom: 170px; right: 14px; z-index: 9999;
    background: white; border: 2px solid rgba(0,0,0,0.2);
    border-radius: 4px; padding: 6px 10px; cursor: pointer;
    font-family: sans-serif; font-size: 14px; box-shadow: 0 2px 6px rgba(0,0,0,0.2);
    line-height: 1.2; text-align: center; user-select: none;
  }}
  .locate-btn:hover {{ background: #f4f4f4; }}
  .locate-btn.locating {{ background: #fff8e1; border-color: #f9a825; }}
  .locate-btn.active {{ background: #e8f5e9; border-color: #4caf50; }}
  .locate-btn.following {{ background: #c8e6c9; border-color: #2e7d32; color: #1b5e20; }}
  .locate-error {{
    position: fixed; bottom: 210px; right: 14px; z-index: 9999;
    background: #fff3cd; padding: 6px 12px; border-radius: 4px;
    font-family: sans-serif; font-size: 11px; color: #856404;
    box-shadow: 0 2px 6px rgba(0,0,0,0.2); display: none; max-width: 220px;
  }}
</style>
</head>
<body>
<div id="map"></div>

<div class="summary-card">
  <b>🚲 Bike Share Toronto</b><br>
  <span id="summary-timestamp" style="font-size:11px;color:#666;">{timestamp_str}</span>
  <hr style="margin:6px 0;">
  <div id="summary-content">
    Stations: <b>{summary['total_stations']}</b><br>
    Bikes: <b>{summary['total_bikes_available']:,}</b>
      ({summary['mechanical_bikes']}m / {summary['ebikes']}e)<br>
    Free docks: <b>{summary['total_docks_available']:,}</b><br>
    Utilization: <b>{summary['utilization_pct']}%</b><br>
    Empty: <span style="color:#d9534f;">{summary['empty_stations']}</span>
           / Full: <span style="color:#5cb85c;">{summary['full_stations']}</span>
  </div>
  {auto_update_html}
</div>

<div class="legend-card" id="legend">
  <div id="legend-title"><b>🔍 Looking for a bike</b></div>
  <div id="legend-body">
    <span style="color:#5cb85c;">●</span> Plenty of bikes (&gt;60%)<br>
    <span style="color:#f0ad4e;">●</span> Some bikes (20–60%)<br>
    <span style="color:#d9534f;">●</span> Few bikes (&lt;20%)<br>
    <span style="color:#b30000;">●</span> No bikes (empty)<br>
  </div>
  <span style="color:#999;">●</span> Offline / no data<br>
  <hr style="margin:4px 0;">
  <span>◯ Size = station capacity</span>
</div>

<div class="locate-btn" id="locateBtn" title="Show my location">
  📍 Find me<br>
  <span style="font-size:10px;color:#999;" id="locateStatus">tap to locate</span>
</div>
<div class="locate-error" id="locateError"></div>

<script>
// ---- Station data ----
var bikeData = {colours_bike};
var dockData = {colours_dock};
var ebikeData = {colours_ebike};

// ---- Init map ----
var map = L.map('map', {{
    center: [43.6532, -79.3832],
    zoom: 13,
    zoomControl: true,
}});

L.tileLayer('https://{{s}}.basemaps.cartocdn.com/light_all/{{z}}/{{x}}/{{y}}{{r}}.png', {{
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OSM</a> &copy; <a href="https://carto.com/">CARTO</a>',
    subdomains: 'abcd',
    maxZoom: 19,
}}).addTo(map);

// ---- Helper: create markers ----
function createMarkers(data) {{
    var group = L.featureGroup();
    data.forEach(function(d) {{
        var lat = d[0], lon = d[1], radius = d[2], colour = d[3],
            popupHtml = d[4], tooltipText = d[5];
        var marker = L.circleMarker([lat, lon], {{
            radius: radius,
            color: colour,
            fillColor: colour,
            fillOpacity: 0.7,
            weight: 1,
        }}).bindPopup(popupHtml).bindTooltip(tooltipText);
        group.addLayer(marker);
    }});
    return group;
}}

// ---- Create layers ----
var bikeLayer = createMarkers(bikeData);
var dockLayer = createMarkers(dockData);
var ebikeLayer = createMarkers(ebikeData);

// ---- Layer control (base layers = radio buttons) ----
var baseLayers = {{
    "🔍 Looking for a bike": bikeLayer,
    "🅿️ Looking for a dock": dockLayer,
    "⚡ Looking for an e-bike": ebikeLayer,
}};

L.control.layers(baseLayers, null, {{ collapsed: false }}).addTo(map);

// Start with bike view
bikeLayer.addTo(map);

// ---- Dynamic legend ----
function updateLegend(name) {{
    var title = document.getElementById('legend-title');
    var body = document.getElementById('legend-body');
    if (name && name.indexOf('dock') > -1) {{
        title.innerHTML = '<b>🅿️ Looking for a dock</b>';
        body.innerHTML =
            '<span style="color:#5cb85c;">●</span> Plenty of free docks (&gt;60%)<br>' +
            '<span style="color:#f0ad4e;">●</span> Some docks (20–60%)<br>' +
            '<span style="color:#d9534f;">●</span> Few docks left (&lt;20%)<br>' +
            '<span style="color:#b30000;">●</span> No free docks (full)<br>';
    }} else if (name && name.indexOf('e-bike') > -1) {{
        title.innerHTML = '<b>⚡ Looking for an e-bike</b>';
        body.innerHTML =
            '<span style="color:#5cb85c;">●</span> Plenty of e-bikes (&gt;20% of capacity)<br>' +
            '<span style="color:#f0ad4e;">●</span> Some e-bikes (5–20%)<br>' +
            '<span style="color:#d9534f;">●</span> Few e-bikes (&lt;5%)<br>' +
            '<span style="color:#b30000;">●</span> No e-bikes<br>';
    }} else {{
        title.innerHTML = '<b>🔍 Looking for a bike</b>';
        body.innerHTML =
            '<span style="color:#5cb85c;">●</span> Plenty of bikes (&gt;60%)<br>' +
            '<span style="color:#f0ad4e;">●</span> Some bikes (20–60%)<br>' +
            '<span style="color:#d9534f;">●</span> Few bikes (&lt;20%)<br>' +
            '<span style="color:#b30000;">●</span> No bikes (empty)<br>';
    }}
}}

// Track current view for auto-update consistency
var currentView = 'bike';

map.on('baselayerchange', function(e) {{
    updateLegend(e.name);
    if (e.name && e.name.indexOf('dock') > -1) {{
        currentView = 'dock';
    }} else if (e.name && e.name.indexOf('e-bike') > -1) {{
        currentView = 'ebike';
    }} else {{
        currentView = 'bike';
    }}
}});

// ---- Scale ----
L.control.scale({{ position: 'bottomleft', metric: true, imperial: true }}).addTo(map);

// ---- Geolocation (My Location) ----
var userMarker = null;
var userAccuracy = null;
var watchId = null;
var isFollowing = false;
var locateBtn = document.getElementById('locateBtn');
var locateStatus = document.getElementById('locateStatus');
var locateError = document.getElementById('locateError');

// Custom blue dot icon (like Google/Apple Maps)
var userIcon = L.divIcon({{
    className: '',
    html: '<div style="width:24px;height:24px;background:#4285f4;border:3px solid white;border-radius:50%;box-shadow:0 1px 4px rgba(0,0,0,0.3);"></div>',
    iconSize: [24, 24],
    iconAnchor: [12, 12],
}});

function showLocateError(msg) {{
    locateError.textContent = msg;
    locateError.style.display = 'block';
    setTimeout(function() {{ locateError.style.display = 'none'; }}, 6000);
}}

function onLocationFound(e) {{
    var latlng = e.latlng;
    var accuracy = e.accuracy || 0;

    // Remove old accuracy circle
    if (userAccuracy) map.removeLayer(userAccuracy);

    // Draw accuracy circle
    userAccuracy = L.circle(latlng, {{
        radius: accuracy,
        color: '#4285f4',
        fillColor: '#4285f4',
        fillOpacity: 0.08,
        weight: 1,
        opacity: 0.2,
    }}).addTo(map);

    // Create or move the blue dot
    if (!userMarker) {{
        userMarker = L.marker(latlng, {{ icon: userIcon, zIndexOffset: 10000 }})
            .addTo(map)
            .bindPopup('<b>📍 You are here</b>' + (accuracy ? '<br>Accuracy: ±' + Math.round(accuracy) + 'm' : ''));
    }} else {{
        userMarker.setLatLng(latlng);
    }}

    locateBtn.classList.remove('locating');
    if (isFollowing) {{
        locateBtn.classList.add('following');
        locateStatus.textContent = '📍 following…';
        map.setView(latlng, map.getZoom());
    }} else {{
        locateBtn.classList.add('active');
        locateStatus.textContent = '📍 located';
        map.setView(latlng, 15);
        isFollowing = true;
        locateBtn.classList.add('following');
        locateStatus.textContent = '📍 following…';
    }}
}}

function onLocationError(e) {{
    locateBtn.classList.remove('locating');
    var msg = e.message || 'Unknown error';
    if (e.code === 1) msg = 'Location access denied. Check browser/device permissions.';
    else if (e.code === 2) msg = 'Position unavailable. Try going outside or enabling GPS.';
    else if (e.code === 3) msg = 'Location request timed out. Try again.';
    showLocateError(msg);
    console.warn('Geolocation error:', e.code, e.message);
}}

function startWatching() {{
    locateBtn.classList.add('locating');
    locateStatus.textContent = '⏳ locating…';
    isFollowing = false;

    if (!navigator.geolocation) {{
        showLocateError('Geolocation is not supported by your browser.');
        locateBtn.classList.remove('locating');
        return;
    }}

    // One-shot to get position fast, then switch to watch
    navigator.geolocation.getCurrentPosition(function(pos) {{
        onLocationFound({{
            latlng: L.latLng(pos.coords.latitude, pos.coords.longitude),
            accuracy: pos.coords.accuracy,
        }});
    }}, function(err) {{
        // If one-shot fails, try watch which may work better
    }}, {{
        enableHighAccuracy: true,
        timeout: 10000,
        maximumAge: 0,
    }});

    // Watch for continuous updates
    if (watchId !== null) {{
        navigator.geolocation.clearWatch(watchId);
    }}
    watchId = navigator.geolocation.watchPosition(function(pos) {{
        onLocationFound({{
            latlng: L.latLng(pos.coords.latitude, pos.coords.longitude),
            accuracy: pos.coords.accuracy,
        }});
    }}, onLocationError, {{
        enableHighAccuracy: true,
        timeout: 15000,
        maximumAge: 5000,
    }});
}}

function stopWatching() {{
    if (watchId !== null) {{
        navigator.geolocation.clearWatch(watchId);
        watchId = null;
    }}
    if (userMarker) {{
        map.removeLayer(userMarker);
        userMarker = null;
    }}
    if (userAccuracy) {{
        map.removeLayer(userAccuracy);
        userAccuracy = null;
    }}
    isFollowing = false;
    locateBtn.classList.remove('active', 'following', 'locating');
    locateStatus.textContent = 'tap to locate';
}}

locateBtn.addEventListener('click', function() {{
    if (isFollowing || watchId !== null) {{
        stopWatching();
    }} else {{
        startWatching();
    }}
}});

// ---- Auto-update (polling) ----
{auto_update_js}

// Start polling on page load if enabled
if (typeof startAutoUpdate === 'function') {{
    startAutoUpdate();
}}
</script>
</body>
</html>"""

    return html


def serve_map(
    host: str = "0.0.0.0",
    port: int = 8080,
    tunnel: bool = False,
) -> None:
    """
    Generate the live map and serve it via a lightweight HTTP server
    so you can access it from your phone.

    Parameters
    ----------
    host : str
        Address to bind to. Use "0.0.0.0" to allow connections from any
        device on your local network (default).
    port : int
        Port to listen on (default 8080).
    tunnel : bool
        If True, create a public Ngrok URL so you can access the map
        from anywhere (e.g. your phone on cellular data).
    """
    try:
        import folium  # noqa: F401
    except ImportError:
        print("[ERROR] folium is required.  Install it: pip install folium")
        return

    print("[INFO] Fetching live station data ...")
    html = _build_map_html(auto_update=True, api_endpoint=API_ENDPOINT)

    # ── Save a copy to data/ too ──────────────────────────
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved_path = DATA_DIR / f"bikeshare_map_{ts}.html"
    saved_path.write_text(html, encoding="utf-8")
    print(f"[INFO] Map snapshot saved → {saved_path}")

    # ── Start HTTP server ─────────────────────────────────
    from http.server import HTTPServer, BaseHTTPRequestHandler

    class MapHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == API_ENDPOINT:
                # ── JSON endpoint for auto-update polling ──
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                json_data, _, _ = build_station_json()
                self.wfile.write(json_data.encode("utf-8"))
            else:
                # ── Serve the HTML page ──
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                self.wfile.write(html.encode("utf-8"))

        def log_message(self, format, *args):
            print(f"[HTTP] {self.address_string()} - {format % args}")

    server = HTTPServer((host, port), MapHandler)

    # Determine the local IP to show the user
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.settimeout(0.1)
        s.connect(("10.254.254.254", 1))
        local_ip = s.getsockname()[0]
    except Exception:
        local_ip = "127.0.0.1"
    finally:
        s.close()

    # ── Optional Ngrok tunnel ─────────────────────────────
    public_url = None
    if tunnel:
        try:
            from pyngrok import ngrok
            public_url = ngrok.connect(port, "http")
            print(f"[INFO] Ngrok tunnel opened → {public_url}")
        except ImportError:
            print("[WARN] pyngrok not installed. Run: pip install pyngrok")
            print("[WARN] Falling back to local-only serving.")
        except Exception as e:
            print(f"[WARN] Ngrok failed: {e}")
            print("[WARN] Falling back to local-only serving.")

    print()
    print("=" * 60)
    print("  🚲 Bike Share Toronto — Live Map Server")
    print("=" * 60)
    print(f"  Local:    http://127.0.0.1:{port}")
    print(f"  Network:  http://{local_ip}:{port}")
    print(f"  API:      http://127.0.0.1:{port}{API_ENDPOINT} (auto-update feed)")
    if public_url:
        print(f"  🌐 Public:  {public_url}")
        print()
        print("  Open the Public URL on your phone (anywhere —")
        print("  works over cellular/LTE/5G) to see the live map")
        print("  while you're out biking!")
    else:
        print()
        print("  Open the Network URL on your phone (same Wi-Fi)")
        print("  to see the live station map while you're out biking!")
        print()
        print("  For access from anywhere, re-run with:")
        print(f"    python3 -m bikesharetorontobot map serve --tunnel")
    print()
    print("  Press Ctrl+C to stop the server.")
    print("=" * 60)
    print()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Server stopped.")
        server.server_close()
        if tunnel and public_url:
            try:
                from pyngrok import ngrok
                ngrok.kill()
            except Exception:
                pass


