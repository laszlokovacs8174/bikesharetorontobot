"""
Colour helpers for the station map.

Determines marker colours based on bike/dock availability ratios.
"""

OFFLINE = "#999999"

# New constant for "none/empty" — distinct from the "few" red
NONE = "#b30000"  # dark red / maroon


def bike_colour(ratio: float) -> str:
    """
    Colour for 'looking for a bike' — high bikes/capacity is good (green).

    Parameters
    ----------
    ratio : float
        ``num_bikes_available / capacity``

    Returns
    -------
    str
        Hex colour string.
    """
    if ratio >= 0.60:
        return "#5cb85c"
    if ratio >= 0.20:
        return "#f0ad4e"
    if ratio > 0:
        return "#d9534f"
    return NONE


def dock_colour(dock_ratio: float) -> str:
    """
    Colour for 'looking for a dock' — high free-dock ratio is good (green).

    Parameters
    ----------
    dock_ratio : float
        ``num_docks_available / capacity`` (see ``Station.dock_ratio``).

    Returns
    -------
    str
        Hex colour string.
    """
    if dock_ratio >= 0.60:
        return "#5cb85c"
    if dock_ratio >= 0.20:
        return "#f0ad4e"
    if dock_ratio > 0:
        return "#d9534f"
    return NONE


def ebike_colour(ratio: float) -> str:
    """
    Colour for 'looking for an e-bike' — high e-bike ratio is good (green).

    Parameters
    ----------
    ratio : float
        ``num_ebike / capacity``

    Returns
    -------
    str
        Hex colour string.
    """
    if ratio >= 0.20:
        return "#5cb85c"
    if ratio >= 0.05:
        return "#f0ad4e"
    if ratio > 0:
        return "#d9534f"
    return NONE


# Capacity-need score bands (0–100): high need is red, low need is green.
CAPACITY_BANDS: tuple[tuple[float, str], ...] = (
    (80.0, "#b30000"),
    (60.0, "#d9534f"),
    (40.0, "#f0ad4e"),
    (20.0, "#b8a600"),
)


def capacity_colour(score: float) -> str:
    """
    Colour for a capacity-need score (0–100).

    Higher scores mean the station is more constrained by its dock count, so
    the palette runs from green (minimal need) to dark red (critical).
    """
    for threshold, colour in CAPACITY_BANDS:
        if score >= threshold:
            return colour
    return "#5cb85c"
