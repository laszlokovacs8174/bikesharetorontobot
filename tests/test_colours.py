"""Tests for bikesharetorontobot.viz.colours."""

from __future__ import annotations

from bikesharetorontobot.viz.colours import (
    NONE,
    OFFLINE,
    bike_colour,
    capacity_colour,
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
    """Tests for the dock_colour function (input is the free-dock ratio)."""

    def test_plenty_of_free_docks(self) -> None:
        """>= 0.60 free docks should return green."""
        for ratio in (0.60, 0.75, 1.0):
            assert dock_colour(ratio) == "#5cb85c", f"Failed for ratio={ratio}"

    def test_some_free_docks(self) -> None:
        """0.20 <= free docks < 0.60 should return orange."""
        for ratio in (0.20, 0.50, 0.59):
            assert dock_colour(ratio) == "#f0ad4e", f"Failed for ratio={ratio}"

    def test_few_free_docks(self) -> None:
        """0 < free docks < 0.20 should return red."""
        for ratio in (0.01, 0.10, 0.19):
            assert dock_colour(ratio) == "#d9534f", f"Failed for ratio={ratio}"

    def test_no_free_docks(self) -> None:
        """A full station (0 free docks) should return NONE."""
        assert dock_colour(0.0) == NONE

    def test_eighty_percent_free_docks_is_green(self) -> None:
        """Regression: ``1.0 - 0.80`` is 0.1999…, which used to render red."""
        assert dock_colour(0.80) == "#5cb85c"

    def test_twenty_percent_boundary_is_orange(self) -> None:
        """Exactly 20% free docks is 'some docks', not 'few' (old code: red)."""
        assert dock_colour(0.20) == "#f0ad4e"

    def test_negative_ratio(self) -> None:
        """A negative ratio is treated as 'no docks'."""
        assert dock_colour(-0.1) == NONE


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


class TestCapacityColour:
    """Tests for the capacity-need score palette."""

    def test_critical(self) -> None:
        for score in (80.0, 95.0, 100.0):
            assert capacity_colour(score) == "#b30000"

    def test_high(self) -> None:
        for score in (60.0, 79.9):
            assert capacity_colour(score) == "#d9534f"

    def test_medium(self) -> None:
        for score in (40.0, 59.9):
            assert capacity_colour(score) == "#f0ad4e"

    def test_low(self) -> None:
        for score in (20.0, 39.9):
            assert capacity_colour(score) == "#b8a600"

    def test_minimal(self) -> None:
        for score in (0.0, 19.9):
            assert capacity_colour(score) == "#5cb85c"
