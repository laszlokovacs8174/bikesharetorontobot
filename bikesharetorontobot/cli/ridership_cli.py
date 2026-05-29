"""
CLI for historical ridership data.

Usage
-----
    python3 -m bikesharetorontobot ridership download 2025
    python3 -m bikesharetorontobot ridership summary 2025
    python3 -m bikesharetorontobot ridership summary 2025 --sample 5000
"""

from ..api.ridership import download_ridership_data
from ..services.trip_service import load_ridership, ridership_summary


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

