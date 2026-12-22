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
status refreshes without a full page reload. With ``map --live`` the page
instead polls the public GBFS feeds directly from the browser, so a static
page (e.g. on GitHub Pages) stays live without any server.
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

from .._config import DATA_DIR, STATION_INFO_URL, STATION_STATUS_URL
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
    live: bool = False,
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
    live : bool
        If True, the page polls the public GBFS feeds directly from the browser
        every 30 seconds (no server required — suits static hosting such as
        GitHub Pages). ``map serve`` has its own live feed.

    Returns
    -------
    str
        Path to the saved HTML file (empty string on error).
    """
    print("[INFO] Fetching live station data ...")
    html = _build_map_html(auto_update=False, gbfs_live=live)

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


# ── Live-update JavaScript (shared by ``map serve`` and ``map --live``) ──
#
# Both live modes rebuild the map from a payload shaped like
# :func:`build_station_json`. ``_LIVE_CORE_JS`` (summary card, marker rebuild,
# 30-second timer, tab-visibility pause) is shared; only the fetcher differs:
#
# * ``map serve`` polls the local ``/api/stations`` endpoint.
# * ``map --live`` polls the public GBFS feeds straight from the browser, so a
#   static page (e.g. GitHub Pages) stays live without a server. The GBFS API
#   sends ``Access-Control-Allow-Origin: *``, so the cross-origin fetch works.

_GBFS_FETCHER_JS = """\
// ---- Auto-update: poll the public GBFS feeds directly from the browser ----
// Works on static hosting (no server): the GBFS API allows cross-origin
// requests (Access-Control-Allow-Origin: *).
var GBFS_INFO_URL = __GBFS_INFO_URL__;
var GBFS_STATUS_URL = __GBFS_STATUS_URL__;
var POLL_INTERVAL_MS = 30000;
var pollTimer = null;

function escapeHtml(value) {
    return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#x27;');
}

// Colour thresholds mirror bikesharetorontobot/viz/colours.py.
function bikeColour(ratio) {
    if (ratio >= 0.60) return '#5cb85c';
    if (ratio >= 0.20) return '#f0ad4e';
    if (ratio > 0) return '#d9534f';
    return '#b30000';
}

function dockColour(ratio) {
    if (ratio >= 0.60) return '#5cb85c';
    if (ratio >= 0.20) return '#f0ad4e';
    if (ratio > 0) return '#d9534f';
    return '#b30000';
}

function ebikeColour(ratio) {
    if (ratio >= 0.20) return '#5cb85c';
    if (ratio >= 0.05) return '#f0ad4e';
    if (ratio > 0) return '#d9534f';
    return '#b30000';
}

function torontoParts(date) {
    var parts = new Intl.DateTimeFormat('en-US', {
        timeZone: 'America/Toronto',
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', second: '2-digit',
        hourCycle: 'h23', timeZoneName: 'short',
    }).formatToParts(date);
    var out = {};
    parts.forEach(function(p) { out[p.type] = p.value; });
    return out;
}

function torontoTimestamp() {
    try {
        var p = torontoParts(new Date());
        return p.year + '-' + p.month + '-' + p.day + ' ' +
            p.hour + ':' + p.minute + ':' + p.second + ' ' + p.timeZoneName;
    } catch (e) {
        return new Date().toISOString();
    }
}

function torontoClock(epochSeconds) {
    try {
        var p = torontoParts(new Date(epochSeconds * 1000));
        return p.hour + ':' + p.minute + ' ' + p.timeZoneName;
    } catch (e) {
        return 'N/A';
    }
}

// Merge GBFS station_information + station_status into the same payload shape
// build_station_json() produces on the Python side.
function buildPayloadFromGbfs(infoJson, statusJson) {
    var infoStations = (infoJson && infoJson.data && infoJson.data.stations) || [];
    var statusStations = (statusJson && statusJson.data && statusJson.data.stations) || [];
    var statusById = {};
    statusStations.forEach(function(row) {
        if (row && row.station_id) statusById[String(row.station_id)] = row;
    });

    var stations = [];
    var totals = {
        stations: 0, capacity: 0, bikes: 0, docks: 0,
        mechanical: 0, ebike: 0, empty: 0, full: 0,
    };

    infoStations.forEach(function(info) {
        var sid = info && info.station_id ? String(info.station_id) : '';
        if (!sid) return;

        var st = statusById[sid] || {};
        var types = st.num_bikes_available_types || {};
        var capacity = info.capacity || 0;
        var bikes = st.num_bikes_available || 0;
        var docks = st.num_docks_available || 0;
        var mechanical = types.mechanical || 0;
        var ebike = types.ebike || 0;
        var online = !!(st.is_installed && st.is_renting);
        var bikeRatio = capacity > 0 ? bikes / capacity : 0;
        var dockRatio = capacity > 0 ? docks / capacity : 0;
        var ebikeRatio = capacity > 0 ? ebike / capacity : 0;

        totals.stations += 1;
        totals.capacity += capacity;
        totals.bikes += bikes;
        totals.docks += docks;
        totals.mechanical += mechanical;
        totals.ebike += ebike;
        if (online) {
            if (bikes === 0) totals.empty += 1;
            if (docks === 0) totals.full += 1;
        }

        if (info.lat === null || info.lat === undefined ||
            info.lon === null || info.lon === undefined) {
            return;
        }

        var name = info.name || '?';
        var groups = (info.groups || []).join(', ');
        var radius = Math.max(4, Math.min(capacity / 2, 30));
        var dockLine = capacity
            ? '<b>' + docks + '</b> / ' + capacity
            : '<b>' + docks + '</b>';
        var popup =
            '<div style="font-family:sans-serif;font-size:13px;min-width:200px;">' +
            '<b>' + escapeHtml(name) + '</b><br>' +
            '<span style="color:#666;font-size:11px;">ID: ' + escapeHtml(sid) + '</span>' +
            '<hr style="margin:4px 0;">' +
            '<table>' +
            '<tr><td>🚲 Bikes available</td><td><b>' + bikes + '</b></td></tr>' +
            '<tr><td>&nbsp;&nbsp;└ Mechanical</td><td>' + mechanical + '</td></tr>' +
            '<tr><td>&nbsp;&nbsp;└ E-bike</td><td>' + ebike + '</td></tr>' +
            '<tr><td>🅿️ Free docks</td><td>' + dockLine + '</td></tr>' +
            '<tr><td>⚠️ Disabled bikes</td><td>' + (st.num_bikes_disabled || 0) + '</td></tr>' +
            '<tr><td>📍 Groups</td><td>' + (groups ? escapeHtml(groups) : '&mdash;') + '</td></tr>' +
            '<tr><td>🕐 Last updated</td><td>' +
                (st.last_reported ? torontoClock(st.last_reported) : 'N/A') + '</td></tr>' +
            '</table>' +
            '</div>';

        stations.push({
            lat: info.lat,
            lon: info.lon,
            radius: radius,
            online: online,
            bike_ratio: bikeRatio,
            ebike_ratio: ebikeRatio,
            bike_colour: online ? bikeColour(bikeRatio) : '#999999',
            dock_colour: online ? dockColour(dockRatio) : '#999999',
            ebike_colour: online ? ebikeColour(ebikeRatio) : '#999999',
            popup: popup,
            tooltip: escapeHtml(name + ' — ' + bikes + ' bikes / ' + docks + ' docks'),
            station_id: sid,
            name: name,
            num_bikes_available: bikes,
            num_docks_available: docks,
            num_ebike: ebike,
        });
    });

    return {
        timestamp: torontoTimestamp(),
        stations: stations,
        summary: {
            total_stations: totals.stations,
            total_bikes_available: totals.bikes,
            mechanical_bikes: totals.mechanical,
            ebikes: totals.ebike,
            total_docks_available: totals.docks,
            utilization_pct: totals.capacity
                ? Math.round(totals.bikes / totals.capacity * 1000) / 10
                : 0,
            empty_stations: totals.empty,
            full_stations: totals.full,
        },
    };
}

function refreshFromGbfs() {
    Promise.all([fetch(GBFS_INFO_URL), fetch(GBFS_STATUS_URL)])
        .then(function(responses) {
            if (!responses[0].ok || !responses[1].ok) {
                throw new Error('GBFS HTTP ' + responses[0].status + '/' +
                    responses[1].status);
            }
            return Promise.all([responses[0].json(), responses[1].json()]);
        })
        .then(function(payloads) {
            var data = buildPayloadFromGbfs(payloads[0], payloads[1]);
            if (data.stations.length === 0) {
                console.warn('Live GBFS feed returned no stations; keeping current data.');
                return;
            }
            updateMapData(data);
        })
        .catch(function(err) {
            console.warn('Live GBFS fetch failed:', err);
        });
}

"""

_LIVE_INDICATOR_HTML = """
  <div id="auto-update-indicator" style="margin-top:4px;font-size:10px;color:#999;">
    <span class="live-indicator"></span> Live — updates every 30s
  </div>"""

_SERVER_FETCHER_JS = """\
// ---- Auto-update: poll server for fresh data every 30s ----
var API_ENDPOINT = __API_ENDPOINT__;
var POLL_INTERVAL_MS = 30000;
var pollTimer = null;

function refreshFromServer() {
    fetch(API_ENDPOINT)
        .then(function(r) { return r.json(); })
        .then(function(data) {
            updateMapData(data);
        })
        .catch(function(err) {
            console.warn('Auto-update fetch failed:', err);
        });
}

"""

_LIVE_CORE_JS = """\
function updateMapData(data) {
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
    var newBikeData = data.stations.map(function(d) {
        return [d.lat, d.lon, d.radius, d.bike_colour, d.popup, d.tooltip];
    });
    var newDockData = data.stations.map(function(d) {
        return [d.lat, d.lon, d.radius, d.dock_colour, d.popup, d.tooltip];
    });
    var newEbikeData = data.stations.map(function(d) {
        return [d.lat, d.lon, d.radius, d.ebike_colour, d.popup, d.tooltip];
    });

    // Clear and rebuild each layer
    function rebuildLayer(layer, newData) {
        layer.clearLayers();
        newData.forEach(function(d) {
            var marker = L.circleMarker([d[0], d[1]], {
                radius: d[2],
                color: d[3],
                fillColor: d[3],
                fillOpacity: 0.7,
                weight: 1,
            }).bindPopup(d[4]).bindTooltip(d[5]);
            layer.addLayer(marker);
        });
    }

    rebuildLayer(bikeLayer, newBikeData);
    rebuildLayer(dockLayer, newDockData);
    rebuildLayer(ebikeLayer, newEbikeData);

    // Update the global data arrays so layer toggling picks up new colours
    bikeData = newBikeData;
    dockData = newDockData;
    ebikeData = newEbikeData;

    // Refresh the nearest-stations panel metadata (and re-rank if visible)
    stationsMeta = data.stations.map(function(d) {
        return [d.lat, d.lon, d.station_id, d.name, d.num_bikes_available,
                d.num_docks_available, d.num_ebike, d.online];
    });
    refreshNearby();
}

function startAutoUpdate() {
    if (pollTimer) clearInterval(pollTimer);
    // Refresh right away so the embedded snapshot is replaced as soon as the
    // page loads (or the tab becomes visible again), not 30s later.
    __FETCH_FN__();
    pollTimer = setInterval(__FETCH_FN__, POLL_INTERVAL_MS);
}

function stopAutoUpdate() {
    if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
    }
}

// Pause polling when tab is hidden
document.addEventListener('visibilitychange', function() {
    if (document.hidden) {
        stopAutoUpdate();
    } else {
        startAutoUpdate();
    }
});
"""


def _build_map_html(
    auto_update: bool = False,
    api_endpoint: str = "",
    tile_source: Optional[TileSource] = None,
    gbfs_live: bool = False,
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
    gbfs_live : bool
        If True, include JS polling logic that fetches the public GBFS feeds
        (``station_information`` + ``station_status``) directly from the
        browser every 30 seconds, so a static page (e.g. GitHub Pages) stays
        live without a server. The GBFS API sends
        ``Access-Control-Allow-Origin: *``, allowing the cross-origin fetch.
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

    # ── Build live-update JS (server feed or direct GBFS polling) ──
    auto_update_js = ""
    auto_update_html = ""
    if gbfs_live or (auto_update and api_endpoint):
        auto_update_html = _LIVE_INDICATOR_HTML
        if gbfs_live:
            fetcher_js = (
                _GBFS_FETCHER_JS
                .replace("__GBFS_INFO_URL__", json.dumps(STATION_INFO_URL))
                .replace("__GBFS_STATUS_URL__", json.dumps(STATION_STATUS_URL))
            )
            fetch_fn = "refreshFromGbfs"
        else:
            fetcher_js = _SERVER_FETCHER_JS.replace(
                "__API_ENDPOINT__", json.dumps(api_endpoint)
            )
            fetch_fn = "refreshFromServer"
        auto_update_js = fetcher_js + _LIVE_CORE_JS.replace("__FETCH_FN__", fetch_fn)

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
