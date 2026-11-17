"""Tests for the HTTP layer and GBFS client (no network access)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from bikesharetorontobot.api import _http
from bikesharetorontobot.api.gbfs import (
    fetch_station_information,
    fetch_station_status,
)


def _response(payload) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return resp


class TestSession:
    """Tests for the shared requests session configuration."""

    def test_retries_are_configured(self) -> None:
        session = _http.build_session()
        adapter = session.get_adapter("https://example.com")
        assert adapter.max_retries.total == 3
        assert 429 in adapter.max_retries.status_forcelist
        assert 503 in adapter.max_retries.status_forcelist

    def test_user_agent(self) -> None:
        session = _http.build_session()
        assert session.headers["User-Agent"].startswith("bikesharetorontobot/")


class TestFetchStationInformation:
    """Tests for fetch_station_information."""

    def test_returns_station_list(self) -> None:
        session = MagicMock()
        session.get.return_value = _response(
            {"data": {"stations": [{"station_id": "7000"}]}}
        )
        with patch("bikesharetorontobot.api.gbfs.session", session):
            stations = fetch_station_information()

        assert stations == [{"station_id": "7000"}]
        args, kwargs = session.get.call_args
        assert args[0].endswith("/station_information")
        assert kwargs["timeout"] == 15

    def test_http_error_propagates(self) -> None:
        session = MagicMock()
        resp = _response({})
        resp.raise_for_status.side_effect = requests.HTTPError("boom")
        session.get.return_value = resp
        with patch("bikesharetorontobot.api.gbfs.session", session):
            with pytest.raises(requests.HTTPError):
                fetch_station_information()

    def test_missing_key_raises(self) -> None:
        session = MagicMock()
        session.get.return_value = _response({"data": {}})
        with patch("bikesharetorontobot.api.gbfs.session", session):
            with pytest.raises(KeyError):
                fetch_station_information()


class TestFetchStationStatus:
    """Tests for fetch_station_status."""

    def test_returns_status_list(self) -> None:
        session = MagicMock()
        session.get.return_value = _response(
            {"data": {"stations": [{"station_id": "7000", "is_renting": 1}]}}
        )
        with patch("bikesharetorontobot.api.gbfs.session", session):
            stations = fetch_station_status()

        assert stations[0]["is_renting"] == 1
        args, _ = session.get.call_args
        assert args[0].endswith("/station_status")
