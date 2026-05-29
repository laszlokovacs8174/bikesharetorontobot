"""
CLI for the interactive station map.

Usage
-----
    python3 -m bikesharetorontobot map                    # generate & open
    python3 -m bikesharetorontobot map --no-browser
    python3 -m bikesharetorontobot map -o ~/Desktop/map.html
    python3 -m bikesharetorontobot map serve              # live HTTP server
    python3 -m bikesharetorontobot map serve --port 9090
    python3 -m bikesharetorontobot map serve --host 0.0.0.0 --port 8080
"""


def run(args: list[str]) -> None:
    """Parse and execute the map subcommand."""
    import argparse
    from ..viz.map_viz import generate_station_map, serve_map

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

    # Subcommands
    subparsers = parser.add_subparsers(dest="subcommand")

    serve_parser = subparsers.add_parser(
        "serve",
        help="Serve the live map via HTTP (accessible from your phone)",
    )
    serve_parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host to bind to (default: 0.0.0.0 — all interfaces)",
    )
    serve_parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port to listen on (default: 8080)",
    )
    serve_parser.add_argument(
        "--tunnel",
        action="store_true",
        help="Create a public Ngrok URL so you can access the map from anywhere "
             "(your phone on cellular — requires 'pip install pyngrok')",
    )

    parsed = parser.parse_args(args)

    if parsed.subcommand == "serve":
        serve_map(host=parsed.host, port=parsed.port, tunnel=parsed.tunnel)
    else:
        generate_station_map(
            output_path=parsed.output,
            open_in_browser=not parsed.no_browser,
        )
