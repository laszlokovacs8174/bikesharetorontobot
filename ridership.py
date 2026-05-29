#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bike Share Toronto Ridership Data — legacy wrapper.

This file is kept for backward compatibility.
All logic has been migrated to ``bikesharetorontobot/``.

Canonical usage::

    python3 -m bikesharetorontobot ridership download 2025
    python3 -m bikesharetorontobot ridership summary 2025
"""

import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")

from bikesharetorontobot.cli.ridership_cli import run

# Re-export key functions for backward-compatible imports
from bikesharetorontobot.api.ridership import (
    list_available_years,
    download_ridership_data,
)
from bikesharetorontobot.models.trip import (
    load_ridership,
    ridership_summary,
)
if __name__ == "__main__":
    run(sys.argv[1:])
