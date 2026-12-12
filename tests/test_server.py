"""Tests for the live map HTTP server (no external network)."""

from __future__ import annotations

import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from bikesharetorontobot.server import make_server

HTML = "<!DOCTYPE html><html><body><div id=\"map\"></div></body></html>"
PAYLOAD = json.dumps(
    {
        "timestamp": "2026-11-17 12:00:00 EST",
        "stations": [],
        "summary": {"total_stations": 0},
    }
)


@pytest.fixture
def server():
    httpd = make_server("127.0.0.1", 0, HTML, lambda: PAYLOAD)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _get(port: int, path: str):
    with urllib.request.urlopen(
        f"http://127.0.0.1:{port}{path}", timeout=5
    ) as response:
        return (
            response.status,
            response.headers["Content-Type"],
            response.read().decode("utf-8"),
        )


class TestServer:
    def test_is_threaded(self, server) -> None:
        assert isinstance(server, ThreadingHTTPServer)

    def test_serves_html(self, server) -> None:
        status, content_type, body = _get(server.server_address[1], "/")
        assert status == 200
        assert content_type.startswith("text/html")
        assert 'id="map"' in body

    def test_serves_json_feed(self, server) -> None:
        status, content_type, body = _get(server.server_address[1], "/api/stations")
        assert status == 200
        assert content_type.startswith("application/json")
        assert json.loads(body)["summary"]["total_stations"] == 0

    def test_query_string_returns_json(self, server) -> None:
        _, content_type, _ = _get(server.server_address[1], "/api/stations?cache=no")
        assert content_type.startswith("application/json")

    def test_json_payload_is_cached(self) -> None:
        calls = []

        def provider() -> str:
            calls.append(1)
            return PAYLOAD

        httpd = make_server("127.0.0.1", 0, HTML, provider)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            port = httpd.server_address[1]
            _get(port, "/api/stations")
            _get(port, "/api/stations")
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)

        assert len(calls) == 1


class TestPayloadCache:
    def test_cache_expires(self) -> None:
        from bikesharetorontobot.server import _PayloadCache

        calls = []
        cache = _PayloadCache(lambda: calls.append(1) or "payload", ttl_seconds=0)

        assert cache.get() == "payload"
        assert cache.get() == "payload"
        assert len(calls) == 2


class TestServeMap:
    def test_serves_and_saves_snapshot(self, tmp_path, monkeypatch, capsys) -> None:
        import bikesharetorontobot.server as server

        class FakeServer:
            server_address = ("127.0.0.1", 8080)

            def __init__(self) -> None:
                self.closed = False

            def serve_forever(self) -> None:
                raise KeyboardInterrupt

            def server_close(self) -> None:
                self.closed = True

        fake = FakeServer()
        monkeypatch.setattr(server, "DATA_DIR", tmp_path)
        monkeypatch.setattr(server, "_build_map_html", lambda **kwargs: "<html></html>")
        monkeypatch.setattr(
            server,
            "build_station_json",
            lambda silent=False: (PAYLOAD, "now", {}),
        )
        monkeypatch.setattr(server, "make_server", lambda *args, **kwargs: fake)
        monkeypatch.setattr(server, "_local_ip", lambda: "192.168.1.5")

        server.serve_map(port=9999)

        assert fake.closed is True
        out = capsys.readouterr().out
        assert "http://127.0.0.1:8080" in out
        assert "192.168.1.5:8080" in out
        assert "Server stopped" in out
        assert list(tmp_path.glob("bikeshare_map_*.html"))

    def test_tunnel_passes_domain_to_ngrok(self, tmp_path, monkeypatch) -> None:
        import sys
        import types

        import bikesharetorontobot.server as server

        class FakeServer:
            server_address = ("127.0.0.1", 8080)

            def serve_forever(self) -> None:
                raise KeyboardInterrupt

            def server_close(self) -> None:
                pass

        calls = []
        fake_ngrok = types.ModuleType("pyngrok.ngrok")
        fake_ngrok.connect = lambda addr, proto, **options: (  # type: ignore[attr-defined]
            calls.append((addr, proto, options))
            or "https://my-map.ngrok-free.app"
        )
        fake_ngrok.kill = lambda: None  # type: ignore[attr-defined]
        fake_pkg = types.ModuleType("pyngrok")
        fake_pkg.ngrok = fake_ngrok  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "pyngrok", fake_pkg)

        monkeypatch.setattr(server, "DATA_DIR", tmp_path)
        monkeypatch.setattr(server, "_build_map_html", lambda **kwargs: "<html></html>")
        monkeypatch.setattr(
            server,
            "build_station_json",
            lambda silent=False: (PAYLOAD, "now", {}),
        )
        monkeypatch.setattr(server, "make_server", lambda *args, **kwargs: FakeServer())
        monkeypatch.setattr(server, "_local_ip", lambda: "192.168.1.5")

        server.serve_map(port=9999, tunnel=True, domain="my-map.ngrok-free.app")

        assert calls == [("8080", "http", {"domain": "my-map.ngrok-free.app"})]

    def test_tunnel_without_domain_opens_random_url(
        self, tmp_path, monkeypatch
    ) -> None:
        import sys
        import types

        import bikesharetorontobot.server as server

        class FakeServer:
            server_address = ("127.0.0.1", 8080)

            def serve_forever(self) -> None:
                raise KeyboardInterrupt

            def server_close(self) -> None:
                pass

        calls = []
        fake_ngrok = types.ModuleType("pyngrok.ngrok")
        fake_ngrok.connect = lambda addr, proto, **options: (  # type: ignore[attr-defined]
            calls.append((addr, proto, options))
            or "https://red-herring.ngrok-free.app"
        )
        fake_ngrok.kill = lambda: None  # type: ignore[attr-defined]
        fake_pkg = types.ModuleType("pyngrok")
        fake_pkg.ngrok = fake_ngrok  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "pyngrok", fake_pkg)

        monkeypatch.setattr(server, "DATA_DIR", tmp_path)
        monkeypatch.setattr(server, "_build_map_html", lambda **kwargs: "<html></html>")
        monkeypatch.setattr(
            server,
            "build_station_json",
            lambda silent=False: (PAYLOAD, "now", {}),
        )
        monkeypatch.setattr(server, "make_server", lambda *args, **kwargs: FakeServer())
        monkeypatch.setattr(server, "_local_ip", lambda: "192.168.1.5")

        server.serve_map(port=9999, tunnel=True)

        assert calls == [("8080", "http", {})]
