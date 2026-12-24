"""Tests for per-player partial settings updates via ``PATCH /api/v1/devices/{device_id}``."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from sendspin_bridge.config.players import player_id_for_mac

A = "AA:BB:CC:DD:EE:01"
B = "AA:BB:CC:DD:EE:02"


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path, monkeypatch):
    import sendspin_bridge.application.config as config_uc
    import sendspin_bridge.config as config

    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config, "CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(config_uc, "CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(config_uc, "_sync_ha_options", lambda *_: None)
    (tmp_path / "config.json").write_text(
        json.dumps(
            {
                "CONFIG_SCHEMA_VERSION": 6,
                "players": [
                    {
                        "id": "custom-a",
                        "name": "Kitchen",
                        "room_name": "Downstairs",
                        "listen_port": 8930,
                        "static_delay_ms": 120,
                        "static_delay_source": "manual",
                        "backend": {"type": "bluetooth_a2dp", "mac": A, "adapter": "hci0"},
                    },
                    {
                        "id": player_id_for_mac(B),
                        "name": "Office",
                        "static_delay_ms": 80,
                        "backend": {"type": "bluetooth_a2dp", "mac": B, "adapter": "hci0"},
                    },
                    {
                        "id": "dac-1",
                        "name": "Desk DAC",
                        "backend": {"type": "pulse_sink", "sink": "alsa_output.old", "match": {"serial": "old"}},
                    },
                ],
                "PLAYER_STATE": {"custom-a": {"volume": 55, "released": False}},
            }
        )
    )


@pytest.fixture()
def client():
    from tests.support.api_client import make_client

    return make_client()


def _disk(tmp_path):
    return json.loads((tmp_path / "config.json").read_text())


def test_patch_single_player_field_persists_only_that_change(client, tmp_path):
    resp = client.patch(
        "/api/v1/devices/custom-a",
        json={"settings": {"keepalive_interval": 120, "static_delay_ms": 250}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["player"]["id"] == "custom-a"
    assert body["player"]["keepalive_interval"] == 120
    assert body["player"]["static_delay_ms"] == 250
    assert body["player"]["static_delay_source"] == "manual"
    assert "reconfig" in body

    disk = _disk(tmp_path)
    player_a = disk["players"][0]
    assert player_a["keepalive_interval"] == 120
    assert player_a["static_delay_ms"] == 250
    assert player_a["room_name"] == "Downstairs"
    assert player_a["listen_port"] == 8930
    assert disk["players"][1]["static_delay_ms"] == 80
    assert disk["PLAYER_STATE"] == {"custom-a": {"volume": 55, "released": False}}


def test_patch_null_resets_optional_fields_while_omitted_stay_untouched(client, tmp_path):
    resp = client.patch(
        "/api/v1/devices/custom-a",
        json={"settings": {"room_name": None, "listen_port": None, "static_delay_ms": None}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["player"]["room_name"] is None
    assert body["player"]["listen_port"] is None
    assert body["player"]["static_delay_ms"] is None
    assert body["player"]["name"] == "Kitchen"

    player_a = _disk(tmp_path)["players"][0]
    assert "room_name" not in player_a
    assert "listen_port" not in player_a
    assert "static_delay_ms" not in player_a
    assert "static_delay_source" not in player_a


def test_patch_backend_adapter_and_pulse_sink(client, tmp_path, monkeypatch):
    import sendspin_bridge.application.config as config_uc

    unpaired: list[tuple[str, str]] = []
    monkeypatch.setattr(config_uc, "_bt_remove_device", lambda mac, adp: unpaired.append((mac, adp)))

    bt_resp = client.patch("/api/v1/devices/custom-a", json={"settings": {"backend": {"adapter": "hci1"}}})
    assert bt_resp.status_code == 200
    assert bt_resp.json()["player"]["backend"] == {"type": "bluetooth_a2dp", "mac": A, "adapter": "hci1"}
    assert unpaired == [(A, "")]

    fake_sink = SimpleNamespace(name="alsa_output.usb", identifiers={"serial": "usb-123"})
    monkeypatch.setattr(config_uc, "_read_sinks_for", lambda _players: [fake_sink])
    sink_resp = client.patch("/api/v1/devices/dac-1", json={"settings": {"backend": {"sink": "alsa_output.usb"}}})
    assert sink_resp.status_code == 200
    assert sink_resp.json()["player"]["backend"]["sink"] == "alsa_output.usb"
    assert sink_resp.json()["player"]["backend"]["match"]["serial"] == "usb-123"


def test_patch_rejects_mismatched_backend_options(client):
    resp_bt = client.patch("/api/v1/devices/custom-a", json={"settings": {"backend": {"sink": "alsa_output.usb"}}})
    assert resp_bt.status_code == 422

    resp_sink = client.patch("/api/v1/devices/dac-1", json={"settings": {"backend": {"adapter": "hci0"}}})
    assert resp_sink.status_code == 422

    resp_opt = client.patch("/api/v1/devices/dac-1", json={"settings": {"idle_mode": "auto_disconnect"}})
    assert resp_opt.status_code == 422


def test_patch_does_not_clobber_sibling_player_changes(client, tmp_path):
    disk = _disk(tmp_path)
    disk["players"][1]["name"] = "Updated Externally"
    disk["players"][1]["static_delay_ms"] = 415
    disk["players"][1]["static_delay_source"] = "microphone_calibration"
    (tmp_path / "config.json").write_text(json.dumps(disk))

    resp = client.patch("/api/v1/devices/custom-a", json={"settings": {"name": "Kitchen 2"}})
    assert resp.status_code == 200

    saved = _disk(tmp_path)
    assert saved["players"][0]["name"] == "Kitchen 2"
    assert saved["players"][1]["name"] == "Updated Externally"
    assert saved["players"][1]["static_delay_ms"] == 415
    assert saved["players"][1]["static_delay_source"] == "microphone_calibration"


def test_patch_finds_a_running_speaker_by_its_runtime_player_id(client, tmp_path, monkeypatch):
    import sendspin_bridge.application.config as config_uc
    from sendspin_bridge.services.bluetooth.device_registry import DeviceRegistrySnapshot

    runtime_id = "runtime-player-id"
    running = MagicMock()
    running.player_id = runtime_id
    running.config_id = player_id_for_mac(B)
    running.player_name = "Office @ Bridge"
    running.bt_manager = SimpleNamespace(mac_address=B)
    running.to_dict.return_value = {
        "player_id": runtime_id,
        "player_name": "Office @ Bridge",
        "backend_type": "bluetooth_a2dp",
        "bluetooth_mac": B,
    }
    monkeypatch.setattr(
        config_uc,
        "get_device_registry_snapshot",
        lambda: DeviceRegistrySnapshot(active_clients=[running]),
    )

    resp = client.patch(f"/api/v1/devices/{runtime_id}", json={"settings": {"allow_call_mode": False}})

    assert resp.status_code == 200
    assert resp.json()["player"]["id"] == player_id_for_mac(B)
    assert _disk(tmp_path)["players"][1]["allow_call_mode"] is False


def test_patch_validation_errors_and_not_found(client):
    # Unknown field rejected by extra="forbid"
    assert client.patch("/api/v1/devices/custom-a", json={"settings": {"bogus_key": 1}}).status_code == 422
    # Empty settings rejected
    assert client.patch("/api/v1/devices/custom-a", json={"settings": {}}).status_code == 422
    # Out-of-range listen_port rejected
    assert client.patch("/api/v1/devices/custom-a", json={"settings": {"listen_port": 80}}).status_code == 422
    # Duplicate listen_port with sibling player rejected
    b_id = player_id_for_mac(B)
    assert client.patch(f"/api/v1/devices/{b_id}", json={"settings": {"listen_port": 8930}}).status_code == 422
    # Nonexistent device returns 404
    assert client.patch("/api/v1/devices/missing-id", json={"settings": {"name": "X"}}).status_code == 404


def test_patch_preserves_backward_compatible_enabled_and_playout_sync(client, monkeypatch):
    import sendspin_bridge.application.devices as dev_uc

    calls: list[tuple[str, str, bool]] = []
    monkeypatch.setattr(
        dev_uc,
        "set_enabled",
        lambda device_id, enabled: (
            calls.append(("enabled", device_id, enabled)) or {"enabled": enabled, "restart_required": not enabled}
        ),
    )
    monkeypatch.setattr(
        dev_uc,
        "set_playout_sync",
        lambda device_id, enabled: (
            calls.append(("playout_sync", device_id, enabled)) or {"playout_sync_enabled": enabled}
        ),
    )

    resp1 = client.patch("/api/v1/devices/custom-a", json={"enabled": False})
    assert resp1.status_code == 200
    assert resp1.json() == {"enabled": False, "restart_required": True}

    resp2 = client.patch("/api/v1/devices/custom-a", json={"playout_sync_enabled": False})
    assert resp2.status_code == 200
    assert resp2.json() == {"playout_sync_enabled": False}
    assert calls == [("enabled", "custom-a", False), ("playout_sync", "custom-a", False)]
