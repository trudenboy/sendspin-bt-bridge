"""API tests for Sendspin v13 native artwork, seek_relative, and seek_max_ms bounds."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest

import sendspin_bridge.application.playback as playback
import sendspin_bridge.application.status as status
from sendspin_bridge.bridge.client import SendspinClient
from sendspin_bridge.services.bluetooth.device_registry import DeviceRegistrySnapshot
from sendspin_bridge.services.ipc.artwork_cache import write_artwork


class _Client:
    def __init__(self, player_id: str, artwork_cache_dir: str, status_dict: dict):
        self.player_id = player_id
        self.player_name = player_id.title()
        self.artwork_cache_dir = artwork_cache_dir
        self.status = status_dict
        self.bluetooth_sink_name = "bluez_sink.AA.a2dp_sink"
        self.bt_manager = SimpleNamespace(mac_address="AA:BB:CC:DD:EE:FF")
        self.calls: list[tuple] = []

    def is_running(self) -> bool:
        return True

    async def send_transport_command(self, action: str, *, value=None):
        self.calls.append((action, value))
        return True


@pytest.fixture
def clients(monkeypatch):
    items: list[_Client] = []
    monkeypatch.setattr(status, "get_device_registry_snapshot", lambda: DeviceRegistrySnapshot(active_clients=items))
    monkeypatch.setattr(playback, "get_device_registry_snapshot", lambda: DeviceRegistrySnapshot(active_clients=items))
    return items


def test_device_artwork_serves_cached_binary_frame(api_client, clients, tmp_path):
    png = b"\x89PNG\r\n\x1a\n" + b"imgdata"
    stored = write_artwork(str(tmp_path), "kitchen", png)
    assert stored is not None
    rev, mime = stored
    assert mime == "image/png"
    clients.append(_Client("kitchen", str(tmp_path), {"artwork_revision": rev}))

    resp = api_client.get("/api/v1/devices/kitchen/artwork", params={"v": rev})
    assert resp.status_code == 200
    assert resp.content == png
    assert resp.headers["content-type"] == "image/png"
    assert "max-age=3600" in resp.headers["cache-control"]


def test_device_artwork_returns_404_when_absent(api_client, clients, tmp_path):
    clients.append(_Client("kitchen", str(tmp_path), {}))
    assert api_client.get("/api/v1/devices/kitchen/artwork").status_code == 404


_PNG = b"\x89PNG\r\n\x1a\nimgdata"


@pytest.fixture
def artwork_server():
    """A local HTTP server that answers every path with a PNG and records the paths."""
    paths: list[str] = []

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(_PNG)))
            self.end_headers()
            self.wfile.write(_PNG)

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"127.0.0.1:{server.server_port}", paths
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.mark.parametrize("absolute", [True, False])
def test_device_artwork_fetches_the_url_from_the_server_metadata(
    api_client, clients, tmp_path, monkeypatch, artwork_server, absolute
):
    """The status update signs ``artwork_url`` for the browser; the endpoint must still find the server's URL (#656)."""
    monkeypatch.delenv("SENDSPIN_STRICT_SSRF", raising=False)
    host, paths = artwork_server
    path = "/imageproxy?path=a%2520b%26c.jpg&size=500"
    client = SendspinClient("Kitchen", "127.0.0.1", 8927)
    client.artwork_cache_dir = str(tmp_path)
    client._update_status(
        {
            "connected_server_url": f"ws://{host}/sendspin",
            "artwork_url": f"http://{host}{path}" if absolute else path,
        }
    )
    clients.append(client)

    resp = api_client.get(f"/api/v1/devices/{client.player_id}/artwork")

    assert resp.status_code == 200, resp.text
    assert resp.content == _PNG
    assert resp.headers["content-type"] == "image/png"
    assert paths == [path]


def test_seek_uses_native_seek_max_ms_and_supports_seek_relative(api_client, clients, tmp_path, bridge_loop):
    c = _Client(
        "kitchen",
        str(tmp_path),
        {
            "supported_commands": ["seek", "seek_relative"],
            "track_duration_ms": 200_000,
            "seek_max_ms": 90_000,
        },
    )
    clients.append(c)

    # Exceeds native seek_max_ms -> 400
    over = api_client.post("/api/v1/devices/kitchen/transport", json={"command": "seek", "value": 95_000})
    assert over.status_code == 400

    ok = api_client.post("/api/v1/devices/kitchen/transport", json={"command": "seek", "value": 80_000})
    assert ok.status_code == 204
    rel = api_client.post("/api/v1/devices/kitchen/transport", json={"command": "seek_relative", "value": -10_000})
    assert rel.status_code == 204
    assert c.calls == [("seek", 80_000), ("seek_relative", -10_000)]
