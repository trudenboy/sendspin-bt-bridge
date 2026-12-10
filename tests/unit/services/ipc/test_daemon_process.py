"""Unit tests for services/daemon_process.py.

Tests validation logic: volume clamping, log-level validation,
client_id sanitisation, and settings_dir path safety.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

# ---------------------------------------------------------------------------
# Stub external modules unavailable on Python 3.9 test environment
# ---------------------------------------------------------------------------
_STUB_MODULES = [
    "sendspin",
    "sendspin.audio",
    "sendspin.audio_devices",
    "sendspin.daemon",
    "sendspin.daemon.daemon",
    "sendspin.settings",
    "sendspin.client_settings",
    "sendspin.models",
    "sendspin.models.player_command",
    "aiosendspin",
    "aiosendspin.models",
    "aiosendspin.models.types",
    "pulsectl",
    "pulsectl_asyncio",
    "dbus",
    "dbus.mainloop",
    "dbus.mainloop.glib",
    "sendspin_bridge.services.ipc.bridge_daemon",
    "sendspin_bridge.services.audio.pulse",
]

for _mod in _STUB_MODULES:
    if _mod not in sys.modules:
        sys.modules[_mod] = MagicMock()

from sendspin_bridge.services.ipc.daemon_process import (  # noqa: E402
    _VALID_LOG_LEVELS,
    _emit_error,
    _emit_status,
    _filter_supported_daemon_args_kwargs,
    _log_background_task_result,
    _observe_structured_reanchor,
    _read_commands,
    _run,
    _select_audio_output_device,
    _startup_sink_routing_watcher,
    _timing_telemetry_watcher,
)
from sendspin_bridge.services.ipc.ipc_protocol import IPC_PROTOCOL_VERSION, IPC_PROTOCOL_VERSION_KEY  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_last_status():
    """Clear the module-level dedup cache between tests."""
    import sendspin_bridge.services.ipc.daemon_process as dp

    dp._last_status_json = ""
    yield
    dp._last_status_json = ""


# ── Volume validation helpers ────────────────────────────────────────────


def _clamp_volume(raw_value):
    """Reproduce the volume clamping logic from _read_commands."""
    return max(0, min(100, int(raw_value)))


def test_structured_reanchor_marker_is_counted_once():
    status = {"reanchor_count": 0}
    audio = SimpleNamespace(_last_reanchor_loop_time_us=123_000, _sync_error_filtered_us=640_000)

    assert _observe_structured_reanchor(audio, status) is True
    assert _observe_structured_reanchor(audio, status) is False
    assert status["reanchor_count"] == 1
    assert status["last_sync_error_ms"] == 640.0


def test_background_task_callback_ignores_cancelled_task():
    task = MagicMock()
    task.cancelled.return_value = True

    _log_background_task_result(task, "reconnect")

    task.exception.assert_not_called()


@pytest.mark.asyncio
async def test_timing_telemetry_failure_does_not_stop_watcher(monkeypatch):
    import sendspin_bridge.services.audio.timing_telemetry as telemetry

    calls = 0

    def _fail_snapshot(_audio, _client):
        nonlocal calls
        calls += 1
        raise OverflowError("clock covariance is not finite")

    monkeypatch.setattr(telemetry, "collect_timing_snapshot", _fail_snapshot)
    daemon = SimpleNamespace(_audio_handler=object(), _client=object())
    stop_event = asyncio.Event()
    watcher = asyncio.create_task(
        _timing_telemetry_watcher(
            daemon,
            {"playing": False},
            MagicMock(),
            stop_event,
            poll_interval=0.01,
        )
    )

    try:
        await asyncio.sleep(0.03)
        assert calls >= 2
        assert watcher.done() is False
    finally:
        stop_event.set()
        await watcher


@pytest.mark.asyncio
async def test_sink_routing_watcher_corrects_every_new_stream(monkeypatch):
    pulse_mod = sys.modules["sendspin_bridge.services.audio.pulse"]
    move = AsyncMock(return_value=1)
    monkeypatch.setattr(pulse_mod, "amove_pid_sink_inputs", move)
    status = {"audio_streaming": False}
    stop_event = asyncio.Event()
    watcher = asyncio.create_task(_startup_sink_routing_watcher(status, "bluez_output.wh", stop_event, "Headphones"))

    await asyncio.sleep(0.55)
    status["audio_streaming"] = True
    await asyncio.sleep(0.55)
    status["audio_streaming"] = False
    await asyncio.sleep(0.55)
    status["audio_streaming"] = True
    await asyncio.sleep(0.55)
    stop_event.set()
    await watcher

    assert move.await_count == 2


def test_audio_device_selection_prefers_pulse_when_target_sink_is_set():
    pipewire_default = SimpleNamespace(name="default", is_default=True)
    pulse = SimpleNamespace(name="pulse", is_default=False)

    selected = _select_audio_output_device([pipewire_default, pulse], target_sink="bluez_output.wh")

    assert selected is pulse


def test_audio_device_selection_falls_back_to_default_without_pulse_device():
    pipewire_default = SimpleNamespace(name="default", is_default=True)

    selected = _select_audio_output_device([pipewire_default], target_sink="bluez_output.wh")

    assert selected is pipewire_default


def test_set_volume_clamps_above_100():
    assert _clamp_volume(150) == 100


def test_set_volume_clamps_below_0():
    assert _clamp_volume(-20) == 0


def test_set_volume_clamps_normal():
    assert _clamp_volume(75) == 75


def test_set_volume_clamps_boundary():
    assert _clamp_volume(0) == 0
    assert _clamp_volume(100) == 100


def test_set_volume_invalid_value():
    """Non-numeric value should raise ValueError, matching the try/except in _read_commands."""
    with pytest.raises((ValueError, TypeError)):
        _clamp_volume("loud")


# ── Log-level validation ─────────────────────────────────────────────────


def test_set_log_level_valid():
    for level in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        assert level in _VALID_LOG_LEVELS


def test_set_log_level_invalid():
    for bad in ("VERBOSE", "TRACE", "quiet", ""):
        assert bad not in _VALID_LOG_LEVELS


# ── client_id sanitisation ───────────────────────────────────────────────

_SANITIZE_RE = re.compile(r"[^a-zA-Z0-9_:-]")


def _sanitize_client_id(client_id: str) -> str:
    """Reproduce the sanitisation regex from _run()."""
    return _SANITIZE_RE.sub("_", client_id)


def test_client_id_sanitization():
    """Path-traversal characters should be replaced with underscores."""
    dangerous = "../../etc/foo"
    safe = _sanitize_client_id(dangerous)
    assert ".." not in safe
    assert "/" not in safe
    assert safe == "______etc_foo"


def test_client_id_sanitization_preserves_safe():
    assert _sanitize_client_id("my-speaker_1:ok") == "my-speaker_1:ok"


def test_client_id_path_stays_under_tmp():
    """Resolved settings_dir must always be under /tmp/."""
    client_id = "../../etc/passwd"
    safe_id = _sanitize_client_id(client_id)
    settings_dir = f"/tmp/sendspin-{safe_id}"
    resolved = str(Path(settings_dir).resolve())
    # macOS resolves /tmp → /private/tmp; accept both
    tmp_real = str(Path("/tmp").resolve())
    assert resolved.startswith(tmp_real), f"Resolved path escaped {tmp_real}: {resolved}"


def test_client_id_path_fallback_on_escape():
    """If settings_dir resolves outside /tmp, the fallback kicks in (mirrors daemon_process._run logic)."""
    from pathlib import Path

    client_id = "speaker1"
    safe_id = _sanitize_client_id(client_id)

    # Simulate the actual fallback logic from daemon_process._run (line 504-508)
    settings_dir = "/var/evil"
    resolved = str(Path(settings_dir).resolve())
    tmp_real = str(Path("/tmp").resolve())
    if not resolved.startswith(tmp_real + "/") and resolved != tmp_real:
        settings_dir = f"/tmp/sendspin-{safe_id}"
    assert settings_dir == f"/tmp/sendspin-{safe_id}"

    # Verify safe path is not overridden
    settings_dir_safe = f"/tmp/sendspin-{safe_id}"
    resolved_safe = str(Path(settings_dir_safe).resolve())
    assert resolved_safe.startswith(str(Path("/tmp").resolve()))


def test_filter_supported_daemon_args_kwargs_drops_unknown_fields():
    class FakeDaemonArgs:
        def __init__(self, audio_device, client_id, use_mpris=False):
            pass

    filtered = _filter_supported_daemon_args_kwargs(
        FakeDaemonArgs,
        {
            "audio_device": "default",
            "client_id": "player-1",
            "use_mpris": False,
            "volume_controller": None,
            "use_hardware_volume": False,
        },
    )

    assert filtered == {
        "audio_device": "default",
        "client_id": "player-1",
        "use_mpris": False,
    }


def test_filter_supported_daemon_args_kwargs_preserves_volume_controller():
    """New sendspin >=5.5.0 uses volume_controller kwarg."""

    class FakeDaemonArgs:
        def __init__(self, audio_device, client_id, use_mpris=False, volume_controller=None):
            pass

    filtered = _filter_supported_daemon_args_kwargs(
        FakeDaemonArgs,
        {
            "audio_device": "default",
            "client_id": "player-1",
            "use_mpris": False,
            "volume_controller": None,
        },
    )

    assert filtered == {
        "audio_device": "default",
        "client_id": "player-1",
        "use_mpris": False,
        "volume_controller": None,
    }


def test_filter_supported_daemon_args_kwargs_preserves_legacy_hw_volume():
    """Old sendspin <5.5.0 uses use_hardware_volume kwarg."""

    class FakeDaemonArgs:
        def __init__(self, audio_device, client_id, use_mpris=False, use_hardware_volume=False):
            pass

    filtered = _filter_supported_daemon_args_kwargs(
        FakeDaemonArgs,
        {
            "audio_device": "default",
            "client_id": "player-1",
            "use_mpris": False,
            "use_hardware_volume": False,
        },
    )

    assert filtered["use_hardware_volume"] is False


# ── _emit_status dedup ──────────────────────────────────────────────────


def test_emit_status_dedup(capsys):
    """Identical status dicts should only emit once."""
    status = {"player_name": "test", "connected": False}
    _emit_status(status)
    _emit_status(status)
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["protocol_version"] == IPC_PROTOCOL_VERSION


def test_emit_status_different(capsys):
    """Different status dicts should both emit."""
    _emit_status({"player_name": "a", "connected": False})
    _emit_status({"player_name": "b", "connected": True})
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["player_name"] == "a"
    assert json.loads(lines[1])["player_name"] == "b"


# ── status snapshot (avoids "dict changed size during iteration") ─────────


def test_snapshot_status_returns_independent_copy():
    from sendspin_bridge.services.ipc.daemon_process import _snapshot_status

    src = {"player_name": "x", "volume": 40}
    snap = _snapshot_status(src)
    assert snap == src
    src["volume"] = 99  # mutate source after snapshot
    assert snap["volume"] == 40  # snapshot is decoupled


def test_snapshot_status_returns_a_whole_state():
    """The store answers under its own lock, so there is nothing to retry.

    This replaces a test that pinned the five-attempt retry loop in
    ``_snapshot_status``.  That loop survived "dictionary changed size during
    iteration" rather than preventing it, and a snapshot that did succeed
    could still carry half of a multi-key update.  The race is gone at the
    source, so the workaround it protected has no behaviour left to pin;
    ``test_status_store.py`` covers the guarantee that replaced it.
    """
    from sendspin_bridge.services.ipc.daemon_process import _snapshot_status
    from sendspin_bridge.services.ipc.status_store import StatusStore

    store = StatusStore({"player_name": "x", "connected": True})

    snap = _snapshot_status(store)

    assert snap == {"player_name": "x", "connected": True}
    snap["connected"] = False
    assert store["connected"] is True


def test_emit_status_serializes_a_snapshot(monkeypatch):
    """``_emit_status`` must serialise via ``_snapshot_status`` (a private copy)
    rather than the live dict handed to the sendspin daemon."""
    import sendspin_bridge.services.ipc.daemon_process as dp

    seen = {}
    real = dp._snapshot_status

    def _spy(status):
        seen["called"] = True
        return real(status)

    monkeypatch.setattr(dp, "_snapshot_status", _spy)
    dp._emit_status({"player_name": "x", "connected": True})
    assert seen.get("called") is True


def test_emit_error_structured_envelope(capsys):
    _emit_error("audio_output_missing", "No audio output device found")

    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["type"] == "error"
    assert payload["error_code"] == "audio_output_missing"
    assert payload["message"] == "No audio output device found"
    assert payload["protocol_version"] == IPC_PROTOCOL_VERSION
    assert "at" in payload["details"]


# ── _read_commands integration (async) ───────────────────────────────────


@pytest.mark.asyncio
async def test_read_commands_set_volume():
    """set_volume command should clamp and update daemon bridge_status."""
    daemon = MagicMock()
    daemon._bridge_status = {"volume": 50}
    daemon._notify = MagicMock()
    daemon._client = MagicMock()
    daemon._client.connected = True
    daemon_ref = [daemon]
    stop_event = asyncio.Event()

    # Feed a volume command then EOF
    cmd_line = json.dumps({"cmd": "set_volume", "value": 120, "protocol_version": IPC_PROTOCOL_VERSION}) + "\n"

    async def _fake_connect_read_pipe(protocol_factory, pipe):
        protocol = protocol_factory()
        protocol.connection_made(MagicMock())
        protocol.data_received(cmd_line.encode())
        protocol.eof_received()

    with pytest.MonkeyPatch.context() as mp:
        loop = asyncio.get_running_loop()
        mp.setattr(loop, "connect_read_pipe", _fake_connect_read_pipe)
        await asyncio.wait_for(_read_commands(daemon_ref, stop_event), timeout=2.0)

    assert daemon._bridge_status["volume"] == 100  # clamped
    daemon._notify.assert_called_once()


@pytest.mark.asyncio
async def test_read_commands_set_log_level_valid():
    """Valid log level should be accepted and applied."""
    daemon_ref = []
    stop_event = asyncio.Event()

    cmd_line = json.dumps({"cmd": "set_log_level", "level": "DEBUG"}) + "\n"

    async def _fake_connect_read_pipe(protocol_factory, pipe):
        protocol = protocol_factory()
        protocol.connection_made(MagicMock())
        protocol.data_received(cmd_line.encode())
        protocol.eof_received()

    with pytest.MonkeyPatch.context() as mp:
        loop = asyncio.get_running_loop()
        mp.setattr(loop, "connect_read_pipe", _fake_connect_read_pipe)
        await asyncio.wait_for(_read_commands(daemon_ref, stop_event), timeout=2.0)

    assert logging.getLogger().level == logging.DEBUG


@pytest.mark.asyncio
async def test_read_commands_set_log_level_invalid():
    """Invalid log level should be rejected (logged as warning, not crash)."""
    daemon_ref = []
    stop_event = asyncio.Event()
    logging.getLogger().setLevel(logging.INFO)

    cmd_line = json.dumps({"cmd": "set_log_level", "level": "VERBOSE"}) + "\n"

    async def _fake_connect_read_pipe(protocol_factory, pipe):
        protocol = protocol_factory()
        protocol.connection_made(MagicMock())
        protocol.data_received(cmd_line.encode())
        protocol.eof_received()

    with pytest.MonkeyPatch.context() as mp:
        loop = asyncio.get_running_loop()
        mp.setattr(loop, "connect_read_pipe", _fake_connect_read_pipe)
        await asyncio.wait_for(_read_commands(daemon_ref, stop_event), timeout=2.0)

    # Level should remain unchanged
    assert logging.getLogger().level == logging.INFO


@pytest.mark.asyncio
async def test_read_commands_invalid_volume_no_crash():
    """Non-numeric volume value should be logged, not crash the reader."""
    daemon = MagicMock()
    daemon._bridge_status = {"volume": 50}
    daemon._client = MagicMock()
    daemon._client.connected = True
    daemon_ref = [daemon]
    stop_event = asyncio.Event()

    cmd_line = json.dumps({"cmd": "set_volume", "value": "loud"}) + "\n"

    async def _fake_connect_read_pipe(protocol_factory, pipe):
        protocol = protocol_factory()
        protocol.connection_made(MagicMock())
        protocol.data_received(cmd_line.encode())
        protocol.eof_received()

    with pytest.MonkeyPatch.context() as mp:
        loop = asyncio.get_running_loop()
        mp.setattr(loop, "connect_read_pipe", _fake_connect_read_pipe)
        # Should complete without raising
        await asyncio.wait_for(_read_commands(daemon_ref, stop_event), timeout=2.0)

    # Volume should remain unchanged
    assert daemon._bridge_status["volume"] == 50


# ── set_static_delay_ms IPC branch (issue #237) ──────────────────────────


def _make_static_delay_daemon(*, connected: bool = True, setter=None, raise_on_setter: bool = False):
    """Build a MagicMock daemon for set_static_delay_ms tests.

    The local IPC path calls daemon._client.set_output_delay_ms(N) and then,
    on success, awaits daemon._client.send_player_state(...). Tests assert
    against the mocked client.
    """

    class _AsyncMock:
        def __init__(self):
            self.calls: list[dict] = []

        async def __call__(self, **kwargs):
            self.calls.append(kwargs)

    if setter is None:
        applied: list[float] = []

        def _setter(value):
            if raise_on_setter:
                raise RuntimeError("simulated setter failure")
            applied.append(value)

        setter = _setter
        applied_ref = applied
    else:
        applied_ref = []

    send_state = _AsyncMock()
    daemon = MagicMock()
    daemon._client = SimpleNamespace(
        connected=connected,
        set_output_delay_ms=setter,
        send_player_state=send_state,
    )
    daemon._audio_handler = SimpleNamespace(volume=42, muted=False)
    daemon._volume = 42
    daemon._muted = False
    daemon._last_player_state = "synchronized-sentinel"
    daemon._static_delay_ms = 0.0
    daemon._bridge_status = {"static_delay_ms": 300}
    daemon._notify = MagicMock()
    return daemon, send_state, applied_ref


async def _run_one_command(daemon, cmd_payload):
    daemon_ref = [daemon]
    stop_event = asyncio.Event()
    cmd_line = json.dumps(cmd_payload) + "\n"

    async def _fake_connect_read_pipe(protocol_factory, pipe):
        protocol = protocol_factory()
        protocol.connection_made(MagicMock())
        protocol.data_received(cmd_line.encode())
        protocol.eof_received()

    with pytest.MonkeyPatch.context() as mp:
        loop = asyncio.get_running_loop()
        mp.setattr(loop, "connect_read_pipe", _fake_connect_read_pipe)
        await asyncio.wait_for(_read_commands(daemon_ref, stop_event), timeout=2.0)


@pytest.mark.asyncio
async def test_read_commands_set_static_delay_applies_and_pushes_to_ma():
    """Happy path: setter applies, daemon caches new value, send_player_state pushes to MA."""
    daemon, send_state, applied = _make_static_delay_daemon(connected=True)

    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": 750})

    assert applied == [750.0]
    assert daemon._static_delay_ms == 750.0
    assert daemon._bridge_status["static_delay_ms"] == 750
    daemon._notify.assert_called_once_with()
    assert len(send_state.calls) == 1
    pushed = send_state.calls[0]
    assert pushed["volume"] == 42
    assert pushed["muted"] is False
    assert pushed.get("available") is True or pushed.get("state") == "synchronized-sentinel"


@pytest.mark.asyncio
async def test_read_commands_set_static_delay_clamps_above_5000():
    daemon, send_state, applied = _make_static_delay_daemon(connected=True)
    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": 9999})
    assert applied == [5000.0]
    assert daemon._static_delay_ms == 5000.0
    assert len(send_state.calls) == 1


@pytest.mark.asyncio
async def test_read_commands_set_static_delay_clamps_below_zero():
    daemon, send_state, applied = _make_static_delay_daemon(connected=True)
    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": -250})
    assert applied == [0.0]
    assert daemon._static_delay_ms == 0.0
    assert len(send_state.calls) == 1


@pytest.mark.asyncio
async def test_read_commands_set_static_delay_skips_push_when_disconnected():
    """If the aiosendspin client isn't connected, no client/state push is attempted."""
    daemon, send_state, applied = _make_static_delay_daemon(connected=False)

    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": 500})

    # Local apply still happens (so subsequent reconnect picks it up via the cache)
    assert applied == [500.0]
    assert daemon._static_delay_ms == 500.0
    # but the bridge→MA push is gated on connected=True
    assert send_state.calls == []


@pytest.mark.asyncio
async def test_read_commands_set_static_delay_skips_cache_when_setter_raises():
    """Regression: a failed apply must NOT update daemon._static_delay_ms.

    The cache feeds _create_client(self._static_delay_ms) on the next server
    reconnect; updating it after a failed apply would silently retry the broken
    value across reconnects, contradicting the "failed" log line.
    """
    daemon, send_state, _applied = _make_static_delay_daemon(connected=True, raise_on_setter=True)

    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": 600})

    # Cache untouched — next reconnect uses the prior value, not the failed one.
    assert daemon._static_delay_ms == 0.0
    assert daemon._bridge_status["static_delay_ms"] == 300
    daemon._notify.assert_not_called()
    # And MA isn't told about a value the local setter rejected.
    assert send_state.calls == []


@pytest.mark.asyncio
async def test_read_commands_set_static_delay_skips_cache_when_setter_unsupported():
    """Older sendspin without set_static_delay_ms must not poison the cache.

    Logged as 'not supported — value ignored'; reconnects rebuild the same
    incompatible client, so caching the user's value would just re-emit the
    same warning forever. Keep the cache stable instead.
    """
    daemon = MagicMock()
    daemon._client = SimpleNamespace(connected=True)  # no set_output_delay_ms attribute
    daemon._audio_handler = SimpleNamespace(volume=42, muted=False)
    daemon._last_player_state = "synchronized-sentinel"
    daemon._static_delay_ms = 100.0  # prior value

    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": 800})

    assert daemon._static_delay_ms == 100.0  # untouched


@pytest.mark.asyncio
async def test_read_commands_set_static_delay_invalid_value_no_crash_no_push():
    """Non-numeric value should warn + skip; no setter, no push, no cache write."""
    daemon, send_state, applied = _make_static_delay_daemon(connected=True)

    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": "loud"})

    assert applied == []
    assert send_state.calls == []
    assert daemon._static_delay_ms == 0.0  # untouched


@pytest.mark.asyncio
async def test_read_commands_set_static_delay_falls_back_when_state_attr_missing(monkeypatch):
    """Older daemon instances without _last_player_state still emit a SYNCHRONIZED push.

    Uses monkeypatch.setattr so the PlayerStateType stub mutation is reverted
    automatically after the test — the aiosendspin.models.types MagicMock is
    shared across the entire test suite, so leaking attributes here would
    make later tests order-dependent.
    """
    daemon, send_state, applied = _make_static_delay_daemon(connected=True)
    # Simulate an old daemon that hasn't been initialised with the attribute.
    del daemon._last_player_state

    fake_pst = SimpleNamespace(SYNCHRONIZED="synchronized-fallback")
    monkeypatch.setattr(
        sys.modules["aiosendspin.models.types"],
        "PlayerStateType",
        fake_pst,
        raising=False,
    )

    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": 300})

    assert applied == [300.0]
    assert len(send_state.calls) == 1
    pushed = send_state.calls[0]
    assert pushed.get("available") is True or pushed.get("state") == "synchronized-fallback"


# ── transport IPC parametric coverage (Track 2B controller audit) ─────────


def _stub_media_command(monkeypatch):
    """Provide a real-enum-shaped MediaCommand stub for the transport handler.

    The daemon's transport branch does
        ``_TRANSPORT_MAP = {mc.value: mc for mc in MediaCommand}``
    so the stub must be iterable with ``.value`` per entry. The bare MagicMock
    from the module-level stub block is neither.
    """
    from enum import Enum

    class FakeMediaCommand(str, Enum):
        PLAY = "play"
        PAUSE = "pause"
        STOP = "stop"
        NEXT = "next"
        PREVIOUS = "previous"
        VOLUME = "volume"
        MUTE = "mute"
        REPEAT_OFF = "repeat_off"
        REPEAT_ONE = "repeat_one"
        REPEAT_ALL = "repeat_all"
        SHUFFLE = "shuffle"
        UNSHUFFLE = "unshuffle"
        SEEK = "seek"
        SEEK_RELATIVE = "seek_relative"

    monkeypatch.setattr(
        sys.modules["aiosendspin.models.types"],
        "MediaCommand",
        FakeMediaCommand,
        raising=False,
    )
    return FakeMediaCommand


def _make_transport_daemon():
    """Build a daemon mock whose send_group_command captures call args.

    The dispatcher fires the coroutine via ``asyncio.ensure_future``, so the
    coroutine body may not run before the test asserts. We record args at
    sync call time (when ``ensure_future(send_group_command(...))`` evaluates
    the inner expression) and return a no-op coroutine — that way the call
    is observable the moment the dispatcher reaches it.
    """

    class _CapturingCallable:
        def __init__(self):
            self.calls: list[tuple[object, dict]] = []

        def __call__(self, mc, **kwargs):
            self.calls.append((mc, dict(kwargs)))

            async def _noop():
                return None

            return _noop()

    send_group = _CapturingCallable()
    daemon = MagicMock()
    daemon._client = SimpleNamespace(connected=True, send_group_command=send_group)
    return daemon, send_group


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action",
    [
        "play",
        "pause",
        "stop",
        "next",
        "previous",
        "repeat_off",
        "repeat_one",
        "repeat_all",
        "shuffle",
        "unshuffle",
    ],
)
async def test_read_commands_transport_dispatches_all_media_commands(monkeypatch, action):
    """Track 2B audit: every MediaCommand value MA's SUPPORTED_GROUP_COMMANDS
    advertises must round-trip through the transport IPC handler.

    Locks in the wiring so a future refactor of `_TRANSPORT_MAP` doesn't
    silently drop a command MA's group UI relies on.
    """
    fake_mc = _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await _run_one_command(daemon, {"cmd": "transport", "action": action})

    assert len(send_group.calls) == 1, f"action={action!r} did not dispatch"
    dispatched_mc, kwargs = send_group.calls[0]
    assert dispatched_mc == fake_mc(action)
    # Pure transport actions don't pass volume/mute kwargs.
    assert kwargs == {}


@pytest.mark.asyncio
async def test_read_commands_transport_volume_passes_clamped_value(monkeypatch):
    fake_mc = _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await _run_one_command(daemon, {"cmd": "transport", "action": "volume", "value": 150})

    assert len(send_group.calls) == 1
    dispatched_mc, kwargs = send_group.calls[0]
    assert dispatched_mc == fake_mc.VOLUME
    assert kwargs == {"volume": 100}  # clamped from 150


@pytest.mark.asyncio
async def test_read_commands_transport_mute_passes_bool(monkeypatch):
    fake_mc = _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await _run_one_command(daemon, {"cmd": "transport", "action": "mute", "value": True})

    assert len(send_group.calls) == 1
    dispatched_mc, kwargs = send_group.calls[0]
    assert dispatched_mc == fake_mc.MUTE
    assert kwargs == {"mute": True}


@pytest.mark.asyncio
async def test_read_commands_transport_seek_passes_position_ms(monkeypatch):
    fake_mc = _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await _run_one_command(daemon, {"cmd": "transport", "action": "seek", "value": 61500})

    assert len(send_group.calls) == 1
    dispatched_mc, kwargs = send_group.calls[0]
    assert dispatched_mc == fake_mc.SEEK
    assert kwargs == {"position_ms": 61500}


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [None, -1, "soon"])
async def test_read_commands_transport_seek_without_a_valid_position_is_skipped(monkeypatch, value):
    _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await _run_one_command(daemon, {"cmd": "transport", "action": "seek", "value": value})

    assert send_group.calls == []


@pytest.mark.asyncio
async def test_read_commands_transport_unknown_action_no_dispatch(monkeypatch):
    """Unknown action must warn + skip; no crash, no spurious dispatch."""
    _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await _run_one_command(daemon, {"cmd": "transport", "action": "fast_forward"})

    assert send_group.calls == []


@pytest.mark.asyncio
async def test_read_commands_transport_ignored_when_client_disconnected(monkeypatch):
    """No dispatch attempted if the aiosendspin client isn't connected — the
    transport handler short-circuits with a 'client not connected' warning."""
    _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()
    daemon._client = SimpleNamespace(connected=False, send_group_command=send_group)

    await _run_one_command(daemon, {"cmd": "transport", "action": "play"})

    assert send_group.calls == []


# ---------------------------------------------------------------------------
# Unknown and unusable commands are reported, not swallowed
# ---------------------------------------------------------------------------


async def _drive_commands(lines: list[str], daemon_ref=None):
    """Feed *lines* to the daemon's command reader and return."""
    stop_event = asyncio.Event()
    payload = "".join(line + "\n" for line in lines)

    async def _fake_connect_read_pipe(protocol_factory, pipe):
        protocol = protocol_factory()
        protocol.connection_made(MagicMock())
        protocol.data_received(payload.encode())
        protocol.eof_received()

    with pytest.MonkeyPatch.context() as mp:
        loop = asyncio.get_running_loop()
        mp.setattr(loop, "connect_read_pipe", _fake_connect_read_pipe)
        await asyncio.wait_for(_read_commands(daemon_ref if daemon_ref is not None else [], stop_event), timeout=2.0)


@pytest.mark.asyncio
async def test_unknown_command_emits_an_error_envelope(capsys):
    """A verb this build does not implement must not vanish silently."""
    await _drive_commands([json.dumps({"cmd": "self_destruct"})])

    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    errors = [json.loads(line) for line in lines if json.loads(line).get("type") == "error"]
    assert errors, "unknown command produced no error envelope"
    assert errors[0]["error_code"] == "unknown_command"
    assert "self_destruct" in errors[0]["message"]


@pytest.mark.asyncio
async def test_an_unusable_payload_emits_an_error_envelope(capsys):
    await _drive_commands([json.dumps({"cmd": "set_volume", "value": "loud"})])

    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    errors = [json.loads(line) for line in lines if json.loads(line).get("type") == "error"]
    assert errors, "an unusable payload produced no error envelope"
    assert errors[0]["error_code"] == "invalid_command"


@pytest.mark.asyncio
async def test_a_rejected_command_does_not_stop_the_reader(capsys):
    """The command after a bad one must still be honoured."""
    daemon = MagicMock()
    daemon._bridge_status = {"volume": 50}
    daemon._notify = MagicMock()
    daemon._client = MagicMock()
    daemon._client.connected = True

    await _drive_commands(
        [
            json.dumps({"cmd": "self_destruct"}),
            json.dumps({"cmd": "set_volume", "value": 42}),
        ],
        daemon_ref=[daemon],
    )

    assert daemon._bridge_status["volume"] == 42


# ---------------------------------------------------------------------------
# Protocol handshake
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_passes_pairing_requirement_into_daemon_args(monkeypatch):
    captured = {}

    class _PastDaemonArgs(BaseException):
        pass

    class _ProbeArgs(SimpleNamespace):
        def __init__(self, **kwargs):
            captured.update(kwargs)
            super().__init__(**kwargs)

    def _stop_after_args(*_args, **_kwargs):
        raise _PastDaemonArgs

    import sendspin_bridge.services.ipc.bridge_daemon as bridge_daemon_mod

    monkeypatch.setattr(bridge_daemon_mod, "DaemonArgs", _ProbeArgs)
    monkeypatch.setattr(bridge_daemon_mod, "BridgeDaemon", _stop_after_args)

    with pytest.raises(_PastDaemonArgs):
        await _run(
            {
                "player_name": "TestSpeaker",
                "client_id": "test",
                "listen_port": 8927,
                "url": "ws://ma:8927",
                "require_pairing": True,
            }
        )

    assert captured["require_pairing"] is True


@pytest.mark.asyncio
async def test_run_hands_the_own_server_to_the_daemon(monkeypatch):
    captured = {}

    class _Stop(BaseException):
        pass

    def _daemon(*_args, **kwargs):
        captured.update(kwargs)
        raise _Stop

    import sendspin_bridge.services.ipc.bridge_daemon as bridge_daemon_mod

    monkeypatch.setattr(bridge_daemon_mod, "DaemonArgs", lambda **kw: SimpleNamespace(**kw))
    monkeypatch.setattr(bridge_daemon_mod, "BridgeDaemon", _daemon)

    with pytest.raises(_Stop):
        await _run(
            {
                "player_name": "TestSpeaker",
                "client_id": "test",
                "listen_port": 8927,
                "own_server": {"hosts": ["192.168.10.10"], "server_ids": [], "name": None},
                "own_server_only": False,
            }
        )

    assert captured["own_server"].hosts == {"192.168.10.10"}
    assert captured["own_server_only"] is False


@pytest.mark.asyncio
async def test_run_cancels_listener_daemon_when_stop_command_arrives(monkeypatch):
    """IPC stop must cancel the daemon's otherwise-infinite listener task."""
    import sendspin_bridge.services.ipc.daemon_process as daemon_process_mod

    cancelled = asyncio.Event()
    cleaned_up = asyncio.Event()

    class _ListenerDaemon:
        def __init__(self, *_args, **_kwargs):
            self._audio_handler = None
            self._client = None

        async def run(self):
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise
            finally:
                cleaned_up.set()

        async def _connection_watchdog(self):
            await asyncio.Event().wait()

    async def _stop_command(_daemon_ref, stop_event, **_kwargs):
        stop_event.set()

    monkeypatch.setattr(
        sys.modules["sendspin_bridge.services.ipc.bridge_daemon"],
        "BridgeDaemon",
        _ListenerDaemon,
        raising=False,
    )
    monkeypatch.setattr(daemon_process_mod, "_read_commands", _stop_command)

    await asyncio.wait_for(
        _run({"player_name": "TestSpeaker", "client_id": "test", "listen_port": 8927, "url": "ws://ma:8927"}),
        timeout=1,
    )

    assert cancelled.is_set()
    assert cleaned_up.is_set()


@pytest.mark.asyncio
async def test_an_incompatible_protocol_version_refuses_to_start(capsys):
    """A daemon that cannot honour the parent's contract must say so and exit.

    Version was logged and ignored, so a mixed-version pair ran on with a
    contract neither side had agreed to — the failure surfaced later as
    commands that quietly did nothing.
    """
    params = {
        "player_name": "TestSpeaker",
        "client_id": "test",
        "listen_port": 8927,
        "url": "ws://ma:8927",
        IPC_PROTOCOL_VERSION_KEY: IPC_PROTOCOL_VERSION + 1,
    }

    with pytest.raises(SystemExit) as excinfo:
        await _run(params)

    assert excinfo.value.code != 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    errors = [json.loads(line) for line in lines if json.loads(line).get("type") == "error"]
    assert errors, "the daemon exited without reporting why"
    assert errors[0]["error_code"] == "incompatible_protocol_version"
    assert str(IPC_PROTOCOL_VERSION) in errors[0]["message"]


@pytest.mark.asyncio
async def test_a_missing_protocol_version_is_still_accepted(monkeypatch, capsys):
    """An older parent that never sends the key stays compatible."""

    class _PastTheHandshake(BaseException):
        """Not an Exception: the daemon catches RuntimeError from this probe."""

    def _stop_after_handshake(*_args, **_kwargs):
        raise _PastTheHandshake

    import sendspin_bridge.services.ipc.bridge_daemon as bridge_daemon_mod

    monkeypatch.setattr(bridge_daemon_mod, "BridgeDaemon", _stop_after_handshake)

    with pytest.raises(_PastTheHandshake):
        await _run({"player_name": "TestSpeaker", "client_id": "test", "listen_port": 8927, "url": "ws://ma:8927"})

    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    errors = [json.loads(line) for line in lines if json.loads(line).get("type") == "error"]
    assert not errors


@pytest.mark.asyncio
async def test_read_commands_reconnect_says_goodbye_with_restart():
    """The reconnect verb exists to come straight back (stale metadata refresh,
    #477). Saying goodbye with ``shutdown`` made Music Assistant stop dialling
    the client, so the "reconnect" cut the speaker off for good."""
    from aiosendspin.models.types import GoodbyeReason

    import sendspin_bridge.services.ipc.daemon_process as dp

    disconnect = AsyncMock()
    daemon = SimpleNamespace(_client=SimpleNamespace(disconnect=disconnect))

    await _run_one_command(daemon, {"cmd": "reconnect", "delay": 0})
    if dp._background_tasks:
        await asyncio.wait_for(asyncio.gather(*tuple(dp._background_tasks), return_exceptions=True), timeout=2.0)

    disconnect.assert_awaited_once_with(GoodbyeReason.RESTART)


@pytest.mark.asyncio
async def test_read_commands_set_static_delay_resyncs_the_player_once(tmp_path, monkeypatch):
    """A delay set on the bridge (its UI or API) must resync the player just
    like one pushed by Music Assistant; repeating the value must not."""
    import sendspin_bridge.services.ipc.bridge_daemon as bridge_daemon_module
    from sendspin_bridge.services.ipc.bridge_daemon import BridgeDaemon, DaemonArgs

    monkeypatch.setattr(bridge_daemon_module, "_DELAY_RESYNC_QUIET_S", 0.02)
    args = DaemonArgs(client_id="legacy-id", client_name="Speaker", identity_path=str(tmp_path / "identity.key"))
    daemon = BridgeDaemon(args, {}, None)
    daemon._player = MagicMock()
    await daemon._load_identity_and_pairing_store()
    daemon._client = daemon._create_client(0.0)

    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": 40})
    await _run_one_command(daemon, {"cmd": "set_static_delay_ms", "value": 40})
    await asyncio.sleep(0.1)

    daemon._player.resync.assert_called_once_with(-40_000)
    assert daemon._bridge_status["static_delay_ms"] == 40
