"""Tests for the ``python -m`` entry point."""

from __future__ import annotations

from bikesharetorontobot import __main__ as entry


def test_main_delegates_and_returns_code(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(entry, "_main", lambda argv=None: calls.append(argv) or 7)
    assert entry.main(["stations"]) == 7
    assert calls == [["stations"]]


def test_main_defaults_to_none(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(entry, "_main", lambda argv=None: calls.append(argv) or 0)
    assert entry.main() == 0
    assert calls == [None]
