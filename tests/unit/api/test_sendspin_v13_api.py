"""API tests for Sendspin v13 native artwork, seek_relative, and seek_max_ms bounds."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import sendspin_bridge.application.playback as playback
import sendspin_bridge.application.status as status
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
