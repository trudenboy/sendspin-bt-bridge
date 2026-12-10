"""The playout settings (web UI / config.json) reach every daemon at spawn."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import patch

import pytest

from sendspin_bridge.bridge.client import SendspinClient


async def _spawn_params(monkeypatch, config: dict) -> dict:
    monkeypatch.setattr("sendspin_bridge.bridge.client.find_available_bind_port", lambda *a, **kw: 8930)
    monkeypatch.setattr("sendspin_bridge.bridge.client.load_config", lambda: dict(config))
    client = SendspinClient("ENEBY Portable", "localhost", 9000)
    client._start_sendspin_lock = asyncio.Lock()
    client.bluetooth_sink_name = "bluez_sink.6C_5C_3D_35_17_99.a2dp_sink"
    spawned: list[dict] = []

    async def _fake_exec(*args, **_kw):
        spawned.append(json.loads(args[3]))
        raise RuntimeError("intentional short-circuit")

    with (
        patch("sendspin_bridge.bridge.client.asyncio.create_subprocess_exec", side_effect=_fake_exec),
        patch.object(client, "stop_sendspin", return_value=None),
    ):
        await client.start_sendspin()
    return spawned[0]


@pytest.mark.asyncio
async def test_defaults_compensate_and_leave_the_audio_clock_alone(monkeypatch):
    params = await _spawn_params(monkeypatch, {})

    assert params["compensate_output_latency"] is True
    assert params["playout_diag"] is False


@pytest.mark.asyncio
async def test_configured_values_reach_the_daemon(monkeypatch):
    params = await _spawn_params(monkeypatch, {"COMPENSATE_OUTPUT_LATENCY": False, "PLAYOUT_DIAG": True})

    assert params["compensate_output_latency"] is False
    assert params["playout_diag"] is True


def test_the_lead_actually_declared_reaches_the_device_api():
    from sendspin_bridge.application.models.devices import DeviceTiming
    from sendspin_bridge.bridge.client import _IPC_ALLOWED_KEYS, DeviceStatus

    assert "declared_lead_time_ms" in _IPC_ALLOWED_KEYS
    assert DeviceStatus().declared_lead_time_ms is None
    assert "declared_lead_time_ms" in DeviceTiming.model_fields


def test_device_timing_carries_the_declared_lead_from_the_status():
    from sendspin_bridge.application.models.devices import Device

    device = Device.from_status({"player_name": "ENEBY Portable", "declared_lead_time_ms": 450})

    assert device.timing.declared_lead_time_ms == 450


@pytest.mark.asyncio
@pytest.mark.parametrize(("config", "mode"), [({}, "off"), ({"PLAYOUT_SYNC": "measure"}, "measure")])
async def test_the_playout_sync_mode_reaches_the_daemon(monkeypatch, config, mode):
    params = await _spawn_params(monkeypatch, config)

    assert params["playout"] == {"mode": mode}


def test_the_daemon_playout_status_passes_the_ipc_allowlist():
    from sendspin_bridge.bridge.client import _IPC_ALLOWED_KEYS

    assert "playout" in _IPC_ALLOWED_KEYS
    assert "effective_required_lead_time_ms" in _IPC_ALLOWED_KEYS


# -- per-player opt-out (playout_sync_enabled) ------------------------------------------------


async def _spawn_mode(monkeypatch, config: dict, config_id: str) -> str:
    monkeypatch.setattr("sendspin_bridge.bridge.client.find_available_bind_port", lambda *a, **kw: 8930)
    monkeypatch.setattr("sendspin_bridge.bridge.client.load_config", lambda: json.loads(json.dumps(config)))
    client = SendspinClient("Speaker", "localhost", 9000)
    client.config_id = config_id
    client._start_sendspin_lock = asyncio.Lock()
    client.bluetooth_sink_name = "bluez_sink.6C_5C_3D_35_17_99.a2dp_sink"
    spawned: list[dict] = []

    async def _fake_exec(*args, **_kw):
        spawned.append(json.loads(args[3]))
        raise RuntimeError("intentional short-circuit")

    with (
        patch("sendspin_bridge.bridge.client.asyncio.create_subprocess_exec", side_effect=_fake_exec),
        patch.object(client, "stop_sendspin", return_value=None),
    ):
        await client.start_sendspin()
    return spawned[0]["playout"]["mode"]


@pytest.mark.asyncio
async def test_an_opted_out_player_spawns_off_while_another_keeps_the_engine(monkeypatch):
    config = {
        "PLAYOUT_SYNC": "loop",
        "players": [
            {"id": "off-one", "name": "A", "playout_sync_enabled": False, "backend": {"type": "bluetooth_a2dp"}},
            {"id": "on-one", "name": "B", "backend": {"type": "bluetooth_a2dp"}},
        ],
    }

    assert await _spawn_mode(monkeypatch, config, "off-one") == "off"
    assert await _spawn_mode(monkeypatch, config, "on-one") == "loop"


@pytest.mark.asyncio
async def test_a_stop_clears_the_engine_snapshot_so_a_restart_in_off_is_not_stale():
    client = SendspinClient("Speaker", "localhost", 9000)
    client._update_status(
        {
            "playout": {"mode": "loop", "state": "playing", "error_ms": 1.2},
            "effective_required_lead_time_ms": 900,
            "playback_sync_error_ms": 1.2,
        }
    )

    with patch("sendspin_bridge.bridge.client.bridge_runtime_state.notify_status_changed"):
        await client.stop_sendspin()

    assert client.status["playout"] is None
    assert client.status["effective_required_lead_time_ms"] is None
    assert client.status["playback_sync_error_ms"] is None


# -- PULSE_LATENCY_MSEC: the saved value, not the one from bridge start -------------------------


async def _spawn_env(monkeypatch, config: dict) -> dict:
    monkeypatch.setattr("sendspin_bridge.bridge.client.find_available_bind_port", lambda *a, **kw: 8930)
    monkeypatch.setattr("sendspin_bridge.bridge.client.load_config", lambda: dict(config))
    client = SendspinClient("ENEBY Portable", "localhost", 9000)
    client._start_sendspin_lock = asyncio.Lock()
    client.bluetooth_sink_name = "bluez_sink.6C_5C_3D_35_17_99.a2dp_sink"
    envs: list[dict] = []

    async def _fake_exec(*args, **kw):
        envs.append(dict(kw.get("env") or {}))
        raise RuntimeError("intentional short-circuit")

    with (
        patch("sendspin_bridge.bridge.client.asyncio.create_subprocess_exec", side_effect=_fake_exec),
        patch.object(client, "stop_sendspin", return_value=None),
    ):
        await client.start_sendspin()
    return envs[0]


@pytest.mark.asyncio
async def test_a_respawned_daemon_gets_the_saved_pulse_latency(monkeypatch):
    """Settings saves PULSE_LATENCY_MSEC and respawns every daemon; the bridge's own environment
    still holds the value from start-up, so the daemon must get the config's."""
    monkeypatch.setenv("PULSE_LATENCY_MSEC", "600")

    env = await _spawn_env(monkeypatch, {"PULSE_LATENCY_MSEC": 900})

    assert env["PULSE_LATENCY_MSEC"] == "900"


@pytest.mark.asyncio
async def test_without_a_saved_pulse_latency_the_bridge_default_stays(monkeypatch):
    monkeypatch.setenv("PULSE_LATENCY_MSEC", "700")

    env = await _spawn_env(monkeypatch, {})

    assert env["PULSE_LATENCY_MSEC"] == "700"
