"""
CLI for the interactive station map.

Usage
-----
    python3 -m bikesharetorontobot map
    python3 -m bikesharetorontobot map --no-browser
    python3 -m bikesharetorontobot map -o ~/Desktop/todays_map.html
"""


def run(args: list[str]) -> None:
    """Parse and execute the map subcommand."""
    import argparse
    from ..viz.map_viz import generate_station_map

    parser = argparse.ArgumentParser(
        description="Generate an interactive Bike Share Toronto station map"
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output HTML file path (default: data/bikeshare_map_TIMESTAMP.html)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the map in the browser automatically",
    )
    parsed = parser.parse_args(args)

    generate_station_map(
        output_path=parsed.output,
        open_in_browser=not parsed.no_browser,
    )
