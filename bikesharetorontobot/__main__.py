#!/usr/bin/env python3
"""
Entry point for ``python3 -m bikesharetorontobot``.

Dispatches to subcommands::

    python3 -m bikesharetorontobot           # default: full report
    python3 -m bikesharetorontobot stations  # live station data CLI
    python3 -m bikesharetorontobot ridership # historical ridership CLI
    python3 -m bikesharetorontobot map       # interactive map generator

The ``bikesharetorontobot`` console script calls the same :func:`main`.
"""

import sys

from .cli import main as _main


def main(argv=None) -> int:
    """Run the CLI and return a process exit code."""
    return _main(argv)


if __name__ == "__main__":
    sys.exit(main())
