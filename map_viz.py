#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bike Share Toronto Map Visualisation — legacy wrapper.

This file is kept for backward compatibility.
All logic has been migrated to ``bikesharetorontobot/``.

Canonical usage::

    python3 -m bikesharetorontobot map
    python3 -m bikesharetorontobot map --no-browser
    python3 -m bikesharetorontobot map -o ~/Desktop/todays_map.html
"""

import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0] if "/" in __file__ else ".")

from bikesharetorontobot.cli.map_cli import run
if __name__ == "__main__":
    run(sys.argv[1:])
