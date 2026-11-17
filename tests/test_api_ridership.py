"""Tests for the ridership downloader (no network access)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from bikesharetorontobot.api import ridership
from bikesharetorontobot.api.ridership import (
    download_ridership_data,
    list_available_years,
)


def _response(content: bytes = b"zip-bytes") -> MagicMock:
    resp = MagicMock()
    resp.content = content
    resp.raise_for_status.return_value = None
    return resp


class TestListAvailableYears:
    """Tests for list_available_years."""

    def test_returns_sorted_years(self) -> None:
        years = list_available_years()
        assert years == sorted(years)
        assert years[0] == 2014
        assert years[-1] == 2026


class TestDownload:
    """Tests for download_ridership_data."""

    def test_writes_file_to_dest_dir(self, tmp_path) -> None:
        session = MagicMock()
        session.get.return_value = _response(b"zip-bytes")
        with patch.object(ridership, "session", session):
            path = download_ridership_data(2025, dest_dir=tmp_path)

        assert path == tmp_path / "bikeshare-ridership-2025.zip"
        assert path.read_bytes() == b"zip-bytes"
        args, kwargs = session.get.call_args
        assert args[0].endswith("bikeshare-ridership-2025.zip")
        assert kwargs["timeout"] == 120

    def test_unknown_year_returns_none(self, tmp_path) -> None:
        assert download_ridership_data(1999, dest_dir=tmp_path) is None

    def test_download_error_propagates(self, tmp_path) -> None:
        session = MagicMock()
        resp = _response()
        resp.raise_for_status.side_effect = requests.HTTPError("nope")
        session.get.return_value = resp
        with patch.object(ridership, "session", session):
            with pytest.raises(requests.HTTPError):
                download_ridership_data(2025, dest_dir=tmp_path)
