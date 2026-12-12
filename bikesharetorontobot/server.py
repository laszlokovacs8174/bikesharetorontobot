"""
HTTP server for the live station map.

Serves the map HTML plus a ``/api/stations`` JSON endpoint that the page
polls every 30 seconds. Uses a threaded server so one slow client cannot
block everyone else, and caches the JSON payload for ``BST_CACHE_TTL``
seconds to avoid re-serialising ~900 stations on every poll.
"""

from __future__ import annotations

import socket
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Optional, Type

from ._config import CACHE_TTL_SECONDS, DATA_DIR
from .viz.map_viz import API_ENDPOINT, _build_map_html, build_station_json


class _PayloadCache:
    """Thread-safe TTL cache for the serialised station JSON payload."""

    def __init__(
        self,
        provider: Callable[[], str],
        ttl_seconds: int = CACHE_TTL_SECONDS,
    ) -> None:
        self._provider = provider
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self._value: Optional[str] = None
        self._cached_at = 0.0

    def get(self) -> str:
        with self._lock:
            now = time.monotonic()
            if self._value is None or now - self._cached_at >= self._ttl:
                self._value = self._provider()
                self._cached_at = now
            return self._value


def make_handler(
    html: str,
    json_provider: Callable[[], str],
) -> Type[BaseHTTPRequestHandler]:
    """Build the request handler class for the map page and JSON feed."""
    cache = _PayloadCache(json_provider)

    class MapRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (http.server naming)
            if self.path.split("?")[0] == API_ENDPOINT:
                self._send(cache.get(), "application/json; charset=utf-8")
            else:
                self._send(html, "text/html; charset=utf-8")

        def _send(self, body: str, content_type: str) -> None:
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            print(f"[HTTP] {self.address_string()} - {format % args}")

    return MapRequestHandler


def make_server(
    host: str,
    port: int,
    html: str,
    json_provider: Callable[[], str],
) -> ThreadingHTTPServer:
    """Create (but do not start) the threaded map server."""
    return ThreadingHTTPServer((host, port), make_handler(html, json_provider))


def _local_ip() -> str:
    """Best-effort LAN IP for the printed 'Network' URL."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(0.1)
        sock.connect(("10.254.254.254", 1))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def serve_map(
    host: str = "0.0.0.0",
    port: int = 8080,
    tunnel: bool = False,
    domain: Optional[str] = None,
) -> None:
    """
    Generate the live map and serve it via a lightweight HTTP server.

    Parameters
    ----------
    host : str
        Address to bind to. Use "0.0.0.0" to allow connections from any
        device on your local network (default).
    port : int
        Port to listen on (default 8080).
    tunnel : bool
        If True, create a public Ngrok URL so you can access the map from
        anywhere (e.g. your phone on cellular data).
    domain : str, optional
        Stable ngrok domain for the tunnel, e.g. ``"my-map.ngrok-free.app"``.
        The domain must be claimed in your ngrok dashboard first. When given,
        the tunnel keeps the same public URL across restarts; ignored unless
        ``tunnel`` is True.
    """
    print("[INFO] Fetching live station data ...")
    html = _build_map_html(auto_update=True, api_endpoint=API_ENDPOINT)

    # ── Save a copy to data/ too ──────────────────────────
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved_path = DATA_DIR / f"bikeshare_map_{ts}.html"
    saved_path.write_text(html, encoding="utf-8")
    print(f"[INFO] Map snapshot saved → {saved_path}")

    server = make_server(host, port, html, lambda: build_station_json(silent=True)[0])
    actual_port = server.server_address[1]
    local_ip = _local_ip()

    # ── Optional Ngrok tunnel ─────────────────────────────
    public_url = None
    if tunnel:
        try:
            from pyngrok import ngrok

            options: dict[str, Any] = {"domain": domain} if domain else {}
            tunnel_info = ngrok.connect(str(actual_port), "http", **options)
            # pyngrok >= 5 returns an NgrokTunnel object; older versions a str.
            public_url = getattr(tunnel_info, "public_url", None) or str(tunnel_info)
            print(f"[INFO] Ngrok tunnel opened → {public_url}")
        except ImportError:
            print(
                "[WARN] pyngrok not installed. "
                "Run: pip install 'bikesharetorontobot[tunnel]'"
            )
            print("[WARN] Falling back to local-only serving.")
        except Exception as exc:  # noqa: BLE001 - ngrok raises many types
            print(f"[WARN] Ngrok failed: {exc}")
            print("[WARN] Falling back to local-only serving.")

    print()
    print("=" * 60)
    print("  🚲 Bike Share Toronto — Live Map Server")
    print("=" * 60)
    print(f"  Local:    http://127.0.0.1:{actual_port}")
    print(f"  Network:  http://{local_ip}:{actual_port}")
    print(f"  API:      http://127.0.0.1:{actual_port}{API_ENDPOINT} (auto-update feed)")
    if public_url:
        print(f"  🌐 Public:  {public_url}")
        print()
        print("  Open the Public URL on your phone (anywhere —")
        print("  works over cellular/LTE/5G) to see the live map")
        print("  while you're out biking!")
    else:
        print()
        print("  Open the Network URL on your phone (same Wi-Fi)")
        print("  to see the live station map while you're out biking!")
        print()
        print("  For access from anywhere, re-run with:")
        print("    python3 -m bikesharetorontobot map serve --tunnel")
    print()
    print("  Press Ctrl+C to stop the server.")
    print("=" * 60)
    print()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Server stopped.")
        server.server_close()
        if tunnel and public_url:
            try:
                from pyngrok import ngrok

                ngrok.kill()
            except Exception:  # noqa: BLE001 - best-effort cleanup
                pass
