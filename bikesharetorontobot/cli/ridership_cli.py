"""
CLI for historical ridership data.

Usage
-----
    python3 -m bikesharetorontobot ridership download 2025
    python3 -m bikesharetorontobot ridership summary 2025
    python3 -m bikesharetorontobot ridership summary 2025 --sample 5000
    python3 -m bikesharetorontobot ridership viz
    python3 -m bikesharetorontobot ridership viz --years 2022 2023 2024
    python3 -m bikesharetorontobot ridership viz --sample 10000
"""

from __future__ import annotations

import argparse

from ..api.ridership import download_ridership_data
from ..services.trip_service import load_ridership, ridership_summary


def add_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    """Register the ``ridership`` command."""
    parser = subparsers.add_parser(
        "ridership", help="Historical ridership data and charts"
    )
    commands = parser.add_subparsers(dest="ridership_command", required=True)

    download = commands.add_parser("download", help="Download data for a given year")
    download.add_argument("year", type=int, help="Year to download (2014–2026)")

    summary = commands.add_parser("summary", help="Show a quick summary for a year")
    summary.add_argument("year", type=int, help="Year to summarise")
    summary.add_argument(
        "--sample",
        type=int,
        default=None,
        help="Cap the number of trips, spread across the year's files",
    )

    viz = commands.add_parser(
        "viz",
        help="Generate interactive ridership charts by year",
        description=(
            "Generate an interactive HTML page with ridership charts across years"
        ),
    )
    viz.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=None,
        help="Years to include (e.g. 2022 2023 2024). Defaults to all years.",
    )
    viz.add_argument(
        "--sample",
        type=int,
        default=5000,
        help="Number of trips to sample per year, spread across the year's "
        "monthly/quarterly files (default: 5000, use 0 to read every row)",
    )
    viz.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output HTML file path (default: data/ridership_charts_TIMESTAMP.html)",
    )
    viz.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the charts in the browser automatically",
    )

    parser.set_defaults(func=run)
    return parser


def run(args: argparse.Namespace) -> int:
    """Execute the ridership subcommand."""
    if args.ridership_command == "download":
        path = download_ridership_data(args.year)
        if path:
            print(f"Downloaded -> {path}")
            return 0
        print("Download failed.")
        return 1

    if args.ridership_command == "summary":
        rows = load_ridership(args.year, max_rows=args.sample)
        summary = ridership_summary(rows)
        print(f"\n--- {args.year} Ridership Summary ---")
        for key, value in summary.items():
            print(f"  {key}: {value}")
        return 0

    from ..viz.ridership_viz import generate_ridership_charts

    sample = args.sample if args.sample else None
    generate_ridership_charts(
        years=args.years,
        sample_size=sample,
        output_path=args.output,
        open_in_browser=not args.no_browser,
    )
    return 0
