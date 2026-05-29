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


def dock_colour(ratio: float) -> str:
    """
    Colour for 'looking for a dock' — low bikes/capacity = lots of free docks.

    Parameters
    ----------
    ratio : float
        ``num_bikes_available / capacity``

    Returns
    -------
    str
        Hex colour string.
    """
    free = 1.0 - ratio
    if free >= 0.60:
        return "#5cb85c"
    if free >= 0.20:
        return "#f0ad4e"
    if free > 0:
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
