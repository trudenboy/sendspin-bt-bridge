"""Unit tests for warm-hold lifecycle, daemon commands, and lead-time budget warnings."""

from __future__ import annotations

import asyncio
import json
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from sendspin_bridge.services.audio.playout.engine import PlayoutSettings
from sendspin_bridge.services.audio.playout.gst_output import PlayoutPlayer
from sendspin_bridge.services.ipc import daemon_process
from sendspin_bridge.services.ipc.bridge_daemon import BridgeDaemon, DaemonArgs


def _make_daemon(tmp_path, **overrides):
    args = DaemonArgs(
        client_id="warm-id",
        client_name="Speaker",
        identity_path=str(tmp_path / "identity.key"),
        playout_mode="measure",
        **overrides,
    )
    return BridgeDaemon(args, {}, None)


def test_playout_player_end_stream_preserves_output_while_clearing_queue():
    p = PlayoutPlayer(sink_factory=lambda: None, settings=PlayoutSettings(mode="measure"))
    p._thread = SimpleNamespace(is_alive=lambda: True, join=lambda timeout=None: None)
    p._out = SimpleNamespace(pipeline=MagicMock(), appsrc=None, sink=None, out_rate=48000, k0_ns=0, buffer_time_us=0)
    p.end_stream()
    assert p._out is not None  # sink pipeline kept open during warm hold


def test_effective_warm_hold_respects_idle_modes_and_measurement_mode(tmp_path):
    d = _make_daemon(tmp_path, idle_mode="default", warm_hold_seconds=30, power_save_delay_minutes=1)
    assert d._effective_warm_hold_s() == 30.0
    d.set_measurement_mode(True)
    assert d._effective_warm_hold_s() == 120.0

    d_ps = _make_daemon(tmp_path, idle_mode="power_save", warm_hold_seconds=120, power_save_delay_minutes=1)
    assert d_ps._effective_warm_hold_s() == 55.0

    d_auto = _make_daemon(tmp_path, idle_mode="auto_disconnect", warm_hold_seconds=30, measurement_mode=True)
    assert d_auto._effective_warm_hold_s() == 30.0
    d_auto_zero = _make_daemon(tmp_path, idle_mode="auto_disconnect", warm_hold_seconds=0, measurement_mode=True)
    assert d_auto_zero._effective_warm_hold_s() == 0.0


@pytest.mark.asyncio
async def test_stream_end_arms_warm_hold_and_expiry_stops_player(tmp_path):
    d = _make_daemon(tmp_path, warm_hold_seconds=25)
    player = PlayoutPlayer(sink_factory=lambda: None, settings=PlayoutSettings(mode="measure"))
    stopped: list[str | None] = []
    player.end_stream = MagicMock()  # type: ignore[method-assign]
    player.stop = lambda reason=None: stopped.append(reason)  # type: ignore[method-assign]
    player.needs_output = lambda: False  # type: ignore[method-assign]
    d._player = player

    d._on_stream_end(roles=["player"])
    player.end_stream.assert_called_once()
    assert d.warm_hold_active is True
    assert d._warm_hold_handle is not None

    # Expiring the timer tears the player down if still idle.
    d._expire_warm_hold()
    assert d.warm_hold_active is False
    assert stopped == ["warm hold expired"]

    # Re-arming and cancelling (simulating stream/start) prevents stop.
    d._arm_warm_hold()
    assert d.warm_hold_active is True
    d._cancel_warm_hold()
    assert d.warm_hold_active is False
    assert d._warm_hold_handle is None


def test_lead_budget_warns_only_above_1500_ms(tmp_path, caplog):
    d = _make_daemon(tmp_path, static_delay_ms=1000.0)
    with caplog.at_level(logging.WARNING, logger="sendspin_bridge.services.ipc.bridge_daemon"):
        d._check_lead_budget(500.0, delay_ms=1000.0)
        assert not [r for r in caplog.records if "1500" in r.getMessage()]
        d._check_lead_budget(600.0, delay_ms=1000.0)
        assert any("exceeds 1500 ms" in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_daemon_process_handles_warm_hold_and_measurement_mode_commands(tmp_path):
    d = _make_daemon(tmp_path, warm_hold_seconds=30, measurement_mode=False)
    d._notify = MagicMock()
    data = (
        json.dumps({"cmd": "set_warm_hold_seconds", "value": 90, "protocol_version": 2})
        + "\n"
        + json.dumps({"cmd": "set_measurement_mode", "enabled": True, "protocol_version": 2})
        + "\n"
    ).encode()

    async def _fake_connect_read_pipe(protocol_factory, pipe):
        protocol = protocol_factory()
        protocol.connection_made(MagicMock())
        protocol.data_received(data)
        protocol.eof_received()

    loop = asyncio.get_running_loop()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(loop, "connect_read_pipe", _fake_connect_read_pipe)
        await asyncio.wait_for(daemon_process._read_commands([d], asyncio.Event()), timeout=2.0)

    assert d._warm_hold_seconds == 90
    assert d.measurement_mode is True


@pytest.mark.asyncio
async def test_telemetry_watcher_publishes_warm_hold_and_measurement_flags(tmp_path):
    d = SimpleNamespace(
        playout_enabled=True,
        read_playout_snapshot=lambda: {"state": "idle"},
        collect_timing_snapshot=lambda: None,
        observe_reanchor=lambda: (False, None),
        warm_hold_active=True,
        measurement_mode=True,
        fall_back_to_legacy=lambda reason: None,
        air_step=None,
        air_snapshot=lambda: None,
    )
    patches: list[dict] = []

    class _Status(dict):
        def patch(self, updates: dict) -> None:
            patches.append(dict(updates))
            self.update(updates)

    status = _Status(playing=False)
    stop = asyncio.Event()
    task = asyncio.create_task(
        daemon_process._timing_telemetry_watcher(d, status, lambda: None, stop, poll_interval=0.01)
    )
    await asyncio.sleep(0.03)
    stop.set()
    await asyncio.wait_for(task, timeout=1.0)
    assert status["playout"]["warm_hold_active"] is True
    assert status["playout"]["measurement_mode"] is True
