"""Air correction state and host-offset cache in the device model."""

from __future__ import annotations

import json
import threading
from types import SimpleNamespace

import pytest

import sendspin_bridge.application.status as status_uc
from sendspin_bridge.application.models.devices import PlayoutTiming
from sendspin_bridge.config.players import record_air_host_offset
from sendspin_bridge.services.bluetooth.device_registry import DeviceRegistrySnapshot

MAC = "AA:BB:CC:DD:EE:01"
PLAYER_ID = "kitchen-1"
ADAPTER = "C0:FB:F9:62:D7:D6"
KEY = ("sbc", 44100, ADAPTER)

AIR_KEYS = {
    "air_bias_state": "active",
    "air_bias_reason": None,
    "air_bias_ms": 12.3,
    "air_corrections": 2,
    "air_last_correction_ms": -41.5,
    "air_bias_gated": 3,
    "air_bias_skipped": 1,
    "warm_hold_active": True,
    "measurement_mode": False,
}


def _host_offset_map():
    entries = None
    for offset in (18.0, 19.0, 18.5):
        entries = record_air_host_offset(entries, KEY, offset, "2026-10-28T09:00:00+00:00")
    return entries


@pytest.fixture
def running_device(monkeypatch, tmp_config):
    status: dict = {"backend_type": "bluetooth_a2dp", "volume": 100, "bluetooth_mac": MAC}
    client = SimpleNamespace(
        id=PLAYER_ID,
        status=status,
        _status_lock=threading.Lock(),
        _update_status=status.update,
        player_name="Kitchen",
        player_id=PLAYER_ID,
        config_id=PLAYER_ID,
        backend_type="bluetooth_a2dp",
        listen_port=8930,
        server_host="ma.local",
        server_port=9000,
        static_delay_ms=0.0,
        connected_server_url="",
        bt_manager=SimpleNamespace(mac_address=MAC, connected=False),
        bluetooth_sink_name="bluez_sink.AA_BB_CC_DD_EE_01.a2dp_sink",
        bt_management_enabled=True,
        is_running=lambda: True,
    )
    monkeypatch.setattr(
        status_uc, "get_device_registry_snapshot", lambda: DeviceRegistrySnapshot(active_clients=[client])
    )
    tmp_config.write_text(
        json.dumps(
            {
                "CONFIG_SCHEMA_VERSION": 6,
                "players": [
                    {
                        "id": PLAYER_ID,
                        "name": "Kitchen",
                        "backend": {"type": "bluetooth_a2dp", "mac": MAC},
                    },
                ],
                "PLAYER_STATE": {
                    PLAYER_ID: {"air_host_offset": _host_offset_map()},
                },
            }
        )
    )
    return client


def test_playout_timing_keeps_the_air_keys_and_ignores_extra():
    model = PlayoutTiming.model_validate({"mode": "loop", **AIR_KEYS, "air_host_offset": {"seq": 1}})
    for key, value in AIR_KEYS.items():
        assert getattr(model, key) == value
    assert not hasattr(model, "air_host_offset")
    assert not hasattr(model, "air_trim_ms")


def test_playout_timing_defaults_without_air_keys():
    model = PlayoutTiming.model_validate({"mode": "measure"})
    assert model.air_bias_state is None and model.air_corrections == 0
    assert model.air_bias_gated == 0 and model.air_bias_skipped == 0
    assert model.warm_hold_active is False and model.measurement_mode is False


def test_device_json_carries_the_air_correction_and_warm_hold(api_client, running_device):
    running_device.status.update({"playout": {"mode": "loop", **AIR_KEYS}})
    body = api_client.get(f"/api/v1/devices/{PLAYER_ID}").json()
    playout = body["timing"]["playout"]
    assert playout["air_bias_state"] == "active"
    assert playout["air_bias_skipped"] == 1
    assert playout["warm_hold_active"] is True
    assert playout["measurement_mode"] is False
    assert "air_host_offset" not in playout
