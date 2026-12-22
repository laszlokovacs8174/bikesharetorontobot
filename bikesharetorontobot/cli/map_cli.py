"""
CLI for the interactive station map.

Usage
-----
    python3 -m bikesharetorontobot map                    # generate & open
    python3 -m bikesharetorontobot map --no-browser
    python3 -m bikesharetorontobot map -o ~/Desktop/map.html
    python3 -m bikesharetorontobot map --live -o map.html # browser-side GBFS polling
    python3 -m bikesharetorontobot map serve              # live HTTP server
    python3 -m bikesharetorontobot map serve --port 9090
    python3 -m bikesharetorontobot map serve --host 0.0.0.0 --port 8080
    python3 -m bikesharetorontobot map serve --tunnel --domain my-map.ngrok-free.app
"""

from __future__ import annotations

import argparse


def _output_options() -> argparse.ArgumentParser:
    """Options shared by ``map`` and ``map serve`` (ignored when serving)."""
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output HTML file path (default: data/bikeshare_map_TIMESTAMP.html)",
    )
    parent.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the map in the browser automatically",
    )
    return parent


def add_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    """Register the ``map`` command."""
    parser = subparsers.add_parser(
        "map",
        help="Interactive live station map",
        parents=[_output_options()],
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Poll the public GBFS feed directly from the browser every 30s — "
        "works on static hosting (e.g. GitHub Pages) without a server",
    )
    commands = parser.add_subparsers(dest="map_command")

    serve = commands.add_parser(
        "serve",
        help="Serve the live map via HTTP (accessible from your phone)",
        parents=[_output_options()],
    )
    serve.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host to bind to (default: 0.0.0.0 — all interfaces)",
    )
    serve.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port to listen on (default: 8080)",
    )
    serve.add_argument(
        "--tunnel",
        action="store_true",
        help="Create a public Ngrok URL so you can access the map from anywhere "
        "(your phone on cellular — requires 'pip install \"bikesharetorontobot[tunnel]\"')",
    )
    serve.add_argument(
        "--domain",
        default=None,
        help="Stable ngrok domain for the public URL, e.g. my-map.ngrok-free.app "
        "(claim it in your ngrok dashboard first; only used with --tunnel)",
    )
    serve.set_defaults(func=run)

    parser.set_defaults(func=run)
    return parser


def run(args: argparse.Namespace) -> int:
    """Execute the map subcommand."""
    if getattr(args, "map_command", None) == "serve":
        from ..server import serve_map

        serve_map(
            host=args.host,
            port=args.port,
            tunnel=args.tunnel,
            domain=args.domain,
        )
        return 0

    from ..viz.map_viz import generate_station_map

    generate_station_map(
        output_path=args.output,
        open_in_browser=not args.no_browser,
        live=args.live,
    )
    return 0
