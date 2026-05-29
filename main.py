#!/usr/bin/env python3
"""
Bike Share Toronto Bot
~~~~~~~~~~~~~~~~~~~~~~
A bot for monitoring and analysing Bike Share Toronto ridership data.

Data source: https://open.toronto.ca/dataset/bike-share-toronto-ridership-data/
"""

from ridership import (
    download_ridership_data,
    list_available_years,
    load_ridership,
    ridership_summary,
)


def main():
    print("=" * 50)
    print("  Bike Share Toronto Bot")
    print("=" * 50)

    years = list_available_years()
    print(f"\nAvailable years: {years[0]}–{years[-1]}")

    # Quick summary for the most recent year
    latest = years[-1]
    print(f"\nLoading a sample of {latest} data ...")
    rows = load_ridership(latest, max_rows=5000)
    summary = ridership_summary(rows)

    print(f"\n--- {latest} Ridership (sample of {len(rows):,} trips) ---")
    for k, v in summary.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
