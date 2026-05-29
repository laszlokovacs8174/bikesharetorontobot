"""
Interactive HTML map of Bike Share Toronto stations.

Generates a standalone HTML page with three toggleable views:
- 🔍 Looking for a bike     — coloured by bike availability
- 🅿️ Looking for a dock     — coloured by free dock availability
- ⚡ Looking for an e-bike   — coloured by e-bike availability
"""

import json
import webbrowser
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Optional

from ..models.station import fetch_all_stations
from ..models.station import system_summary as fetch_system_summary
from ..config import DATA_DIR
from .colours import bike_colour, dock_colour, ebike_colour, OFFLINE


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
    html, summary, timestamp_str = _build_map_html()

    # ── Save ──────────────────────────────────────────────
    if output_path is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = str(DATA_DIR / f"bikeshare_map_{ts}.html")

    Path(output_path).write_text(html, encoding="utf-8")
    print(f"[INFO] Map saved → {output_path}")
    print(f"[INFO] {summary['total_stations']} stations plotted")

    if open_in_browser:
        print("[INFO] Opening in browser ...")
        webbrowser.open(f"file://{Path(output_path).resolve()}")

    return output_path


def _build_map_html() -> tuple[str, dict, str]:
    """
    Build and return (html_str, summary_dict, timestamp_str).
    Separated so both generate_station_map() and serve_map()
    can reuse the same rendering logic.
    """
    stations = fetch_all_stations()
    summary = fetch_system_summary()
    timestamp_str = datetime.now(ZoneInfo("America/Toronto")).strftime(
        "%Y-%m-%d %H:%M:%S %Z"
    )

    # ── Build marker data ────────────────────────────────────
    marker_data = []
    for sid, s in stations.items():
        lat = s.get("lat")
        lon = s.get("lon")
        if lat is None or lon is None:
            continue

        name = s.get("name", "?")
        capacity = s.get("capacity", 0) or 1
        bikes = s.get("num_bikes_available", 0)
        docks = s.get("num_docks_available", 0)
        mechanical = s.get("num_mechanical", 0)
        ebike = s.get("num_ebike", 0)
        disabled_bikes = s.get("num_bikes_disabled", 0)
        groups = ", ".join(s.get("groups", []))
        online = bool(s.get("is_installed")) and bool(s.get("is_renting"))
        last_ts = s.get("last_reported", 0)
        last_str = (
            datetime.fromtimestamp(last_ts, tz=ZoneInfo("America/Toronto")).strftime(
                "%H:%M %Z"
            )
            if last_ts
            else "N/A"
        )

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
        """

        radius = max(4, min(capacity / 2, 30))
        bike_ratio = bikes / capacity if capacity > 0 else 0
        ebike_ratio = ebike / capacity if capacity > 0 else 0
        tooltip = f"{name} — {bikes} bikes / {docks} docks"

        marker_data.append(
            {
                "lat": lat,
                "lon": lon,
                "radius": radius,
                "online": online,
                "bike_ratio": bike_ratio,
                "ebike_ratio": ebike_ratio,
                "popup": popup_html,
                "tooltip": tooltip,
            }
        )

    print(f"[INFO] Preparing {len(marker_data)} stations ...")

    # ── Build data arrays for JS ─────────────────────────────
    colours_bike = "[" + ",".join(
        f"[{d['lat']},{d['lon']},{d['radius']},"
        f"'{bike_colour(d['bike_ratio']) if d['online'] else OFFLINE}',"
        f"{json.dumps(d['popup'])},{json.dumps(d['tooltip'])}]"
        for d in marker_data
    ) + "]"

    colours_dock = "[" + ",".join(
        f"[{d['lat']},{d['lon']},{d['radius']},"
        f"'{dock_colour(d['bike_ratio']) if d['online'] else OFFLINE}',"
        f"{json.dumps(d['popup'])},{json.dumps(d['tooltip'])}]"
        for d in marker_data
    ) + "]"

    colours_ebike = "[" + ",".join(
        f"[{d['lat']},{d['lon']},{d['radius']},"
        f"'{ebike_colour(d['ebike_ratio']) if d['online'] else OFFLINE}',"
        f"{json.dumps(d['popup'])},{json.dumps(d['tooltip'])}]"
        for d in marker_data
    ) + "]"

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
</style>
</head>
<body>
<div id="map"></div>

<div class="summary-card">
  <b>🚲 Bike Share Toronto</b><br>
  <span style="font-size:11px;color:#666;">{timestamp_str}</span>
  <hr style="margin:6px 0;">
  Stations: <b>{summary['total_stations']}</b><br>
  Bikes: <b>{summary['total_bikes_available']:,}</b>
    ({summary['mechanical_bikes']}m / {summary['ebikes']}e)<br>
  Free docks: <b>{summary['total_docks_available']:,}</b><br>
  Utilization: <b>{summary['utilization_pct']}%</b><br>
  Empty: <span style="color:#d9534f;">{summary['empty_stations']}</span>
         / Full: <span style="color:#5cb85c;">{summary['full_stations']}</span>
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

map.on('baselayerchange', function(e) {{
    updateLegend(e.name);
}});

// ---- Scale ----
L.control.scale({{ position: 'bottomleft', metric: true, imperial: true }}).addTo(map);
</script>
</body>
</html>"""

    return html, summary, timestamp_str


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
    html, summary, timestamp_str = _build_map_html()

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


