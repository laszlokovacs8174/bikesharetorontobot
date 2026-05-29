# -*- coding: utf-8 -*-
"""
Bike Share Toronto Map Visualisation.

Generates an interactive HTML map of all Bike Share Toronto stations
with live availability data superimposed on a map of Toronto.
Toggle between two views:
  - 🔍 Looking for a bike  — coloured by bike availability
  - 🅿️ Looking for a dock   — coloured by dock (free space) availability

Requires folium: pip install folium

CLI usage
---------
    python3 map_viz.py                  # open in browser
    python3 map_viz.py --no-browser     # save only
    python3 map_viz.py -o ~/map.html    # custom path
"""

import json
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from stations import fetch_all_stations, system_summary


# ---------------------------------------------------------------------------
#  Colour helpers
# ---------------------------------------------------------------------------

def _bike_colour(ratio: float) -> str:
    """Colour for 'looking for a bike' — high bikes/capacity is good (green)."""
    if ratio >= 0.60:
        return "#5cb85c"
    if ratio >= 0.20:
        return "#f0ad4e"
    return "#d9534f"


def _dock_colour(ratio: float) -> str:
    """Colour for 'looking for a dock' — low bikes/capacity = lots of free docks."""
    free = 1.0 - ratio
    if free >= 0.60:
        return "#5cb85c"
    if free >= 0.20:
        return "#f0ad4e"
    return "#d9534f"


OFFLINE = "#999999"


# ---------------------------------------------------------------------------
#  Map generation
# ---------------------------------------------------------------------------

def generate_station_map(
    output_path: Optional[str] = None,
    open_in_browser: bool = True,
) -> str:
    """
    Generate an interactive HTML map with a bike-view / dock-view toggle.

    Two mutually exclusive base layers (radio buttons):

    * **Looking for a bike**  — stations coloured by bike availability
      (green = plenty of bikes, red = empty).
    * **Looking for a dock**   — coloured by free dock availability
      (green = plenty of free docks, red = full).
    """
    try:
        import folium
    except ImportError:
        print("[ERROR] folium is required.  Install it: pip install folium")
        return ""

    print("[INFO] Fetching live station data ...")
    stations = fetch_all_stations()
    summary = system_summary()
    timestamp_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    # ── Build all marker data first ───────────────────────────────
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
            datetime.fromtimestamp(last_ts, tz=timezone.utc).strftime("%H:%M UTC")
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
        tooltip = f"{name} — {bikes} bikes / {docks} docks"

        marker_data.append(
            {
                "lat": lat,
                "lon": lon,
                "radius": radius,
                "online": online,
                "bike_ratio": bike_ratio,
                "popup": popup_html,
                "tooltip": tooltip,
            }
        )

    print(f"[INFO] Preparing {len(marker_data)} stations ...")

    # ── Build the map manually with two base layers ───────────────
    # We'll create the raw HTML/JS ourselves for full control over
    # the layer control.

    colours_bike = "[" + ",".join(
        f"[{d['lat']},{d['lon']},{d['radius']},"
        f"'{_bike_colour(d['bike_ratio']) if d['online'] else OFFLINE}',"
        f"{json.dumps(d['popup'])},{json.dumps(d['tooltip'])}]"
        for d in marker_data
    ) + "]"

    colours_dock = "[" + ",".join(
        f"[{d['lat']},{d['lon']},{d['radius']},"
        f"'{_dock_colour(d['bike_ratio']) if d['online'] else OFFLINE}',"
        f"{json.dumps(d['popup'])},{json.dumps(d['tooltip'])}]"
        for d in marker_data
    ) + "]"

    # Build the complete HTML with embedded JS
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
    <span style="color:#d9534f;">●</span> Few or no bikes (&lt;20%)<br>
  </div>
  <span style="color:#999;">●</span> Offline / no data<br>
  <hr style="margin:4px 0;">
  <span>◯ Size = station capacity</span>
</div>

<script>
// ---- Station data ----
var bikeData = {colours_bike};
var dockData = {colours_dock};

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
        var lat = d[0], lon = d[1], radius = d[2], colour = d[3], popupHtml = d[4], tooltipText = d[5];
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

// ---- Layer control (base layers = radio buttons) ----
var baseLayers = {{
    "🔍 Looking for a bike": bikeLayer,
    "🅿️ Looking for a dock": dockLayer,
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
            '<span style="color:#d9534f;">●</span> Few docks left (&lt;20%)<br>';
    }} else {{
        title.innerHTML = '<b>🔍 Looking for a bike</b>';
        body.innerHTML =
            '<span style="color:#5cb85c;">●</span> Plenty of bikes (&gt;60%)<br>' +
            '<span style="color:#f0ad4e;">●</span> Some bikes (20–60%)<br>' +
            '<span style="color:#d9534f;">●</span> Few or no bikes (&lt;20%)<br>';
    }}
}}

// Listen for baselayerchange events
map.on('baselayerchange', function(e) {{
    updateLegend(e.name);
}});

// ---- Scale ----
L.control.scale({{ position: 'bottomleft', metric: true, imperial: true }}).addTo(map);
</script>
</body>
</html>"""

    # ── Save ──────────────────────────────────────────────────────
    if output_path is None:
        data_dir = Path(__file__).parent / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = str(data_dir / f"bikeshare_map_{ts}.html")

    Path(output_path).write_text(html, encoding="utf-8")
    print(f"[INFO] Map saved → {output_path}")
    print(f"[INFO] {len(marker_data)} stations plotted")

    if open_in_browser:
        print("[INFO] Opening in browser ...")
        webbrowser.open(f"file://{Path(output_path).resolve()}")

    return output_path


# ---------------------------- CLI ----------------------------

def main():
    """CLI entry point for the map visualisation tool."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate an interactive Bike Share Toronto station map"
    )
    parser.add_argument(
        "-o", "--output",
        default=None,
        help="Output HTML file path (default: data/bikeshare_map_TIMESTAMP.html)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the map in the browser automatically",
    )
    args = parser.parse_args()

    generate_station_map(
        output_path=args.output,
        open_in_browser=not args.no_browser,
    )


if __name__ == "__main__":
    main()
