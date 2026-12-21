"""
Command-line interface — a single argparse tree for every subcommand.

Entry points
------------
``python -m bikesharetorontobot [command]`` and the ``bikesharetorontobot``
console script both call :func:`main`.
"""

from __future__ import annotations

import argparse
from typing import Optional, Sequence

import requests

from .. import __version__
from ..services.trip_service import UnsupportedDatasetError


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="bikesharetorontobot",
        description="Monitor, analyse and visualise Bike Share Toronto data.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(
        dest="command", metavar="{stations,ridership,capacity,map}"
    )

    # Imported here so ``--help`` stays fast and free of side effects.
    from . import capacity_cli, map_cli, ridership_cli, stations_cli

    stations_cli.add_parser(subparsers)
    ridership_cli.add_parser(subparsers)
    capacity_cli.add_parser(subparsers)
    map_cli.add_parser(subparsers)

    parser.set_defaults(func=None)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """
    Parse arguments and dispatch.

    With no arguments the full report is printed (the original behaviour).
    Returns a process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.func is None:
        from .report import run as run_report

        func = run_report
    else:
        func = args.func

    try:
        return func(args)
    except UnsupportedDatasetError as exc:
        # Must come before ValueError: it is a subclass.
        print(f"[ERROR] {exc}")
        return 2
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return 2
    except requests.RequestException as exc:
        print(f"[ERROR] Could not reach the data source: {exc}")
        return 2
    except KeyboardInterrupt:
        print("\n[INFO] Interrupted.")
        return 130
