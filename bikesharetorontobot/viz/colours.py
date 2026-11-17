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
