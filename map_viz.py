# -*- coding: utf-8 -*-
"""
Bike Share Toronto Map Visualisation.

Generates an interactive HTML map of all Bike Share Toronto stations
with live availability data superimposed on a map of Toronto.

Requires folium: pip install folium

CLI usage
---------
    python3 map_viz.py                  # open in browser
    python3 map_viz.py --no-browser     # save only
    python3 map_viz.py -o ~/map.html    # custom path
"""

import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from stations import fetch_all_stations, system_summary


def generate_station_map(
    output_path: Optional[str] = None,
    open_in_browser: bool = True,
) -> str:
    """
    Generate an interactive HTML map of all Bike Share Toronto stations.

    Each station is shown as a circle marker coloured by utilisation:
      - 🟢 Green  – plenty of bikes   (> 60% bikes available)
      - 🟡 Amber  – moderate           (20–60%)
      - 🔴 Red    – nearly empty       (< 20%)
      - ⚪ Grey   – no data / offline

    Parameters
    ----------
    output_path : str or None
        File path for the output HTML.  Defaults to
        ``data/bikeshare_map_{timestamp}.html``.
    open_in_browser : bool
        If True, open the map in the default web browser.

    Returns
    -------
    str
        Path to the generated HTML file.
    """
    try:
        import folium
    except ImportError:
        print("[ERROR] folium is required.  Install it: pip install folium")
        return ""

    print("[INFO] Fetching live station data ...")
    stations = fetch_all_stations()

    # Compute system summary for the overlay text
    summary = system_summary()
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    # Determine map centre (roughly downtown Toronto)
    centre_lat = 43.6532
    centre_lon = -79.3832

    # Create the map
    m = folium.Map(
        location=[centre_lat, centre_lon],
        zoom_start=13,
        tiles="cartodbpositron",  # clean light tiles
        control_scale=True,
    )

    # ── System-level summary tile ──────────────────────────────────
    summary_html = f"""
    <div style="
        position: fixed; top: 10px; left: 10px; z-index: 9999;
        background: white; padding: 12px 18px; border-radius: 8px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.2); font-family: sans-serif;
        font-size: 13px; max-width: 280px;
    ">
        <b>🚲 Bike Share Toronto</b><br>
        <span style="font-size: 11px; color: #666;">{timestamp}</span><br>
        <hr style="margin: 6px 0;">
        Stations: <b>{summary['total_stations']}</b><br>
        Bikes:    <b>{summary['total_bikes_available']:,}</b>
                  ({summary['mechanical_bikes']}m / {summary['ebikes']}e)<br>
        Free docks: <b>{summary['total_docks_available']:,}</b><br>
        Utilization: <b>{summary['utilization_pct']}%</b><br>
        Empty: <span style="color:#d9534f;">{summary['empty_stations']}</span>
               / Full: <span style="color:#5cb85c;">{summary['full_stations']}</span>
    </div>
    """
    m.get_root().html.add_child(folium.Element(summary_html))

    # ── Legend ──────────────────────────────────────────────────────
    legend_html = """
    <div style="
        position: fixed; bottom: 30px; right: 10px; z-index: 9999;
        background: white; padding: 10px 14px; border-radius: 8px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.2); font-family: sans-serif;
        font-size: 12px;
    ">
        <b>Legend</b><br>
        <span style="color:#5cb85c;">●</span> Plenty of bikes (&gt;60%)<br>
        <span style="color:#f0ad4e;">●</span> Moderate (20–60%)<br>
        <span style="color:#d9534f;">●</span> Nearly empty (&lt;20%)<br>
        <span style="color:#999;">●</span> Offline / no data<br>
        <hr style="margin: 4px 0;">
        <span>◯ Size = capacity</span>
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))

    # ── Station markers ────────────────────────────────────────────
    added = 0
    skipped = 0

    for sid, s in stations.items():
        lat = s.get("lat")
        lon = s.get("lon")
        if lat is None or lon is None:
            skipped += 1
            continue

        name = s.get("name", "?")
        capacity = s.get("capacity", 0) or 1
        bikes = s.get("num_bikes_available", 0)
        docks = s.get("num_docks_available", 0)
        mechanical = s.get("num_mechanical", 0)
        ebike = s.get("num_ebike", 0)
        disabled_bikes = s.get("num_bikes_disabled", 0)
        is_installed = s.get("is_installed", False)
        is_renting = s.get("is_renting", False)
        groups = ", ".join(s.get("groups", []))
        last_reported = s.get("last_reported", 0)
        if last_reported:
            last_str = datetime.fromtimestamp(last_reported, tz=timezone.utc).strftime(
                "%H:%M:%S UTC"
            )
        else:
            last_str = "N/A"

        # Determine colour based on bike availability ratio
        if not is_installed or not is_renting:
            colour = "#999999"  # grey – offline
        elif capacity == 0:
            colour = "#999999"
        else:
            ratio = bikes / capacity
            if ratio >= 0.60:
                colour = "#5cb85c"  # green
            elif ratio >= 0.20:
                colour = "#f0ad4e"  # amber
            else:
                colour = "#d9534f"  # red

        # Popup HTML
        popup_html = f"""
        <div style="font-family: sans-serif; font-size: 13px; min-width: 200px;">
            <b>{name}</b><br>
            <span style="color:#666; font-size: 11px;">ID: {sid}</span>
            <hr style="margin: 4px 0;">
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

        # Radius proportional to station capacity (clamped)
        radius = max(4, min(capacity / 2, 30))

        folium.CircleMarker(
            location=[lat, lon],
            radius=radius,
            color=colour,
            fill=True,
            fill_color=colour,
            fill_opacity=0.7,
            weight=1,
            popup=folium.Popup(popup_html, max_width=300),
            tooltip=f"{name} — {bikes} bikes / {docks} docks",
        ).add_to(m)

        added += 1

    # ── Save ──────────────────────────────────────────────────────
    if output_path is None:
        data_dir = Path(__file__).parent / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = str(data_dir / f"bikeshare_map_{ts}.html")

    m.save(output_path)
    print(f"[INFO] Map saved → {output_path}")
    print(f"[INFO] {added} stations plotted, {skipped} skipped (no coordinates)")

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
