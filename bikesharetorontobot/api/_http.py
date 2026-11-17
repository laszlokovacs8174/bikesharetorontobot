"""Shared HTTP session (retries + User-Agent) for external data sources."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def _user_agent() -> str:
    try:
        pkg_version = version("bikesharetorontobot")
    except PackageNotFoundError:  # running from a source checkout
        pkg_version = "dev"
    return f"bikesharetorontobot/{pkg_version}"


def build_session() -> requests.Session:
    """Return a requests session with retries/backoff and a User-Agent."""
    session = requests.Session()
    retries = Retry(
        total=3,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": _user_agent()})
    return session


# Module-level session — patch ``bikesharetorontobot.api.gbfs.session`` in tests.
session = build_session()
