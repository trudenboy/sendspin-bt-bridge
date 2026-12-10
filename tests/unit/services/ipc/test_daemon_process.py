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
    "sendspin_bridge.services.audio.pulse",
]

for _mod in _STUB_MODULES:
    if _mod not in sys.modules:
        sys.modules[_mod] = MagicMock()

from sendspin_bridge.services.ipc.bridge_daemon import (  # noqa: E402
    BridgeDaemon,
    _log_command_task_result,
)
from sendspin_bridge.services.ipc.commands import (  # noqa: E402
    VALID_LOG_LEVELS,
    Command,
    Reconnect,
    SetStaticDelayMs,
    SetVolume,
    Transport,
)
from sendspin_bridge.services.ipc.daemon_process import (  # noqa: E402
    _emit_error,
    _emit_status,
    _filter_supported_daemon_args_kwargs,
    _read_commands,
    _record_reanchor_status,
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
    daemon = BridgeDaemon.__new__(BridgeDaemon)
    daemon._audio_handler = audio
    daemon._observed_reanchor_marker_us = None

    observed, sync_error_ms = daemon.observe_reanchor()
    assert observed is True
    assert sync_error_ms == 640.0
    _record_reanchor_status(status, sync_error_ms=sync_error_ms)

    assert daemon.observe_reanchor() == (False, None)
    assert status["reanchor_count"] == 1
    assert status["last_sync_error_ms"] == 640.0


def test_background_task_callback_ignores_cancelled_task():
    task = MagicMock()
    task.cancelled.return_value = True

    _log_command_task_result(task, "reconnect")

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
    daemon = SimpleNamespace(
        playout_enabled=False,
        read_playout_snapshot=lambda: None,
        collect_timing_snapshot=lambda: telemetry.collect_timing_snapshot(object(), object()),
        observe_reanchor=lambda: (False, None),
    )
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
        assert level in VALID_LOG_LEVELS


def test_set_log_level_invalid():
    for bad in ("VERBOSE", "TRACE", "quiet", ""):
        assert bad not in VALID_LOG_LEVELS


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


# ── _read_commands pipe/framing integration (async) ──────────────────────


class _RecordingCommandDaemon:
    def __init__(self) -> None:
        self.commands: list[tuple[Command, str | None]] = []

    async def handle_command(self, cmd: Command, *, default_sink: str | None = None) -> None:
        self.commands.append((cmd, default_sink))


@pytest.mark.asyncio
async def test_read_commands_delegates_decoded_command_and_default_sink():
    """Valid pipe commands decode to typed Command objects and delegate to daemon.handle_command."""
    daemon = _RecordingCommandDaemon()
    stop_event = asyncio.Event()
    cmd_line = json.dumps({"cmd": "set_volume", "value": 120, "protocol_version": IPC_PROTOCOL_VERSION}) + "\n"

    await _drive_commands([cmd_line.strip()], daemon_ref=[daemon], stop_event=stop_event, bt_sink_name="bluez_sink.x")

    assert daemon.commands == [(SetVolume(value=100), "bluez_sink.x")]
    assert not stop_event.is_set()


@pytest.mark.asyncio
async def test_read_commands_stop_sets_stop_event():
    """Stop command terminates the subprocess loop without delegating to BridgeDaemon."""
    daemon = _RecordingCommandDaemon()
    stop_event = asyncio.Event()

    await _drive_commands([json.dumps({"cmd": "stop"})], daemon_ref=[daemon], stop_event=stop_event)

    assert stop_event.is_set()
    assert daemon.commands == []


@pytest.mark.asyncio
async def test_read_commands_set_log_level_valid():
    """Valid log level should be accepted and applied."""
    stop_event = asyncio.Event()

    await _drive_commands([json.dumps({"cmd": "set_log_level", "level": "DEBUG"})], stop_event=stop_event)

    assert logging.getLogger().level == logging.DEBUG


@pytest.mark.asyncio
async def test_read_commands_set_log_level_invalid():
    """Invalid log level should be rejected (emits error, leaves level unchanged)."""
    logging.getLogger().setLevel(logging.INFO)

    await _drive_commands([json.dumps({"cmd": "set_log_level", "level": "VERBOSE"})])

    assert logging.getLogger().level == logging.INFO


# ── BridgeDaemon.handle_command tests ─────────────────────────────────────


def _make_command_daemon(
    *,
    client: object | None = None,
    bridge_status: dict | None = None,
    notify=None,
) -> BridgeDaemon:
    daemon = BridgeDaemon.__new__(BridgeDaemon)
    daemon._client = client
    daemon._bridge_status = bridge_status if bridge_status is not None else {}
    daemon._on_status_change = notify
    daemon._volume = 100
    daemon._muted = False
    daemon._static_delay_ms = 0.0
    daemon._required_lead_time_ms = 0.0
    daemon._min_buffer_ms = 0.0
    daemon._sink_lookahead_ms = None
    daemon._delay_resync_handle = None
    daemon._player = None
    daemon._audio_handler = None
    daemon._volume_controller = None
    daemon._warm_hold_seconds = 30
    daemon._measurement_mode = False
    daemon._warm_hold_active = False
    daemon._observed_reanchor_marker_us = None
    daemon._command_tasks = set()
    daemon._warned_lead_budget = False
    daemon._args = SimpleNamespace(playout_mode="off", pulse_latency_msec=200, volume_controller="sendspin")
    return daemon


@pytest.mark.asyncio
async def test_handle_command_set_volume_updates_status_and_applies_volume():
    notify = MagicMock()
    daemon = _make_command_daemon(
        client=SimpleNamespace(connected=True),
        bridge_status={"volume": 50},
        notify=notify,
    )
    daemon.apply_bridge_volume = MagicMock()  # type: ignore[method-assign]

    await daemon.handle_command(SetVolume(value=80))

    assert daemon._bridge_status["volume"] == 80
    notify.assert_called_once()
    daemon.apply_bridge_volume.assert_called_once_with(volume=80)


def _make_static_delay_daemon(*, connected: bool = True, setter=None, raise_on_setter: bool = False):
    """Build a BridgeDaemon for set_static_delay_ms tests."""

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
    notify = MagicMock()
    client = SimpleNamespace(
        connected=connected,
        set_output_delay_ms=setter,
        send_player_state=send_state,
    )
    daemon = _make_command_daemon(
        client=client,
        bridge_status={"static_delay_ms": 300},
        notify=notify,
    )
    daemon._volume = 42
    daemon._muted = False
    return daemon, send_state, applied_ref, notify


@pytest.mark.asyncio
async def test_handle_command_set_static_delay_applies_and_pushes_to_ma():
    """Happy path: setter applies, daemon caches new value, send_player_state pushes to MA."""
    daemon, send_state, applied, notify = _make_static_delay_daemon(connected=True)

    await daemon.handle_command(SetStaticDelayMs(value=750))

    assert applied == [750.0]
    assert daemon._static_delay_ms == 750.0
    assert daemon._bridge_status["static_delay_ms"] == 750
    notify.assert_called_once_with()
    assert len(send_state.calls) == 1
    pushed = send_state.calls[0]
    assert pushed["volume"] == 42
    assert pushed["muted"] is False
    assert pushed["available"] is True


@pytest.mark.asyncio
async def test_handle_command_set_static_delay_clamps_above_5000():
    daemon, send_state, applied, _notify = _make_static_delay_daemon(connected=True)
    await daemon.handle_command(SetStaticDelayMs(value=9999))
    assert applied == [5000.0]
    assert daemon._static_delay_ms == 5000.0
    assert len(send_state.calls) == 1


@pytest.mark.asyncio
async def test_handle_command_set_static_delay_clamps_below_zero():
    daemon, send_state, applied, _notify = _make_static_delay_daemon(connected=True)
    await daemon.handle_command(SetStaticDelayMs(value=-250))
    assert applied == [0.0]
    assert daemon._static_delay_ms == 0.0
    assert len(send_state.calls) == 1


@pytest.mark.asyncio
async def test_handle_command_set_static_delay_skips_push_when_disconnected():
    """If the aiosendspin client isn't connected, no client/state push is attempted."""
    daemon, send_state, applied, _notify = _make_static_delay_daemon(connected=False)

    await daemon.handle_command(SetStaticDelayMs(value=500))

    assert applied == [500.0]
    assert daemon._static_delay_ms == 500.0
    assert send_state.calls == []


@pytest.mark.asyncio
async def test_handle_command_set_static_delay_skips_cache_when_setter_raises():
    """Regression: a failed apply must NOT update daemon._static_delay_ms."""
    daemon, send_state, _applied, notify = _make_static_delay_daemon(connected=True, raise_on_setter=True)

    await daemon.handle_command(SetStaticDelayMs(value=600))

    assert daemon._static_delay_ms == 0.0
    assert daemon._bridge_status["static_delay_ms"] == 300
    notify.assert_not_called()
    assert send_state.calls == []


@pytest.mark.asyncio
async def test_handle_command_set_static_delay_skips_cache_when_setter_unsupported():
    """Older sendspin without set_output_delay_ms must not poison the cache."""
    daemon = _make_command_daemon(client=SimpleNamespace(connected=True))
    daemon._static_delay_ms = 100.0

    await daemon.handle_command(SetStaticDelayMs(value=800))

    assert daemon._static_delay_ms == 100.0


# ── transport IPC parametric coverage (Track 2B controller audit) ─────────


def _stub_media_command(monkeypatch):
    """Provide a real-enum-shaped MediaCommand stub for the transport handler."""
    from enum import Enum

    import aiosendspin.models.types as aiosendspin_types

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

    monkeypatch.setattr(aiosendspin_types, "MediaCommand", FakeMediaCommand, raising=False)
    return FakeMediaCommand


def _make_transport_daemon():
    """Build a BridgeDaemon whose send_group_command captures call args."""

    class _CapturingCallable:
        def __init__(self):
            self.calls: list[tuple[object, dict]] = []

        def __call__(self, mc, **kwargs):
            self.calls.append((mc, dict(kwargs)))

            async def _noop():
                return None

            return _noop()

    send_group = _CapturingCallable()
    daemon = _make_command_daemon(client=SimpleNamespace(connected=True, send_group_command=send_group))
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
async def test_handle_command_transport_dispatches_all_media_commands(monkeypatch, action):
    """Track 2B audit: every MediaCommand value must dispatch through handle_command."""
    fake_mc = _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await daemon.handle_command(Transport(action=action))

    assert len(send_group.calls) == 1, f"action={action!r} did not dispatch"
    dispatched_mc, kwargs = send_group.calls[0]
    assert dispatched_mc == fake_mc(action)
    assert kwargs == {}


@pytest.mark.asyncio
async def test_handle_command_transport_volume_passes_clamped_value(monkeypatch):
    fake_mc = _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await daemon.handle_command(Transport(action="volume", value=150))

    assert len(send_group.calls) == 1
    dispatched_mc, kwargs = send_group.calls[0]
    assert dispatched_mc == fake_mc.VOLUME
    assert kwargs == {"volume": 100}


@pytest.mark.asyncio
async def test_handle_command_transport_mute_passes_bool(monkeypatch):
    fake_mc = _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await daemon.handle_command(Transport(action="mute", value=True))

    assert len(send_group.calls) == 1
    dispatched_mc, kwargs = send_group.calls[0]
    assert dispatched_mc == fake_mc.MUTE
    assert kwargs == {"mute": True}


@pytest.mark.asyncio
async def test_handle_command_transport_seek_passes_position_ms(monkeypatch):
    fake_mc = _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await daemon.handle_command(Transport(action="seek", value=61500))

    assert len(send_group.calls) == 1
    dispatched_mc, kwargs = send_group.calls[0]
    assert dispatched_mc == fake_mc.SEEK
    assert kwargs == {"position_ms": 61500}


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [None, -1, "soon"])
async def test_handle_command_transport_seek_without_a_valid_position_is_skipped(monkeypatch, value):
    _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await daemon.handle_command(Transport(action="seek", value=value))

    assert send_group.calls == []


@pytest.mark.asyncio
async def test_handle_command_transport_unknown_action_no_dispatch(monkeypatch):
    """Unknown action must warn + skip; no crash, no spurious dispatch."""
    _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()

    await daemon.handle_command(Transport(action="fast_forward"))

    assert send_group.calls == []


@pytest.mark.asyncio
async def test_handle_command_transport_ignored_when_client_disconnected(monkeypatch):
    """No dispatch attempted if the aiosendspin client isn't connected."""
    _stub_media_command(monkeypatch)
    daemon, send_group = _make_transport_daemon()
    daemon._client = SimpleNamespace(connected=False, send_group_command=send_group)

    await daemon.handle_command(Transport(action="play"))

    assert send_group.calls == []


# ---------------------------------------------------------------------------
# Unknown and unusable commands are reported, not swallowed
# ---------------------------------------------------------------------------


async def _drive_commands(
    lines: list[str],
    daemon_ref=None,
    *,
    stop_event: asyncio.Event | None = None,
    bt_sink_name: str | None = None,
):
    """Feed *lines* to the daemon's command reader and return."""
    if stop_event is None:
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
        await asyncio.wait_for(
            _read_commands(daemon_ref if daemon_ref is not None else [], stop_event, bt_sink_name=bt_sink_name),
            timeout=2.0,
        )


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
    daemon = _RecordingCommandDaemon()

    await _drive_commands(
        [
            json.dumps({"cmd": "self_destruct"}),
            json.dumps({"cmd": "set_volume", "value": 42}),
        ],
        daemon_ref=[daemon],
    )

    assert daemon.commands == [(SetVolume(value=42), None)]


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
        playout_enabled = False

        def __init__(self, *_args, **_kwargs):
            self._audio_handler = None
            self._client = None

        def read_playout_snapshot(self):
            return None

        def collect_timing_snapshot(self):
            return None

        def observe_reanchor(self):
            return (False, None)

        def cancel_command_tasks(self):
            return None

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
async def test_handle_command_reconnect_says_goodbye_with_restart():
    """The reconnect verb exists to come straight back (stale metadata refresh, #477)."""
    from aiosendspin.models.types import GoodbyeReason

    disconnect = AsyncMock()
    daemon = _make_command_daemon(client=SimpleNamespace(disconnect=disconnect))

    await daemon.handle_command(Reconnect(delay_s=0.0))
    if daemon._command_tasks:
        await asyncio.wait_for(asyncio.gather(*tuple(daemon._command_tasks), return_exceptions=True), timeout=2.0)

    disconnect.assert_awaited_once_with(GoodbyeReason.RESTART)


@pytest.mark.asyncio
async def test_handle_command_set_static_delay_resyncs_the_player_once(tmp_path, monkeypatch):
    """A delay set on the bridge (its UI or API) must resync the player just
    like one pushed by Music Assistant; repeating the value must not."""
    import sendspin_bridge.services.ipc.bridge_daemon as bridge_daemon_module
    from sendspin_bridge.services.ipc.bridge_daemon import DaemonArgs

    monkeypatch.setattr(bridge_daemon_module, "_DELAY_RESYNC_QUIET_S", 0.02)
    args = DaemonArgs(client_id="legacy-id", client_name="Speaker", identity_path=str(tmp_path / "identity.key"))
    daemon = BridgeDaemon(args, {}, None)
    daemon._player = MagicMock()
    await daemon._load_identity_and_pairing_store()
    daemon._client = daemon._create_client(0.0)

    await daemon.handle_command(SetStaticDelayMs(value=40))
    await daemon.handle_command(SetStaticDelayMs(value=40))
    await asyncio.sleep(0.1)

    daemon._player.resync.assert_called_once_with(-40_000)
    assert daemon._bridge_status["static_delay_ms"] == 40
