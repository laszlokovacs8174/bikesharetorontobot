#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bike Share Toronto Live Station Data (GBFS) - legacy wrapper.

This file is kept for backward compatibility.
All logic has been migrated to ``bikesharetorontobot/``.

Canonical usage::

    python3 -m bikesharetorontobot stations system
    python3 -m bikesharetorontobot stations search "Union Station"
    python3 -m bikesharetorontobot stations station 7033
Data source: https://open.toronto.ca/dataset/bike-share-toronto/
"""

import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")

from bikesharetorontobot.cli.stations_cli import run

# Re-export key functions for backward-compatible imports
from bikesharetorontobot.models.station import (
    fetch_all_stations,
    system_summary,
    find_station,
    pretty_print_station,
)

if __name__ == "__main__":
    run(sys.argv[1:])
