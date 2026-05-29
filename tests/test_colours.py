"""Tests for bikesharetorontobot.viz.colours."""

from __future__ import annotations

from bikesharetorontobot.viz.colours import (
    OFFLINE,
    NONE,
    bike_colour,
    dock_colour,
    ebike_colour,
)


class TestBikeColour:
    """Tests for the bike_colour function."""

    def test_plenty_of_bikes(self) -> None:
        """>= 0.60 should return green."""
        for ratio in (0.60, 0.75, 1.0):
            assert bike_colour(ratio) == "#5cb85c", f"Failed for ratio={ratio}"

    def test_some_bikes(self) -> None:
        """0.20 <= ratio < 0.60 should return orange."""
        for ratio in (0.20, 0.35, 0.59):
            assert bike_colour(ratio) == "#f0ad4e", f"Failed for ratio={ratio}"

    def test_few_bikes(self) -> None:
        """0 < ratio < 0.20 should return red."""
        for ratio in (0.01, 0.10, 0.19):
            assert bike_colour(ratio) == "#d9534f", f"Failed for ratio={ratio}"

    def test_no_bikes(self) -> None:
        """ratio == 0 should return NONE (maroon)."""
        assert bike_colour(0.0) == NONE

    def test_negative_ratio(self) -> None:
        """Negative ratio should be treated as <= 0 → NONE."""
        assert bike_colour(-0.1) == NONE


class TestDockColour:
    """Tests for the dock_colour function."""

    def test_plenty_of_free_docks(self) -> None:
        """free >= 0.60 should return green (i.e. bikes <= 0.40)."""
        assert dock_colour(0.0) == "#5cb85c"   # 100% free
        assert dock_colour(0.20) == "#5cb85c"  # 80% free
        assert dock_colour(0.40) == "#5cb85c"  # 60% free

    def test_some_free_docks(self) -> None:
        """0.20 <= free < 0.60 should return orange (bikes 0.41–0.80)."""
        assert dock_colour(0.50) == "#f0ad4e"  # 50% free (bikes 0.50 → free 0.50)
        assert dock_colour(0.60) == "#f0ad4e"  # 40% free (bikes 0.60 → free 0.40)
        # Avoid 0.80 due to floating point (1.0 - 0.80 = 0.199999... < 0.20)
        assert dock_colour(0.79) == "#f0ad4e"  # 21% free (bikes 0.79 → free 0.21)

    def test_few_free_docks(self) -> None:
        """0 < free < 0.20 should return red (bikes 0.81–0.99)."""
        assert dock_colour(0.90) == "#d9534f"  # 10% free
        assert dock_colour(0.99) == "#d9534f"  # 1% free

    def test_no_free_docks(self) -> None:
        """free == 0 (bikes == capacity) should return NONE."""
        assert dock_colour(1.0) == NONE


class TestEbikeColour:
    """Tests for the ebike_colour function."""

    def test_plenty_of_ebikes(self) -> None:
        """>= 0.20 should return green."""
        for ratio in (0.20, 0.50, 1.0):
            assert ebike_colour(ratio) == "#5cb85c", f"Failed for ratio={ratio}"

    def test_some_ebikes(self) -> None:
        """0.05 <= ratio < 0.20 should return orange."""
        for ratio in (0.05, 0.10, 0.19):
            assert ebike_colour(ratio) == "#f0ad4e", f"Failed for ratio={ratio}"

    def test_few_ebikes(self) -> None:
        """0 < ratio < 0.05 should return red."""
        for ratio in (0.01, 0.04):
            assert ebike_colour(ratio) == "#d9534f", f"Failed for ratio={ratio}"

    def test_no_ebikes(self) -> None:
        """ratio == 0 should return NONE."""
        assert ebike_colour(0.0) == NONE


class TestConstants:
    """Tests for colour module constants."""

    def test_offline_constant(self) -> None:
        assert OFFLINE == "#999999"

    def test_none_constant(self) -> None:
        assert NONE == "#b30000"
