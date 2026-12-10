"""Unit tests for MA Room Correction & Sendspin Calibration measurement_mode integration."""

from __future__ import annotations

import asyncio
from collections import deque
from types import SimpleNamespace

import pytest

from sendspin_bridge.services.audio.speaker_timing import SpeakerTiming
from sendspin_bridge.services.music_assistant import ma_monitor


class _FakeClient:
    def __init__(self, player_id: str, *, ma_player_id: str | None = None, group_id: str | None = None) -> None:
        self.player_id = player_id
        self.config_id = player_id
        self.ma_player_id = ma_player_id
        self.bt_manager = SimpleNamespace(mac_address="AA:BB:CC:DD:EE:01")
        self.status = {"group_id": group_id} if group_id else {}
        self.measurement_mode = False
        self.calls: list[tuple[bool, float | None]] = []

    async def set_measurement_mode(self, enabled: bool, *, ttl_s: float | None = None) -> None:
        self.measurement_mode = bool(enabled)
        self.calls.append((bool(enabled), ttl_s))


@pytest.mark.asyncio
async def test_room_correction_events_toggle_and_disconnect_clears_measurement_mode(monkeypatch):
    client = _FakeClient("sendspin-aa", ma_player_id="ma_aa", group_id="syncgroup_1")
    other = _FakeClient("sendspin-bb", ma_player_id="ma_bb")
    monkeypatch.setattr(ma_monitor, "_active_bridge_clients", lambda: [client, other])

    mon = ma_monitor.MaMonitor.__new__(ma_monitor.MaMonitor)
    mon._pending_room_correction_events = deque()
    mon._pending_queue_refresh = False
    mon._pending_groups_refresh = False

    # Defer event mid-command and flush it -> enables measurement_mode with 600 s TTL only on matching client.
    mon._defer_incoming_event_message(
        {"event": "room_correction_session_updated", "data": {"active": True, "player_ids": ["ma_aa"]}}
    )
    await mon._flush_deferred_updates(None)
    assert client.measurement_mode is True
    assert client.calls == [(True, ma_monitor._MEASUREMENT_MODE_TTL_S)]
    assert other.measurement_mode is False

    # Terminal state clears measurement_mode.
    await mon._handle_room_correction_event(
        {"event": "room_correction_session_updated", "data": {"state": "completed", "player_ids": ["ma_aa"]}}
    )
    assert client.measurement_mode is False
    assert client.calls[-1] == (False, None)

    # Disconnect cleanup clears any active measurement_mode clients.
    await mon._handle_room_correction_event(
        {"event": "room_correction_session_updated", "data": {"status": "running", "player_id": "ma_aa"}}
    )
    assert client.measurement_mode is True
    await mon._clear_measurement_modes()
    assert client.measurement_mode is False


@pytest.mark.asyncio
async def test_is_sendspin_calibration_active_checks_ma_session(monkeypatch):
    async def _exec(cmd: str, args: dict):
        assert cmd == "sendspin/calibration/session"
        return {"result": {"active": True, "player_id": "ma_aa"}}

    mon = SimpleNamespace(is_connected=lambda: True, execute_cmd=_exec)
    monkeypatch.setattr(ma_monitor, "_monitor_instance", mon)
    monkeypatch.setattr(
        ma_monitor.ma_runtime_state, "get_ma_player_id", lambda pid: "ma_aa" if pid == "sendspin-aa" else None
    )
    monkeypatch.setattr(ma_monitor.ma_runtime_state, "get_ma_group_for_player_id", lambda _pid: None)

    assert await ma_monitor.is_sendspin_calibration_active() is True
    assert await ma_monitor.is_sendspin_calibration_active("sendspin-aa") is True
    assert await ma_monitor.is_sendspin_calibration_active("sendspin-bb") is False

    mon_err = SimpleNamespace(
        is_connected=lambda: True,
        execute_cmd=lambda _c, _a: asyncio.sleep(0, result={"error_code": 500}),
    )
    monkeypatch.setattr(ma_monitor, "_monitor_instance", mon_err)
    assert await ma_monitor.is_sendspin_calibration_active("sendspin-aa") is False


@pytest.mark.asyncio
async def test_speaker_timing_zero_skips_persist_when_calibration_active_and_clears_on_nonzero():
    persisted: list[tuple[str, int, str, str | None]] = []
    mode_calls: list[tuple[bool, float | None]] = []

    class _Host:
        player_id = "sendspin-aa"
        config_id = "sendspin-aa"
        ma_player_id = "ma_aa"
        static_delay_ms = 220.0
        status = {"static_delay_ms": 220}

        def _update_status(self, updates: dict) -> None:
            self.status.update(updates)

        def _schedule_persist(self, _key: str, fn, owner: str, val: int) -> None:
            fn(owner, val)

        async def set_measurement_mode(self, enabled: bool, *, ttl_s: float | None = None) -> None:
            mode_calls.append((enabled, ttl_s))

    state = {"active": True}

    async def _checker(_ids: set[str]) -> bool:
        return state["active"]

    host = _Host()
    timing = SpeakerTiming(
        host,
        persist=lambda field, value, source, codec: persisted.append((field, value, source, codec)),
        calibration_checker=_checker,
    )

    # Zero during active calibration: does not persist 0 and enables measurement_mode.
    timing.observe_server(0.0)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert persisted == []
    assert mode_calls == [(True, 600.0)]

    # Non-zero result from MA clears measurement_mode and persists new delay.
    timing.observe_server(185.0)
    await asyncio.sleep(0)
    assert persisted == [("static_delay_ms", 185, "music_assistant", None)]
    assert mode_calls[-1] == (False, None)

    # Zero when calibration is NOT active persists 0 normally.
    state["active"] = False
    timing.observe_server(0.0)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert persisted[-1] == ("static_delay_ms", 0, "music_assistant", None)


@pytest.mark.asyncio
async def test_calibration_session_lifecycle_freezes_zero_speakers_and_persists_final_zero(monkeypatch):
    persisted: list[tuple[str, int, str, str | None]] = []
    mode_calls: list[tuple[bool, float | None]] = []

    class _Host:
        player_id = "sendspin-aa"
        config_id = "sendspin-aa"
        ma_player_id = "ma_aa"
        sendspin_client_id = "sendspin-aa"
        static_delay_ms = 120.0
        status = {"static_delay_ms": 120}

        def _update_status(self, updates: dict) -> None:
            self.status.update(updates)

        def _schedule_persist(self, _key: str, fn, owner: str, val: int) -> None:
            fn(owner, val)

        async def set_measurement_mode(self, enabled: bool, *, ttl_s: float | None = None) -> None:
            mode_calls.append((enabled, ttl_s))

    host = _Host()
    timing = SpeakerTiming(
        host,
        persist=lambda field, value, source, codec: persisted.append((field, value, source, codec)),
        calibration_checker=lambda _ids: asyncio.sleep(0, result=True),
    )

    # Start session via MaMonitor even before SET_OUTPUT_DELAY arrives:
    # zeroes stay unpersisted, non-zero apply_measurements keeps measurement_mode active,
    # and if the speaker finishes at 0 ms, stop_session persists 0 ms.
    await timing.on_calibration_session_started()
    assert mode_calls == [(True, 600.0)]

    timing.observe_server(0.0)
    await asyncio.sleep(0)
    assert persisted == []

    # Measure -> apply -> measure again: non-zero apply stays frozen until session ends.
    timing.observe_server(95.0)
    await asyncio.sleep(0)
    assert persisted == [("static_delay_ms", 95, "music_assistant", None)]
    assert mode_calls[-1] == (True, 600.0)

    # Now re-zero / finalize as earliest speaker at 0 ms and end session.
    timing.observe_server(0.0)
    await asyncio.sleep(0)
    await timing.on_calibration_session_ended(persist_if_zero=True)
    assert mode_calls[-1] == (False, None)
    assert persisted[-1] == ("static_delay_ms", 0, "music_assistant", None)


@pytest.mark.asyncio
async def test_ma_monitor_sync_calibration_session_tracks_start_and_end(monkeypatch):
    client = _FakeClient("sendspin-aa", ma_player_id="ma_aa")
    client.sendspin_client_id = "sendspin-aa"
    client.static_delay_ms = 0.0
    client.status = {"static_delay_ms": 0}
    monkeypatch.setattr(ma_monitor, "_active_bridge_clients", lambda: [client])

    mon = ma_monitor.MaMonitor.__new__(ma_monitor.MaMonitor)
    mon._active_calibration_clients = {}
    session_payload = {"result": {"active": True, "player_ids": ["ma_aa"]}}

    async def _req(_ws, cmd: str, _args: dict, **_kw):
        assert cmd == "sendspin/calibration/session"
        return session_payload

    mon._request_command = _req  # type: ignore[method-assign]
    await mon._sync_calibration_session(object())
    assert "sendspin-aa" in mon._active_calibration_clients
    assert client.measurement_mode is True

    session_payload = {"result": None}
    await mon._sync_calibration_session(object())
    assert mon._active_calibration_clients == {}
    assert client.measurement_mode is False
