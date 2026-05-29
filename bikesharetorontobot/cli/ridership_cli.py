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

from ..api.ridership import download_ridership_data
from ..services.trip_service import load_ridership, ridership_summary
from ..api.ridership import list_available_years


def run(args: list[str]) -> None:
    """Parse and execute the ridership subcommand."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Bike Share Toronto Ridership Data Tool"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    dl = sub.add_parser("download", help="Download data for a given year")
    dl.add_argument("year", type=int, help="Year to download (2014–2026)")

    sm = sub.add_parser("summary", help="Show a quick summary for a year")
    sm.add_argument("year", type=int, help="Year to summarise")
    sm.add_argument(
        "--sample",
        type=int,
        default=None,
        help="Only load first N rows for a quick peek",
    )

    # ── "viz" subcommand — interactive ridership charts ─────
    vz = sub.add_parser(
        "viz",
        help="Generate interactive ridership charts by year",
        description="Generate an interactive HTML page with ridership charts across years",
    )
    vz.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=None,
        help="Years to include (e.g. 2022 2023 2024). Defaults to all available years.",
    )
    vz.add_argument(
        "--sample",
        type=int,
        default=5000,
        help="Number of trips to sample per year (default: 5000, use 0 for all)",
    )
    vz.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output HTML file path (default: data/ridership_charts_TIMESTAMP.html)",
    )
    vz.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the charts in the browser automatically",
    )

    parsed = parser.parse_args(args)

    if parsed.command == "download":
        path = download_ridership_data(parsed.year)
        if path:
            print(f"Downloaded -> {path}")
        else:
            print("Download failed.")

    elif parsed.command == "summary":
        rows = load_ridership(parsed.year, max_rows=parsed.sample)
        summary = ridership_summary(rows)
        print(f"\n--- {parsed.year} Ridership Summary ---")
        for k, v in summary.items():
            print(f"  {k}: {v}")

    elif parsed.command == "viz":
        from ..viz.ridership_viz import generate_ridership_charts

        years = parsed.years
        sample = parsed.sample if parsed.sample else None
        generate_ridership_charts(
            years=years,
            sample_size=sample,
            output_path=parsed.output,
            open_in_browser=not parsed.no_browser,
        )
