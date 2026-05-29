#!/usr/bin/env python3
"""
Entry point for ``python3 -m bikesharetorontobot``.

Dispatches to subcommands::

    python3 -m bikesharetorontobot           # default: full report
    python3 -m bikesharetorontobot stations  # live station data CLI
    python3 -m bikesharetorontobot ridership # historical ridership CLI
    python3 -m bikesharetorontobot map       # interactive map generator
"""

import sys


def main() -> None:
    """Parse top-level command and dispatch."""
    if len(sys.argv) < 2:
        # No subcommand → run the full report (original main.py behaviour)
        from .cli.report import run as report
        report()
        return

    command = sys.argv[1]
    rest = sys.argv[2:]

    if command == "stations":
        from .cli.stations_cli import run
        run(rest)
    elif command == "ridership":
        from .cli.ridership_cli import run
        run(rest)
    elif command == "map":
        from .cli.map_cli import run
        run(rest)
    else:
        print(
            f"Unknown command: {command}\n"
            f"Available: stations, ridership, map\n"
            f"  (run without arguments for the full report)"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
