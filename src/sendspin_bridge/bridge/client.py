#!/usr/bin/env python3
"""
Sendspin Client with Bluetooth Management
Runs the sendspin CLI player with Bluetooth speaker management
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import math
import os
import random
import socket
import struct
import sys
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import concurrent.futures

from sendspin_bridge.bluetooth.adapter_session import LinkState, bt_executor
from sendspin_bridge.bluetooth.manager import BluetoothManager
from sendspin_bridge.bluetooth.release import BtReleaseOutcome, BtReleaseResult
from sendspin_bridge.bluetooth.vendor_map import vendor_from_modalias
from sendspin_bridge.bridge.daemon_supervisor import DaemonSupervisor, Halted, RestartAfter, SpawnRecord
from sendspin_bridge.bridge.exceptions import IPCError
from sendspin_bridge.bridge.idle_machine import (
    ArmIdleTimer,
    ArmPowerSaveTimer,
    ArmSinkMuteWatchdog,
    CancelIdleTimer,
    CancelPowerSaveTimer,
    CancelSinkMuteWatchdog,
    ExitPowerSave,
    IdleMachine,
)
from sendspin_bridge.bridge.idle_machine import PlaybackState as IdlePlaybackState
from sendspin_bridge.bridge.loop_scheduling import schedule_on_bridge_loop
from sendspin_bridge.bridge.orchestrator import BridgeOrchestrator
from sendspin_bridge.config import (
    CONFIG_SCHEMA_VERSION,
    _player_id_from_mac,
    air_sensor_effective,
    effective_playout_mode,
    get_runtime_version,
    load_config,
    load_player_volume,
    resolve_air_host_offset,
    save_air_host_offset_sample,
    save_device_volume,
    save_player_volume,
)
from sendspin_bridge.config.players import (
    BLUETOOTH,
    PULSE_SINK,
    find_player_by_id,
    find_player_by_mac,
    normalize_mac,
    player_state,
    record_air_host_offset,
    resolve_delay_profile,
    valid_air_host_offset_map,
    valid_delay_profile_map,
)
from sendspin_bridge.services.audio.latency_calibration import (
    build_calibration_pcm,
)
from sendspin_bridge.services.audio.latency_recommendation import (
    LatencyRecommendation,
    build_latency_recommendation,
    detect_delay_profile_mismatch,
)
from sendspin_bridge.services.audio.playback_health import PlaybackHealthMonitor
from sendspin_bridge.services.audio.player.settings import output_latency_compensated
from sendspin_bridge.services.audio.sink_suspend_policy import (
    SuspendObserver,
    SuspendPolicy,
    last_suspend_policy,
)
from sendspin_bridge.services.bluetooth.air_sensor_service import get_air_sensor_service
from sendspin_bridge.services.bluetooth.transport_telemetry import delay_change_line, transport_connect_line
from sendspin_bridge.services.diagnostics import device_events
from sendspin_bridge.services.diagnostics.internal_events import DeviceEventType
from sendspin_bridge.services.diagnostics.sendspin_port_probe import probe_sendspin_port
from sendspin_bridge.services.infrastructure.config_validation import (
    validate_sendspin_server_format,
)
from sendspin_bridge.services.infrastructure.port_bind_probe import DEFAULT_MAX_ATTEMPTS, find_available_bind_port
from sendspin_bridge.services.ipc.artwork_cache import clear_artwork, default_artwork_cache_dir
from sendspin_bridge.services.ipc.commands import (
    AIR_ENVELOPE_VERSION,
    AirCommand,
    ClosePairingWindow,
    Command,
    LeaveGroup,
    Pause,
    Reconnect,
    SetAirHostOffset,
    SetAvailable,
    SetMeasurementMode,
    SetStandby,
    SetWarmHoldSeconds,
    Transport,
    encode_command,
)
from sendspin_bridge.services.ipc.daemon_handle import spawn_kwargs
from sendspin_bridge.services.ipc.ipc_protocol import (
    with_protocol_version,
)
from sendspin_bridge.services.ipc.own_server import OwnServer, resolve_own_server
from sendspin_bridge.services.ipc.subprocess_ipc import SubprocessIpcService
from sendspin_bridge.services.ipc.subprocess_stderr import SubprocessStderrService
from sendspin_bridge.services.ipc.subprocess_stop import SubprocessStopService
from sendspin_bridge.services.ipc.transport import SubprocessIpcAdapter
from sendspin_bridge.services.lifecycle import bridge_runtime_state
from sendspin_bridge.services.lifecycle.status_event_builder import StatusEventBuilder
from sendspin_bridge.services.music_assistant.ma_artwork import build_artwork_proxy_url

UTC = timezone.utc

# Maximum consecutive bind failures (all ports in scan range taken) before the
# restart loop halts. At that point the collision is no longer transient and
# further attempts only spam logs — user must intervene (`lsof -i :<port>`).
_MAX_BIND_FAILURES = 5
_BT_RELEASE_LEASE_TIMEOUT_S = 10.0
_BT_RELEASE_VERIFY_TIMEOUT_S = 3.0
_BT_RELEASE_VERIFY_INTERVAL_S = 0.25

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


# In-memory ring buffer so the web UI can read logs even when docker CLI
# is unavailable (e.g. inside the container itself).
from collections import deque as _deque  # noqa: E402


class _RingLogHandler(logging.Handler):
    """Keeps the last *maxlen* formatted log records in a deque, and
    fans out each new record to subscribed queues for the live log
    stream WebSocket (``/api/logs/stream``).

    The ring + fan-out design lets the WS endpoint deliver an immediate
    snapshot frame on connect (``snapshot()``) followed by per-emit
    append frames pushed through the subscribed queue — replacing the
    pre-rc.3 polling cadence (``GET /api/logs?lines=150`` every 2 s).
    """

    def __init__(self, maxlen: int = 2000) -> None:
        super().__init__()
        self.records: _deque[str] = _deque(maxlen=maxlen)
        # Subscribers are anything with ``put_nowait(line: str)`` —
        # plain stdlib queue.Queue, asyncio.Queue.put_nowait, etc.
        # A single lock guards both ``records`` and ``_subscribers``
        # because emit() touches both atomically and snapshot() must
        # see a consistent ring view (deque iteration under concurrent
        # append from another thread can otherwise raise
        # ``RuntimeError: deque mutated during iteration``).  A separate
        # ``subscribe_with_snapshot`` exposes an atomic
        # take-snapshot-then-register pair so the WS log stream never
        # drops a line in the gap between snapshot and subscribe.
        self._subscribers: list[Any] = []
        self._lock = threading.Lock()

    # Back-compat alias for tests / callers that referenced the old
    # subscribers-only lock; both the records deque and the subscriber
    # list now share the single ``self._lock``.
    @property
    def _subscribers_lock(self) -> threading.Lock:
        return self._lock

    def emit(self, record: logging.LogRecord) -> None:
        try:
            line = self.format(record)
        except Exception:
            return
        with self._lock:
            self.records.append(line)
            subscribers = list(self._subscribers)
        # Fan-out happens outside the lock so one slow subscriber can't
        # block the next emit() call (the lock would otherwise be held
        # for the whole ``put_nowait`` round-trip).  Failures in one
        # subscriber must not block others — a stuck WS client must not
        # stall the global log stream.
        for sub in subscribers:
            try:
                sub.put_nowait(line)
            except Exception:
                pass

    def subscribe(self, q: Any) -> None:
        """Register a queue-like object to receive every subsequent emit."""
        with self._lock:
            self._subscribers.append(q)

    def unsubscribe(self, q: Any) -> None:
        """Drop *q* from the subscriber list; silent no-op if absent."""
        with self._lock:
            try:
                self._subscribers.remove(q)
            except ValueError:
                pass

    def subscribe_with_snapshot(self, q: Any | None = None) -> tuple[Any, list[str]]:
        """Atomically register a queue + capture the current ring snapshot.

        The WS log stream relies on this to avoid dropping lines that
        would otherwise land in the gap between ``snapshot()`` and
        ``subscribe()``.  When *q* is ``None``, a fresh stdlib
        ``queue.Queue`` is created and returned alongside the snapshot;
        callers that need a bounded queue should construct it
        themselves and pass it in.
        """
        import queue as _queue

        target = q if q is not None else _queue.Queue()
        with self._lock:
            snapshot = list(self.records)
            self._subscribers.append(target)
        return target, snapshot

    def snapshot(self) -> list[str]:
        """Return a list copy of the current ring contents.  The WS
        endpoint sends this on connect so subscribers see historical
        context before the first new line lands."""
        with self._lock:
            return list(self.records)


_ring_log_handler = _RingLogHandler(maxlen=2000)
_ring_log_handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
logging.getLogger().addHandler(_ring_log_handler)
_MA_RECONNECT_TIMEOUT_S = 15.0

_IPC_ALLOWED_KEYS = frozenset(
    {
        "playing",
        "connected",
        "server_connected",
        "server_connected_at",
        "connected_server_url",
        "connected_server_name",
        "connected_server_id",
        "connected_server_host",
        "connected_server_own",
        "refused_servers",
        "group_id",
        "group_name",
        "audio_format",
        "audio_streaming",
        "volume",
        "muted",
        "sink_muted",
        "reanchoring",
        "reanchor_count",
        "reanchor_count_session",
        "reanchor_count_5m",
        "reanchor_count_30m",
        "last_sync_error_ms",
        "last_reanchor_at",
        "current_track",
        "current_artist",
        "current_album",
        "current_album_artist",
        "artwork_url",
        "artwork_revision",
        "artwork_mime",
        "track_color",
        "multichannel_group",
        "server_client_name",
        "track_year",
        "track_number",
        "shuffle",
        "repeat_mode",
        "playback_speed",
        "supported_commands",
        "group_volume",
        "group_muted",
        "state_changed_at",
        "last_error",
        "last_error_at",
        "track_progress_ms",
        "track_progress_updated_at",
        "track_duration_ms",
        "seek_max_ms",
        "ma_reconnecting",
        "static_delay_ms",
        "static_delay_server_seq",
        "timing_metrics_available",
        "backend_output_latency_ms",
        "buffered_audio_ms",
        "playback_position_us",
        "dac_samples_recorded",
        "playback_sync_error_ms",
        "clock_synchronized",
        "clock_offset_ms",
        "clock_uncertainty_ms",
        "timing_sampled_at",
        "clock_slew_ppm",
        "pa_latency_ms",
        "required_lead_time_ms",
        "min_buffer_ms",
        "declared_lead_time_ms",
        "effective_required_lead_time_ms",
        "playout",
        "air_sensor",
        "pairing_pin",
        "pairing_window_open",
        "pairing_abort_reason",
        "pairing_state",
        "sendspin_client_id",
    }
)

_IPC_LOG_METHODS = {
    "debug": logger.debug,
    "info": logger.info,
    "warning": logger.warning,
    "error": logger.error,
    "critical": logger.critical,
}

# ── Keepalive infrasound buffer ───────────────────────────────────────────

_INFRASOUND_RATE = 44100
_INFRASOUND_FREQ = 2  # Hz — below human hearing (20 Hz)
_INFRASOUND_AMP = 100  # approx -50 dB (100 / 32767), inaudible
_INFRASOUND_DUR = 1.0  # seconds
_INFRASOUND_CHANNELS = 2  # stereo

_infrasound_cache: bytes | None = None


async def _probe_port_if_default(host: str, default_port: int) -> int | None:
    """Probe the Sendspin port on *host*, falling back to candidate ports if it's closed.

    Returns the first responding port, or None if nothing responds.  The
    function name reflects its original "only ran when port == default"
    semantics; the always-probe migration in the #291 follow-up kept the
    name to avoid noisy renames across call sites.
    """
    try:
        return await probe_sendspin_port(host, default_port)
    except Exception:
        logger.debug("Port probe for %s failed, using default port %d", host, default_port)
        return None


def _generate_infrasound_burst() -> bytes:
    """Generate 1 s of 2 Hz stereo infrasound at -50 dB.

    Returns a cached PCM buffer (s16le, 44100 Hz, stereo) suitable for
    ``paplay --raw``.  The 2 Hz frequency is below the human hearing
    threshold; the -50 dB amplitude (100/32767) is inaudible, but the
    non-zero PCM data keeps the A2DP transport active -- preventing
    speakers from auto-sleeping.
    """
    global _infrasound_cache
    if _infrasound_cache is not None:
        return _infrasound_cache
    n = int(_INFRASOUND_RATE * _INFRASOUND_DUR)
    buf = bytearray(n * _INFRASOUND_CHANNELS * 2)
    two_pi_f_over_r = 2.0 * math.pi * _INFRASOUND_FREQ / _INFRASOUND_RATE
    for i in range(n):
        val = int(_INFRASOUND_AMP * math.sin(two_pi_f_over_r * i))
        struct.pack_into("<hh", buf, i * 4, val, val)
    _infrasound_cache = bytes(buf)
    return _infrasound_cache


_KEEPALIVE_METHODS = ("infrasound", "silence", "none")


def _generate_keepalive_buffer(method: str) -> bytes:
    """Return the PCM payload for the configured ``keep_alive_method``.

    * ``infrasound`` (default) — the existing 2 Hz subsonic stereo burst.
    * ``silence``  — a same-length all-zero buffer; some speaker firmwares
      treat any non-empty A2DP frame as activity but misbehave on the
      periodic 2 Hz tone (rare; reported on a few older Yandex / JBL units).
    * ``none``     — empty bytes.  ``_send_keepalive_burst`` skips the
      burst entirely; the speaker is allowed to time out naturally.

    Unknown values silently fall back to ``infrasound`` so a typo in the
    per-device config can't disable keepalive without an audible signal.
    """
    if method == "silence":
        ref = _generate_infrasound_burst()
        return b"\x00" * len(ref)
    if method == "none":
        return b""
    return _generate_infrasound_burst()


@dataclass
class DeviceStatus:
    """Typed status container for a single Sendspin device.

    **Why both dataclass AND dict interface?**

    The subprocess (``daemon_process.py``) emits status updates as JSON dicts,
    and Flask routes historically read ``status["key"]`` everywhere.  Switching
    all callers to attribute access at once was impractical, so this class
    provides a transitional dict-compatible interface (``__getitem__``,
    ``get``, ``update``, ``copy``, ``__contains__``) on top of typed fields.

    Benefits of the hybrid approach:
    - **Type safety at definition time:** typos in field names are caught by
      IDE / mypy, unlike bare dicts.
    - **Controlled mutation:** only declared fields can be set — prevents
      unbounded growth from unexpected subprocess keys.
    - **Backward compat:** existing ``status["key"]`` / ``status.get(...)``
      callers work without modification.

    Long-term, callers should migrate to attribute access (``status.playing``).
    """

    connected: bool = False
    playing: bool = False
    bluetooth_available: bool = False
    bluetooth_connected: bool = False
    bluetooth_connected_at: str | None = None
    server_connected: bool = False
    server_connected_at: str | None = None
    current_track: str | None = None
    current_artist: str | None = None
    volume: int = 100
    muted: bool = False
    sink_muted: bool = False
    # What the player plays to (``players[].backend.type``).  A pulse_sink
    # player also reports its configured sink and whether it is present.
    backend_type: str = BLUETOOTH
    audio_sink: str | None = None
    sink_missing: bool = False
    sink_match_status: str | None = None
    # Bluetooth A2DP/HFP profile evidence (#586). None means the host has not
    # reported a card yet, so an absent field must not block playback.
    a2dp_available: bool | None = None
    hfp_available: bool | None = None
    microphone_available: bool | None = None
    profile_mode: str | None = None
    audio_format: str | None = None
    bt_transport_path: str | None = None
    bt_transport_state: str | None = None
    bt_codec_id: int | None = None
    bt_codec_name: str | None = None
    bt_reported_delay_ms: float | None = None
    bt_delay_reporting_supported: bool = False
    bt_delay_updated_at: str | None = None
    timing_metrics_available: bool = False
    backend_output_latency_ms: float | None = None
    buffered_audio_ms: float | None = None
    playback_position_us: int | None = None
    dac_samples_recorded: int = 0
    playback_sync_error_ms: float | None = None
    clock_synchronized: bool = False
    clock_offset_ms: float | None = None
    clock_uncertainty_ms: float | None = None
    clock_slew_ppm: float | None = None
    pa_latency_ms: float | None = None
    # Playout engine snapshot (dict) and the lead it needs; None while playout is off.
    playout: dict | None = None
    # The daemon's air sensor snapshot; None while no daemon publishes one (always with the
    # switch off). Cleared when the daemon goes, so ``accepts`` never outlives its daemon.
    air_sensor: dict | None = None
    effective_required_lead_time_ms: int | None = None
    timing_sampled_at: str | None = None
    required_lead_time_ms: int = 250
    min_buffer_ms: int = 250
    # The startup lead the daemon actually declares to the server (it covers
    # a measured sink lookahead when the output latency is compensated).
    declared_lead_time_ms: int | None = None
    static_delay_ms: float = 0.0
    static_delay_source: str = "default"
    static_delay_calibrated_at: str | None = None
    static_delay_codec: str | None = None
    suggested_static_delay_ms: int | None = None
    static_delay_server_seq: int = 0
    latency_suggestion_source: str = "unavailable"
    latency_suggestion_confidence: str = "none"
    latency_suggestion_explanation: str = ""
    latency_suggestion_revision: str | None = None
    latency_double_count_risk: bool = False
    delay_profile_mismatch: dict | None = None
    warm_hold_seconds: int = 30
    reanchor_count: int = 0
    reanchor_count_session: int = 0
    reanchor_count_5m: int = 0
    reanchor_count_30m: int = 0
    last_sync_error_ms: float | None = None
    last_reanchor_at: float | None = None
    reanchoring: bool = False
    audio_streaming: bool = False
    state_changed_at: str | None = None
    ip_address: str = ""
    hostname: str = ""
    last_error: str | None = None
    last_error_at: str | None = None
    uptime_start: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    reconnecting: bool = False
    ma_reconnecting: bool = False
    reconnect_attempt: int = 0
    buffering: bool = False
    stopping: bool = False
    bt_management_enabled: bool = True
    bt_released_by: str | None = None
    bt_release_result: dict | None = None
    adapter_recovery_last_at: str | None = None
    adapter_recovery_adapter: str | None = None
    adapter_recovery_stage: str = "idle"
    adapter_recovery_result: str | None = None
    adapter_recovery_failure_reason: str | None = None
    a2dp_prewarm_state: str = "idle"
    battery_level: int | None = None
    group_name: str | None = None
    group_id: str | None = None
    connected_server_url: str | None = None
    connected_server_name: str | None = None
    connected_server_id: str | None = None
    connected_server_host: str | None = None
    connected_server_own: bool | None = None
    refused_servers: list = field(default_factory=list)
    track_progress_ms: int | None = None
    track_progress_updated_at: float | None = None
    track_duration_ms: int | None = None
    seek_max_ms: int | None = None
    playback_speed: int | None = None
    current_album: str | None = None
    current_album_artist: str | None = None
    artwork_url: str | None = None
    artwork_revision: str | None = None
    artwork_mime: str | None = None
    track_color: dict | None = None
    multichannel_group: dict | None = None
    server_client_name: str | None = None
    track_year: int | None = None
    track_number: int | None = None
    shuffle: bool | None = None
    repeat_mode: str | None = None
    supported_commands: list | None = None
    group_volume: int | None = None
    group_muted: bool | None = None
    bt_standby: bool = False
    bt_standby_since: str | None = None
    bt_waking: bool = False
    bt_power_save: bool = False
    # Host-initiated sink suspends in gaps (read-only check; see
    # ``services.audio.sink_suspend_policy``).  ``None`` until observed or probed.
    host_sink_suspends: dict | None = None
    # v2.63.0-rc.2 — last observed BT signal strength (dBm) + capture
    # timestamp.  Currently populated only via the user-triggered scan
    # path (``bluetooth.bluez.DeviceInfo.rssi`` /
    # ``bluetooth.bluez.parse_scan``) — the periodic background refresh task that
    # keeps these warm for connected device cards is deferred to
    # v2.63.0-rc.3.  The ``static/app.js:_renderRssiChip`` helper already
    # honours ``rssi_at_ts`` staleness (>90 s → grey) so wiring the
    # background path later is a drop-in: keep these fields, no UI
    # changes required.  ``None`` for both means no reading has been
    # captured yet (or the device is fundamentally headless to RSSI on
    # this adapter / BlueZ build).
    rssi_dbm: int | None = None
    rssi_at_ts: float | None = None
    idle_mode: str = "default"
    port_collision: bool = False
    active_listen_port: int | None = None
    reloading: bool = False
    listen_port: int | None = None
    # v2.65.1 — last-pair classifier output for the operator-guidance
    # builder.  ``None`` = no recognised fingerprint (most failures);
    # ``"samsung_cod_filter"`` = the Q-series Class-of-Device filter
    # quirk (bluez/bluez#1025) — see services/bluetooth.classify_pair_failure.
    # The adapter MAC is captured alongside so the recovery card can name
    # the controller the operator should adjust in Settings → Bluetooth.
    pair_failure_kind: str | None = None
    pair_failure_adapter_mac: str | None = None
    pair_failure_at: str | None = None

    # v2.70.0-rc.2 — "never paired since bridge start" signal driving the
    # recovery banner branch (#260), the Start pairing button (#261), the
    # bug-report classifier (#262), and the auto-disable threshold (#263).
    # BluetoothManager flips this to True from `_purge_stale_bluez_entry`
    # after _PAIRED_UNKNOWN_THRESHOLD consecutive observations of
    # `paired is None`. A successful pair or first observed Connected=True
    # clears it back to False. ``never_paired_since`` carries the ISO
    # timestamp of the first flip for diagnostics.
    never_paired: bool = False
    never_paired_since: str | None = None

    # aiosendspin 9 dynamic PIN, shown while a pairing window is open.
    pairing_pin: str | None = None
    pairing_window_open: bool = False
    pairing_abort_reason: str | None = None
    pairing_state: str = "disabled"
    # The client id the daemon says hello with (its identity key). Music
    # Assistant keys the player by it; the bridge's player_id is MAC-derived.
    sendspin_client_id: str | None = None

    # Mean lifetime (seconds) when the last 3 unexpected daemon exits landed
    # within ±1s of each other.  Populated by SendspinClient after each death.
    # ``None`` clears the corresponding operator-guidance banner.  This is the
    # primary signal for the issue #291 class of bug — daemon connects to a
    # broken endpoint, library times out at a fixed interval, exits silently
    # → consistent N-second loop visible here instead of being hidden in logs.
    daemon_recurring_lifetime_s: float | None = None

    # ── Dict-compatible interface ──────────────────────────────────────────

    def __getitem__(self, key: str):
        try:
            return getattr(self, key)
        except AttributeError:
            raise KeyError(key)

    def __setitem__(self, key: str, value) -> None:
        if key in self._field_names:
            setattr(self, key, value)
        else:
            logger.debug("DeviceStatus: unknown key ignored: %s", key)

    _field_names: frozenset = field(default=frozenset(), init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # Cache field names once for fast __contains__ / __setitem__ lookups
        object.__setattr__(self, "_field_names", frozenset(f.name for f in fields(self) if f.name != "_field_names"))

    def __contains__(self, key: object) -> bool:
        return key in self._field_names if isinstance(key, str) else False

    def get(self, key: str, default=None):
        return getattr(self, key, default)

    def update(self, d: dict) -> None:
        for k, v in d.items():
            if k in self._field_names:
                setattr(self, k, v)
            else:
                logger.debug("DeviceStatus: unknown key ignored: %s", k)

    def copy(self) -> dict[str, object]:
        return {f.name: getattr(self, f.name) for f in fields(self) if f.name != "_field_names"}


def _normalize_device_mac(mac: object) -> str:
    """Return a canonical MAC string for config/runtime comparisons."""
    return mac.strip().upper() if isinstance(mac, str) else ""


def _filter_duplicate_bluetooth_devices(devices: list[dict]) -> list[dict]:
    """Keep the first occurrence of each configured MAC and log duplicates loudly."""
    unique_devices: list[dict] = []
    first_player_by_mac: dict[str, str] = {}

    for device in devices:
        normalized = dict(device)
        mac = _normalize_device_mac(normalized.get("mac"))
        if mac:
            normalized["mac"] = mac
            if mac in first_player_by_mac:
                logger.error(
                    "Duplicate Bluetooth MAC %s for player '%s' — skipping duplicate; first occurrence belongs to '%s'",
                    mac,
                    normalized.get("player_name") or mac,
                    first_player_by_mac[mac],
                )
                continue
            first_player_by_mac[mac] = normalized.get("player_name") or mac
        unique_devices.append(normalized)

    return unique_devices


def _load_saved_device_volume(mac: str) -> int | None:
    """Read the saved volume so the UI has one before BT reconnects."""
    from sendspin_bridge.config import load_player_state_for_mac

    saved_volume = load_player_state_for_mac(mac).get("volume")
    if isinstance(saved_volume, int) and 0 <= saved_volume <= 100:
        return saved_volume
    return None


class SendspinClient:
    """Per-device orchestrator for a single Bluetooth speaker.

    Manages the full lifecycle of a Sendspin subprocess: spawning it with the
    correct ``PULSE_SINK`` environment variable, reading JSON-line status from
    its stdout, sending commands (volume, stop, reconnect) via its stdin, and
    tearing it down gracefully on disconnect or shutdown.

    Thread-safety: status mutations go through ``_update_status()`` which
    acquires ``_status_lock``.  Flask routes, the asyncio event loop, and
    D-Bus callbacks all read/write status through this single gate.
    """

    # Air sensor (switch on only): cached per-key host-side A2DP offset ``P`` (ms) stored in
    # volatile ``PLAYER_STATE``, resent to every daemon that advertises ``accepts``. Class
    # defaults so a client built without ``__init__`` behaves as "never subscribed".
    air_host_offset_map: dict[str, dict[str, Any]] | None = None
    delay_profiles_map: dict[str, dict[str, Any]] | None = None
    _last_calibrated_profile: dict[str, Any] | None = None
    _air_host_offset_seen: tuple[object, int] | None = None  # (daemon process, seq) last handled
    _air_host_offset_writes: int = 0
    _air_subscribed_to: Any | None = None
    _air_subscribed_mac: str | None = None
    _air_calibrated_proc: object | None = None
    _air_calibrated_value: tuple[float | None, str | None, int | None, str | None] | None = None
    _air_last_seen: dict[str, Any] | None = None  # codec/rate/adapter of the last daemon snapshot
    _air_retired: bool = False

    def __init__(
        self,
        player_name: str,
        server_host: str,
        server_port: int,
        bt_manager: BluetoothManager | None = None,
        listen_port: int = 8928,
        static_delay_ms: float | None = None,
        listen_host: str | None = None,
        effective_bridge: str = "",
        preferred_format: str | None = "flac:44100:16:2",
        keepalive_enabled: bool = False,
        keepalive_interval: int = 30,
        idle_disconnect_minutes: int = 0,
        idle_mode: str = "default",
        warm_hold_seconds: int = 30,
        start_in_standby: bool = False,
        power_save_delay_minutes: int = 1,
        keep_alive_method: str = "infrasound",
        required_lead_time_ms: int = 250,
        min_buffer_ms: int = 250,
        static_delay_source: str = "default",
        static_delay_calibrated_at: str | None = None,
        static_delay_codec: str | None = None,
    ):
        self.player_name = player_name
        # Set while this speaker plays the bridge's own Sendspin source (#563) instead of MA.
        # The BlueZ transport last described in the log (one line per connect).
        self._described_transport_path: str | None = None
        # The speaker's reported A2DP Delay as last written to the log, so a
        # report is logged when it appears or moves, not on every poll.
        self._logged_transport_delay_ms: float | None = None
        self.server_host = server_host
        self.server_port = server_port
        self.bt_manager = bt_manager
        self.listen_port = listen_port  # port sendspin daemon listens on
        self.listen_host = listen_host  # explicit IP for WebSocket URL display (None = auto-detect)
        self.static_delay_ms = static_delay_ms  # per-device delay override (None = use env var)
        # The daemon numbers each delay Music Assistant sets on it
        # (``static_delay_server_seq``, from 1 per daemon process); the last
        # number this client has taken over.
        self._seen_server_delay_seq = 0
        self.preferred_format = preferred_format  # preferred audio format string (e.g. "flac:44100:16:2")
        self._effective_bridge = effective_bridge  # bridge instance label for MA device info
        self.idle_mode = idle_mode  # default | power_save | auto_disconnect | keep_alive
        self.warm_hold_seconds = max(0, min(300, int(warm_hold_seconds)))
        self.start_in_standby = bool(start_in_standby)
        self.keepalive_enabled = idle_mode == "keep_alive" or keepalive_enabled
        self.keepalive_interval = max(30, keepalive_interval)  # seconds between keepalive bursts
        # The burst loop, while keep_alive is on. Started and stopped with the
        # setting, so switching idle_mode on a running speaker takes effect.
        self._keepalive_task: asyncio.Task | None = None
        # v2.63.0-rc.2 — payload selector: "infrasound" (default) | "silence" | "none"
        self.keep_alive_method = keep_alive_method if keep_alive_method in _KEEPALIVE_METHODS else "infrasound"
        self.idle_disconnect_minutes = idle_disconnect_minutes  # 0 = disabled
        self.power_save_delay_minutes = max(0, power_save_delay_minutes)
        self.required_lead_time_ms = max(0, min(30000, int(required_lead_time_ms)))
        self.min_buffer_ms = max(0, min(30000, int(min_buffer_ms)))
        self.measurement_mode: bool = False
        self._measurement_mode_timer: asyncio.TimerHandle | None = None
        self._a2dp_prewarm_task: asyncio.Task[None] | None = None

        # Status tracking
        self.status = DeviceStatus(
            bluetooth_available=bt_manager.check_bluetooth_available() if bt_manager else False,
            ip_address=listen_host or self.get_ip_address(),
            hostname=socket.gethostname(),
            idle_mode=idle_mode,
            warm_hold_seconds=self.warm_hold_seconds,
            required_lead_time_ms=self.required_lead_time_ms,
            min_buffer_ms=self.min_buffer_ms,
            static_delay_ms=float(static_delay_ms or 0.0),
            static_delay_source=static_delay_source,
            static_delay_calibrated_at=static_delay_calibrated_at,
            static_delay_codec=static_delay_codec,
        )

        self._status_lock = threading.Lock()
        self.running = False
        # Compute player_id: stable UUID5 from MAC (preferred) or player name
        _mac = bt_manager.mac_address if bt_manager else None
        safe_id = "".join(c if c.isalnum() or c == "-" else "-" for c in player_name.lower()).strip("-")
        self._safe_id = safe_id
        self.artwork_cache_dir: str = default_artwork_cache_dir()
        self.player_id: str = (
            _player_id_from_mac(_mac)
            if _mac
            else str(__import__("uuid").uuid5(__import__("uuid").NAMESPACE_DNS, player_name.lower()))
        )
        # The player's id in the config (``players[].id``); set by
        # ``activate_device``. Live reconfig finds the client by it.
        self.config_id: str | None = None
        # ``players[].backend.type``.  A pulse_sink client has no Bluetooth
        # manager and plays only to ``bluetooth_sink_name``, its matched sink.
        self.backend_type: str = BLUETOOTH
        # ``pa`` sets the sink's own level; ``sendspin`` scales the stream and
        # leaves the sink (possibly shared with other software) alone.
        self.volume_controller: str = "pa"
        # A pulse_sink player's stored identifiers and sink name (``backend.match``
        # / ``backend.sink``), used to find its output again after an unplug.
        self.sink_match: dict[str, Any] = {}
        # ``PULSE_SINK_RESET_ON_START``: suspend and resume the output once,
        # before the first daemon start, to wake a card that came up stuck.
        self.reset_output_on_start: bool = False
        self.configured_sink: str | None = None
        self._output_monitor: Any | None = None
        self._output_lock: asyncio.Lock | None = None
        self._output_tasks: set[asyncio.Future[None]] = set()
        self.bt_management_enabled: bool = True
        self._bt_management_seq: int = 0
        self._bt_release_lock = threading.Lock()
        self.bluetooth_sink_name: str | None = None  # Store Bluetooth sink name for volume sync
        self.connected_server_url: str = ""  # actual resolved ws:// URL (populated after connect)
        self._seen_ipc_protocol_warnings: set[str] = set()
        self._daemon_proc: asyncio.subprocess.Process | None = None
        self._daemon_task: asyncio.Task | None = None  # stdout reader task
        self._stderr_task: asyncio.Task | None = None  # stderr reader task
        self._monitor_task: asyncio.Task | None = None
        self._ma_reconnect_task: asyncio.Task | None = None
        self._supervisor = DaemonSupervisor()
        self._start_sendspin_lock: asyncio.Lock | None = None  # set in run(), guards concurrent starts
        self._start_sendspin_requests = 0
        self._start_sendspin_processed = 0
        self._playback_health = PlaybackHealthMonitor()
        self._ipc_service = SubprocessIpcService(
            player_name=player_name,
            protocol_warning_cache=self._seen_ipc_protocol_warnings,
            status_updater=self._update_status,
            log_methods=_IPC_LOG_METHODS,
            logger_=logger,
            allowed_keys=_IPC_ALLOWED_KEYS,
        )
        self._ipc_transport = SubprocessIpcAdapter(logger_=logger)
        self._pending_reconnect_unmute_sync = False
        self._unmute_sync_in_flight = False
        self._sink_mute_watchdog_task: asyncio.Task | concurrent.futures.Future | None = None
        self._stderr_service = SubprocessStderrService(
            player_name=player_name,
            update_status=self._update_status,
            logger_=logger,
        )
        self._stop_service = SubprocessStopService(logger_=logger)
        # Debounced, off-loop persistence of daemon-driven volume / static-delay
        # changes.  ``_read_subprocess_output`` runs on the main asyncio loop;
        # writing config.json (fsync under a lock) inline there would block every
        # device's IPC on an MA volume ramp.  Keyed by field name so volume and
        # delay debounce independently.
        self._persist_timers: dict[str, threading.Timer] = {}
        self._persist_timers_lock = threading.Lock()
        self._idle_timer_lock = threading.Lock()
        self._idle_timer_task: asyncio.Task | concurrent.futures.Future | None = None
        self._power_save_timer_task: asyncio.Task | concurrent.futures.Future | None = None
        self._sink_monitor: object | None = None  # set by main() after SinkMonitor.start()
        # Monotonic time of the last time *we* suspended our own sink (power save, output
        # reset); a host suspend observed right after it is ours, not the host's.
        self._suspend_requested_at: float | None = None
        self._suspend_observer = SuspendObserver()
        self._suspend_policy: SuspendPolicy | None = None
        self._suspend_listener_attached = False
        self._suspend_warned = False
        self._bind_failures: int = 0  # consecutive failures of find_available_bind_port
        # Ring of recent daemon spawns/exits.  Populated on spawn (entry created)
        # and on death (exit fields filled).  Used for the diagnostics report
        # and for the repeating-interval pattern detector (#291 follow-up).
        self._timing_history: deque[dict[str, object]] = deque(maxlen=360)
        self._current_spawn: SpawnRecord | None = None
        # Set by ``stop_sendspin`` immediately before signalling the daemon so
        # the death-handler can flag the corresponding SpawnRecord as
        # ``unexpected=False`` and suppress the user-facing "daemon exited"
        # banner.  Cleared after the death is processed.
        self._explicit_stop_pending: bool = False
        self._air_lock = threading.Lock()

    @property
    def _playing_since(self) -> float | None:
        return self._playback_health.playing_since

    @_playing_since.setter
    def _playing_since(self, value: float | None) -> None:
        self._playback_health.playing_since = value

    @property
    def _zombie_restart_count(self) -> int:
        return self._playback_health.restart_count

    @_zombie_restart_count.setter
    def _zombie_restart_count(self, value: int) -> None:
        self._playback_health.restart_count = value

    @property
    def _has_streamed(self) -> bool:
        return self._playback_health.has_streamed

    @_has_streamed.setter
    def _has_streamed(self, value: bool) -> None:
        self._playback_health.has_streamed = value

    def _event_device_id(self) -> str:
        """Return the stable event-history key for this device."""
        return self.player_id or f"sendspin-{self._safe_id}"

    def _build_status_events(
        self,
        previous: dict[str, object],
        current: dict[str, object],
        updates: dict,
    ) -> list[dict[str, object]]:
        """Translate meaningful status transitions into structured device events."""
        return StatusEventBuilder.build(previous, current, updates)

    def _update_status(self, updates: dict) -> None:
        """Thread-safe update of self.status; notifies SSE listeners.

        CRITICAL: Thread safety — acquired by Flask WSGI threads, asyncio event loop,
        and D-Bus callback thread. Callbacks are invoked OUTSIDE the lock to avoid deadlocks.
        """
        recorded_events: list[dict[str, object]] = []
        mpris_snapshot: dict[str, object] | None = None
        release_reconnected_event: dict[str, Any] | None = None
        updates = dict(updates)
        if "artwork_url" in updates:
            raw_art = updates.get("artwork_url")
            if isinstance(raw_art, str) and raw_art.strip():
                updates["artwork_url"] = build_artwork_proxy_url(raw_art)
        with self._status_lock:
            previous = self.status.copy()
            if (
                updates.get("bluetooth_connected") is True
                and not getattr(self, "bt_management_enabled", True)
                and "bt_release_result" not in updates
            ):
                prev_release = self.status.get("bt_release_result")
                if (
                    isinstance(prev_release, dict)
                    and prev_release.get("outcome") == BtReleaseOutcome.DISCONNECTED.value
                ):
                    updated_release = dict(prev_release)
                    updated_release["outcome"] = BtReleaseOutcome.STILL_CONNECTED.value
                    updated_release["verified_link_state"] = "connected"
                    updated_release["completed_at"] = datetime.now(tz=UTC).isoformat()
                    updates["bt_release_result"] = updated_release
                    release_reconnected_event = updated_release
            self._playback_health.observe_status_update(
                previous_playing=bool(self.status.get("playing")),
                updates=updates,
                now=time.monotonic(),
            )
            self.status.update(updates)
            if updates.keys() & {
                "playing",
                "current_track",
                "current_artist",
                "current_album",
                "artwork_url",
                "track_duration_ms",
                "volume",
            }:
                mpris_snapshot = self.status.copy()
            if updates.get("timing_sampled_at"):
                self._timing_history.append(
                    {
                        key: self.status.get(key)
                        for key in (
                            "timing_sampled_at",
                            "backend_output_latency_ms",
                            "buffered_audio_ms",
                            "playback_sync_error_ms",
                            "clock_uncertainty_ms",
                            "reanchor_count",
                        )
                    }
                )
            recorded_events = self._build_status_events(previous, self.status.copy(), updates)
        for event in recorded_events:
            device_events.publish_device_event(
                self._event_device_id(),
                str(event["event_type"]),
                level=str(event["level"]),
                message=str(event["message"]),
                details=event["details"] if isinstance(event["details"], dict) else None,
            )
        bridge_runtime_state.notify_status_changed()
        if release_reconnected_event is not None:
            self._publish_bt_release_internal_event("bt-release-updated", release_reconnected_event)
        # ── Idle disconnect timer ─────────────────────────────────────
        # Daemon-reported playback flags always participate in idle timer
        # management, regardless of SinkMonitor availability.  PipeWire's
        # PA compatibility layer may not emit sink state change events for
        # BT sinks (#120), so the SinkMonitor alone is insufficient.
        #
        # SinkMonitor callbacks (_on_sink_active / _on_sink_idle) still
        # fire and provide the fastest response on systems where PA events
        # are reliable.  Daemon flags act as a dual authority — overlapping
        # cancel/start calls are harmless (_start_idle_timer cancels first).
        if "playing" in updates or "audio_streaming" in updates:
            self._apply_idle_actions(
                self._idle_machine.on_playback_change(
                    previous=IdlePlaybackState.from_status(previous),
                    current=IdlePlaybackState.from_status(self.status),
                )
            )
        if "server_connected" in updates:
            self._apply_idle_actions(self._idle_machine.on_server_connected(IdlePlaybackState.from_status(self.status)))
        # ── Sink mute watchdog ────────────────────────────────────────
        if "sink_muted" in updates:
            self._apply_idle_actions(self._idle_machine.on_sink_mute_change(IdlePlaybackState.from_status(self.status)))
        if "playout" in updates:
            self._take_air_host_offset(updates["playout"])
        if mpris_snapshot is not None:
            self._sync_mpris_status(mpris_snapshot, sync_volume=("volume" in updates))
        self.sync_air_subscription()

    def _sync_mpris_status(self, snapshot: dict[str, object], *, sync_volume: bool = False) -> None:
        """Schedule AVRCP/MPRIS property sync from native Sendspin status."""
        mac = getattr(self.bt_manager, "mac_address", None) if self.bt_manager is not None else None
        if not mac:
            return
        try:
            from sendspin_bridge.services.audio.mpris_player import get_registry, sync_status_to_mpris

            reg = get_registry()
            if reg.get(mac) is None:
                return
            coro = sync_status_to_mpris(mac, snapshot, reg, sync_volume=sync_volume)
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                main_loop = bridge_runtime_state.get_main_loop()
                if main_loop is not None and main_loop.is_running():
                    asyncio.run_coroutine_threadsafe(coro, main_loop)
                else:
                    coro.close()
                return
            loop.create_task(coro)
        except Exception as exc:
            logger.debug("[%s] Failed to schedule MPRIS status sync: %s", self.player_name, exc)

    # ── Air sensor subscription ──────────────────────────────────────────

    def _air_wanted(self) -> bool:
        """Subscribed while the daemon advertises v1, the speaker is connected, managed, awake."""
        mac = getattr(self.bt_manager, "mac_address", None) if self.bt_manager is not None else None
        return bool(
            not self._air_retired
            and mac
            and self.bt_management_enabled
            and self.status.get("bluetooth_connected")
            and not self.status.get("bt_standby")
            and self.is_running()
            and AIR_ENVELOPE_VERSION in self.air_accepts
        )

    def sync_air_subscription(self) -> None:
        """Follow the edges of the subscription conditions (any thread; cheap with the switch off)."""
        self._remember_air_source()
        service = get_air_sensor_service()
        if service is None and self._air_subscribed_to is None:
            return
        with self._air_lock:
            want = service is not None and self._air_wanted()
            current = self._air_subscribed_to
            if current is not None and (not want or current is not service):
                current.unsubscribe(self._air_subscribed_mac or "")
                self._air_subscribed_to = self._air_subscribed_mac = None
            if want and self._air_subscribed_to is None and service is not None:
                mac = str(self.bt_manager.mac_address).upper()  # type: ignore[union-attr]
                service.subscribe(mac)
                self._air_subscribed_to, self._air_subscribed_mac = service, mac
        if service is None:
            return
        if self._air_calibration_current():
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is service.loop:
            self._send_air_calibration_once()
        else:
            # Writes to the daemon's stdin happen on the loop only.
            with contextlib.suppress(RuntimeError):
                service.loop.call_soon_threadsafe(self._send_air_calibration_once)

    def _remember_air_source(self) -> None:
        """Keep the codec, SBC rate and adapter of the daemon's snapshot past a respawn."""
        info = self.status.get("air_sensor")
        if not isinstance(info, dict):
            return
        seen = dict(self._air_last_seen or {})
        for key in ("codec", "rate", "adapter"):
            if info.get(key) is not None:
                seen[key] = info[key]
        self._air_last_seen = seen

    def _air_calibration_key(self) -> tuple[str | None, int | None, str | None]:
        """(codec, SBC rate, adapter MAC) the speaker plays with now, as far as known.

        The daemon's snapshot first, then the last one seen (a respawn), then the connection
        (``bt_codec_name``, the adapter the speaker is connected through); the rate only
        comes from a daemon.
        """
        info = self.status.get("air_sensor")
        current: dict[str, Any] = info if isinstance(info, dict) else {}
        seen = self._air_last_seen or {}

        def pick(key: str) -> Any:
            value = current.get(key)
            return value if value is not None else seen.get(key)

        codec = pick("codec")
        if not isinstance(codec, str) or not codec:
            name = self.status.get("bt_codec_name")
            codec = name if isinstance(name, str) and name else None
        rate = pick("rate")
        adapter = normalize_mac(pick("adapter"))
        if not adapter and self.bt_manager is not None:
            adapter = normalize_mac(getattr(self.bt_manager, "effective_adapter_mac", None))
        return (
            codec.lower() if codec else None,
            rate if isinstance(rate, int) and not isinstance(rate, bool) else None,
            adapter or None,
        )

    def _calibrated_profile_snapshot(self) -> dict[str, Any] | None:
        if isinstance(self._last_calibrated_profile, dict):
            return self._last_calibrated_profile
        if not self.delay_profiles_map:
            return None
        current_delay = self.status.get("static_delay_ms")
        current_codec = self.status.get("static_delay_codec")
        norm_codec = current_codec.strip().lower() if isinstance(current_codec, str) and current_codec.strip() else None
        candidates = list(self.delay_profiles_map.values())
        if isinstance(current_delay, (int, float)) and not isinstance(current_delay, bool):
            by_delay = [
                p for p in candidates if round(float(p.get("static_delay_ms", -1))) == round(float(current_delay))
            ]
            if norm_codec:
                by_codec = [p for p in by_delay if p.get("codec") == norm_codec]
                if by_codec:
                    by_delay = by_codec
            if by_delay:
                candidates = by_delay
        elif norm_codec:
            by_codec = [p for p in candidates if p.get("codec") == norm_codec]
            if by_codec:
                candidates = by_codec
        if not candidates:
            return None
        candidates.sort(key=lambda entry: str(entry.get("updated_at") or ""), reverse=True)
        return candidates[0]

    def _resolve_air_host_target(self) -> tuple[float | None, str | None, int | None, str | None]:
        """Cached host-side A2DP offset ``P`` (ms) and key for the active codec/rate/adapter."""
        codec, rate, adapter = self._air_calibration_key()
        if not self.air_host_offset_map:
            return None, codec, rate, adapter
        offset = resolve_air_host_offset({"air_host_offset": self.air_host_offset_map}, codec, rate, adapter)
        return offset, codec, rate, adapter

    def _air_calibration_current(self) -> bool:
        """Whether the running daemon already has the current host-offset seed."""
        proc = self._daemon_proc
        return (
            proc is not None
            and proc is self._air_calibrated_proc
            and self._resolve_air_host_target() == self._air_calibrated_value
        )

    def _send_air_calibration_once(self) -> None:
        """Loop only: push cached host-offset seed to every daemon advertising ``accepts``."""
        proc = self._daemon_proc
        if not self.is_running() or AIR_ENVELOPE_VERSION not in self.air_accepts or self._air_retired:
            self._air_calibrated_proc = None
            return
        target = self._resolve_air_host_target()
        if proc is self._air_calibrated_proc and target == self._air_calibrated_value:
            return
        changed = target != self._air_calibrated_value
        offset_ms, codec, rate, adapter = target
        if self.send_air_command(SetAirHostOffset(offset_ms=offset_ms, codec=codec, rate=rate, adapter=adapter)):
            self._air_calibrated_proc, self._air_calibrated_value = proc, target
            if changed:
                logger.info(
                    "[%s] Air host-offset seed applied: %s (codec %s, rate %s, adapter %s)",
                    self.player_name,
                    "none" if offset_ms is None else f"{offset_ms:+.1f} ms",
                    codec,
                    rate,
                    adapter,
                )

    def _take_air_host_offset(self, playout: object) -> None:
        """Persist one clean-start host-offset sample from ``playout.air_host_offset``."""
        sample = playout.get("air_host_offset") if isinstance(playout, dict) else None
        proc = self._daemon_proc
        if not isinstance(sample, dict) or self._air_retired or proc is None:
            return
        seq = sample.get("seq")
        if not isinstance(seq, int) or isinstance(seq, bool):
            return
        parsed = None
        with self._air_lock:
            seen = self._air_host_offset_seen
            if seen is not None and seen[0] is proc and seen[1] == seq:
                return
            self._air_host_offset_seen = (proc, seq)
            parsed = self._valid_air_host_offset_sample(sample)
            if parsed is not None:
                key, offset_ms = parsed
                try:
                    self.air_host_offset_map = record_air_host_offset(
                        self.air_host_offset_map,
                        key,
                        offset_ms,
                        datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    )
                except Exception as exc:
                    logger.debug(
                        "[%s] Air host-offset sample not usable: %s (%r)",
                        self.player_name,
                        type(exc).__name__,
                        sample,
                    )
                    return
        if parsed is None:
            logger.debug("[%s] Ignoring invalid air host-offset sample: %r", self.player_name, sample)
            return
        key, offset_ms = parsed
        owner_id = self.config_id or self.player_id
        if owner_id:
            self._air_host_offset_writes += 1
            self._schedule_persist(
                f"air_host_offset:{self._air_host_offset_writes}",
                lambda pid, val: save_air_host_offset_sample(pid, key, val),
                owner_id,
                offset_ms,
            )
        logger.info(
            "[%s] Recorded air host-offset sample %+.1f ms (codec %s, rate %s, adapter %s)",
            self.player_name,
            offset_ms,
            *key,
        )

    @staticmethod
    def _valid_air_host_offset_sample(sample: dict) -> tuple[tuple[str, int, str], float] | None:
        """``(key, offset_ms)`` of a valid clean-start host-offset sample, else ``None``."""
        codec, rate, adapter = sample.get("codec"), sample.get("rate"), normalize_mac(sample.get("adapter"))
        if not isinstance(codec, str) or not codec.strip() or not adapter:
            return None
        if not isinstance(rate, int) or isinstance(rate, bool) or rate <= 0:
            return None
        value = sample.get("offset_ms")
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            return None
        offset_ms = float(value)
        if not -300.0 <= offset_ms <= 300.0:
            return None
        return (codec.strip().lower(), rate, adapter), offset_ms

    def retire_air_subscription(self) -> None:
        """The player was removed: unsubscribe now and never again (late daemon status included)."""
        self._air_retired = True
        self.sync_air_subscription()

    # ── Idle disconnect timer ────────────────────────────────────────────

    def _sink_monitor_active(self) -> bool:
        """Return True when a PA sink monitor is running for this bridge.

        Checks whether the monitor loop is live.  The per-device sink
        registration may happen later (once BT audio is configured), but
        the fallback daemon-flag timer must be suppressed as soon as the
        monitor is running — registration fires the correct callback
        immediately when it arrives.
        """
        sm = getattr(self, "_sink_monitor", None)
        return sm is not None and sm.available

    def _on_sink_active(self) -> None:
        """Called by SinkMonitor when the PA sink enters ``running``."""
        self._apply_idle_actions(self._idle_machine.on_sink_active(IdlePlaybackState.from_status(self.status)))

    def _on_sink_idle(self) -> None:
        """Called by SinkMonitor when the PA sink leaves ``running``."""
        self._apply_idle_actions(self._idle_machine.on_sink_idle(IdlePlaybackState.from_status(self.status)))

    # ── Executing what the machine decided ───────────────────────────────

    @property
    def _idle_machine(self) -> IdleMachine:
        """The idle decisions for this device, rebuilt when the mode changes."""
        signature = (self.idle_mode, self.idle_disconnect_minutes, self.power_save_delay_minutes)
        cached = getattr(self, "_idle_machine_cache", None)
        if cached is None or cached[0] != signature:
            machine = IdleMachine(
                mode=self.idle_mode,
                idle_disconnect_minutes=self.idle_disconnect_minutes,
                power_save_delay_minutes=self.power_save_delay_minutes,
                sink_monitor_active=self._sink_monitor_active,
            )
            self._idle_machine_cache = (signature, machine)
            return machine
        return cached[1]

    def _apply_idle_actions(self, actions: list) -> None:
        """Carry out the machine's decisions — timers, sinks, subprocess."""
        for action in actions:
            if isinstance(action, CancelIdleTimer):
                self._cancel_idle_timer()
            elif isinstance(action, CancelPowerSaveTimer):
                self._cancel_power_save_timer()
            elif isinstance(action, ArmIdleTimer):
                self._start_idle_timer(action.delay_s)
            elif isinstance(action, ArmPowerSaveTimer):
                self._start_power_save_timer(action.delay_s)
            elif isinstance(action, ExitPowerSave):
                schedule_on_bridge_loop(self._exit_power_save(), description="exit power save")
            elif isinstance(action, ArmSinkMuteWatchdog):
                self._start_sink_mute_watchdog()
            elif isinstance(action, CancelSinkMuteWatchdog):
                self._cancel_sink_mute_watchdog()
            else:  # pragma: no cover — a new action nobody taught the client
                logger.error("[%s] Unhandled idle action %r", self.player_name, action)

    def _start_idle_timer(self, timeout: float | None = None) -> None:
        """Start (or restart) the idle disconnect timer.

        Thread-safe: protected by ``_idle_timer_lock`` to avoid leaked timers
        when called concurrently from the asyncio event loop (sink monitor
        callbacks) and Flask/Waitress threads (``_update_status`` fallback).
        """
        if timeout is None:
            timeout = self.idle_disconnect_minutes * 60

        async def _idle_timeout() -> None:
            try:
                await asyncio.sleep(timeout)
                # Safety guard: re-check conditions that may have changed
                if self.status.get("bt_standby") or self.status.get("bt_waking"):
                    logger.debug("[%s] Idle timer fired but device is standby/waking — skipping", self.player_name)
                    return
                if getattr(self, "idle_mode", "default") != "auto_disconnect":
                    return
                # Check cached PA sink state as a safety net — if the sink
                # monitor missed a "running" event (e.g. brief PA disconnect),
                # this prevents a false standby while audio is actually flowing.
                sm = getattr(self, "_sink_monitor", None)
                sink = getattr(self, "bluetooth_sink_name", None)
                if sm and sink and getattr(sm, "_sink_states", {}).get(sink) == "running":
                    logger.info(
                        "[%s] Idle timer fired but PA sink is running — suppressing standby",
                        self.player_name,
                    )
                    return
                # Secondary safety net: daemon status flags.  These can
                # lag behind PA state on reconnect, but if the daemon says
                # playing=True we should never enter standby.
                if self.status.get("playing") or self.status.get("audio_streaming"):
                    logger.info(
                        "[%s] Idle timer fired but daemon reports active playback "
                        "(playing=%s audio_streaming=%s) — suppressing standby",
                        self.player_name,
                        self.status.get("playing"),
                        self.status.get("audio_streaming"),
                    )
                    return
                logger.info(
                    "[%s] Idle for %d min — entering standby "
                    "(sink_monitor=%s, sink=%s, sink_state=%s, playing=%s, streaming=%s)",
                    self.player_name,
                    self.idle_disconnect_minutes,
                    "active" if sm and getattr(sm, "available", False) else "inactive",
                    sink or "none",
                    getattr(sm, "_sink_states", {}).get(sink, "unknown") if sm and sink else "n/a",
                    self.status.get("playing"),
                    self.status.get("audio_streaming"),
                )
                await self._enter_standby()
            except asyncio.CancelledError:
                return

        with self._idle_timer_lock:
            self._cancel_idle_timer_unlocked()
            self._idle_timer_task = schedule_on_bridge_loop(_idle_timeout(), description="idle timer")

    def _cancel_idle_timer(self) -> None:
        """Cancel any pending idle disconnect timer (thread-safe)."""
        with self._idle_timer_lock:
            self._cancel_idle_timer_unlocked()

    def _cancel_idle_timer_unlocked(self) -> None:
        """Cancel idle timer — must be called with ``_idle_timer_lock`` held."""
        task = self._idle_timer_task
        if task is None:
            return
        self._idle_timer_task = None
        if hasattr(task, "cancel"):
            task.cancel()

    # ── Power save timer ──────────────────────────────────────────────────

    def _start_power_save_timer(self, delay: float | None = None) -> None:
        """Schedule PA sink suspend after ``power_save_delay_minutes``."""
        if delay is None:
            delay = getattr(self, "power_save_delay_minutes", 1) * 60

        async def _ps_timeout() -> None:
            try:
                await asyncio.sleep(delay)
                if self.status.get("bt_standby") or self.status.get("bt_waking"):
                    return
                if self.status.get("playing") or self.status.get("audio_streaming"):
                    return
                if getattr(self, "idle_mode", "default") != "power_save":
                    return
                await self._enter_power_save()
            except asyncio.CancelledError:
                return

        with self._idle_timer_lock:
            self._cancel_power_save_timer_unlocked()
            self._power_save_timer_task = schedule_on_bridge_loop(_ps_timeout(), description="power-save timer")

    def _cancel_power_save_timer(self) -> None:
        """Cancel pending power-save suspend timer (thread-safe)."""
        with self._idle_timer_lock:
            self._cancel_power_save_timer_unlocked()

    def _cancel_power_save_timer_unlocked(self) -> None:
        task = self._power_save_timer_task
        if task is None:
            return
        self._power_save_timer_task = None
        if hasattr(task, "cancel"):
            task.cancel()

    async def _enter_power_save(self) -> None:
        """Suspend the PA sink to release A2DP transport (BT stays connected)."""
        if self.status.get("bt_power_save"):
            return
        sink = self.bluetooth_sink_name
        if not sink:
            return
        from sendspin_bridge.services.audio.pulse import asuspend_sink

        self._mark_suspend_requested()
        ok = await asuspend_sink(sink, True)
        self._mark_suspend_requested()
        if ok:
            self._update_status({"bt_power_save": True})
            logger.info("[%s] Entered power-save (PA sink suspended)", self.player_name)
        else:
            logger.warning("[%s] Failed to suspend PA sink for power-save", self.player_name)

    async def _exit_power_save(self) -> None:
        """Resume the PA sink (re-open A2DP transport)."""
        if not self.status.get("bt_power_save"):
            return
        sink = self.bluetooth_sink_name
        if not sink:
            self._update_status({"bt_power_save": False})
            return
        from sendspin_bridge.services.audio.pulse import asuspend_sink

        ok = await asuspend_sink(sink, False)
        self._update_status({"bt_power_save": False})
        if ok:
            logger.info("[%s] Exited power-save (PA sink resumed)", self.player_name)
        else:
            logger.warning("[%s] Failed to resume PA sink from power-save", self.player_name)

    # ---- Host sink-suspend check (read-only) ----

    _OWN_SUSPEND_WINDOW_S = 2.0

    def _mark_suspend_requested(self, now: float | None = None) -> None:
        """Remember that the bridge itself is suspending (or just suspended) its sink."""
        self._suspend_requested_at = time.monotonic() if now is None else now

    def _bridge_requested_suspend(self, now: float | None = None) -> bool:
        at = self._suspend_requested_at
        if at is None:
            return False
        return ((time.monotonic() if now is None else now) - at) <= self._OWN_SUSPEND_WINDOW_S

    def _on_sink_state_change(self, mac: str, old: str | None, new: str, sink_name: str) -> None:
        """SinkMonitor listener: record a host-initiated suspend of this speaker's sink."""
        own = self.bt_manager.mac_address if self.bt_manager else None
        if not own or str(own).upper() != str(mac).upper():
            return
        bridge_requested = bool(
            self.status.get("bt_power_save") or self.status.get("bt_standby") or self._bridge_requested_suspend()
        )
        self._suspend_observer.on_state(
            old, new, bridge_requested=bridge_requested, connected=bool(self.status.get("bluetooth_connected"))
        )
        self._publish_host_sink_suspends()

    def set_suspend_policy(self, policy: SuspendPolicy | None) -> None:
        """The orchestrator's latest static probe of the host's suspend policy."""
        self._suspend_policy = policy
        self._publish_host_sink_suspends()

    def _publish_host_sink_suspends(self) -> None:
        if self.backend_type != BLUETOOTH:
            return
        snapshot = self._suspend_observer.snapshot(self._suspend_policy)
        if snapshot != self.status.get("host_sink_suspends"):
            warn = bool(snapshot and snapshot.get("warn"))
            if warn and not self._suspend_warned:
                logger.info(
                    "[%s] The host suspends the Bluetooth sink in gaps (%s); see the Bluetooth sink suspend docs",
                    self.player_name,
                    (snapshot or {}).get("reason"),
                )
            self._suspend_warned = warn
            self._update_status({"host_sink_suspends": snapshot})

    def _attach_suspend_listener(self, monitor: object | None) -> None:
        add = getattr(monitor, "add_state_listener", None)
        if add is None or self._suspend_listener_attached or self.backend_type != BLUETOOTH:
            return
        self._suspend_listener_attached = True
        add(self._on_sink_state_change)
        cached = last_suspend_policy()
        if cached is not None and self._suspend_policy is None:
            self.set_suspend_policy(cached)

    # ---- Sink mute watchdog (safety net) ----

    def _start_sink_mute_watchdog(self) -> None:
        """Schedule auto-unmute if sink stays muted without user intent after 30s."""

        async def _watchdog() -> None:
            try:
                await asyncio.sleep(30)
                with self._status_lock:
                    sink_muted = self.status.get("sink_muted")
                    app_muted = self.status.get("muted")
                    bt_connected = self.status.get("bluetooth_connected")
                if not sink_muted or app_muted or not bt_connected:
                    return
                sink = self.bluetooth_sink_name
                if not sink:
                    return
                from sendspin_bridge.services.audio.pulse import aset_sink_mute

                ok = await aset_sink_mute(sink, False)
                if ok:
                    self._update_status({"sink_muted": False})
                    logger.info("[%s] Auto-unmuted sink %s (safety net)", self.player_name, sink)
                else:
                    logger.warning("[%s] Safety-net auto-unmute failed for %s", self.player_name, sink)
            except asyncio.CancelledError:
                return

        with self._idle_timer_lock:
            self._cancel_sink_mute_watchdog_unlocked()
            self._sink_mute_watchdog_task = schedule_on_bridge_loop(_watchdog(), description="sink-mute watchdog")

    def _cancel_sink_mute_watchdog(self) -> None:
        with self._idle_timer_lock:
            self._cancel_sink_mute_watchdog_unlocked()

    def _cancel_sink_mute_watchdog_unlocked(self) -> None:
        task = self._sink_mute_watchdog_task
        if task is None:
            return
        self._sink_mute_watchdog_task = None
        if hasattr(task, "cancel"):
            task.cancel()

    async def _disconnect_bt_for_standby(self) -> bool:
        """Drop the BT link for standby, off the loop and under a lease.

        Both properties matter: a ``bluetoothctl`` disconnect can take ten
        seconds, which used to stall every device's IPC and the status stream,
        and running it while a UI scan holds the controller corrupts both
        operations.  A held adapter means standby simply keeps the link.
        """
        if not self.bt_manager:
            return False
        handle = getattr(self.bt_manager, "adapter_handle", None)
        lease = handle.try_lease(f"standby {self.player_name}") if handle is not None else None
        if lease is None:
            logger.info("[%s] Adapter busy — leaving the BT link up for standby", self.player_name)
            return False
        try:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(bt_executor(), self.bt_manager.disconnect_device)
            return True
        except Exception as exc:
            logger.warning("[%s] BT disconnect on standby failed: %s", self.player_name, exc)
            return False
        finally:
            lease.release()

    async def _connect_bt_for_wake(self) -> bool:
        """Re-establish the BT link on wake, off the loop and under a lease."""
        if not self.bt_manager:
            return False
        handle = getattr(self.bt_manager, "adapter_handle", None)
        lease = handle.try_lease(f"wake {self.player_name}") if handle is not None else None
        if lease is None:
            logger.info(
                "[%s] Adapter busy — leaving the wake reconnect to the monitor loop",
                self.player_name,
            )
            return False
        try:
            loop = asyncio.get_running_loop()
            return bool(await loop.run_in_executor(bt_executor(), self.bt_manager.connect_device))
        except Exception as exc:
            logger.warning("[%s] BT connect on wake failed: %s", self.player_name, exc)
            return False
        finally:
            lease.release()

    # ── Local output (pulse_sink): unplug, replug, rename ────────────────

    def follow_output(self, monitor: Any) -> None:
        """Have *monitor* report this pulse_sink player's output going and coming back."""
        self._output_monitor = monitor
        self._sink_monitor = monitor
        monitor.register_presence(
            self.player_id,
            self.sink_match,
            self.configured_sink,
            self._on_output_present,
            self._on_output_absent,
            current_sink=self.bluetooth_sink_name,
            on_active=self._on_sink_active,
            on_idle=self._on_sink_idle,
            owner=self,
        )

    def stop_following_output(self) -> None:
        monitor = self._output_monitor
        if monitor is not None:
            monitor.unregister_presence(self.player_id, owner=self)

    def _on_output_absent(self) -> None:
        self._schedule_output_change(self._output_lost())

    def _on_output_present(self, sink_name: str) -> None:
        self._schedule_output_change(self._output_found(sink_name))

    def _schedule_output_change(self, coro: Any) -> None:
        try:
            task: asyncio.Future[None] = asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            schedule_on_bridge_loop(coro, description="audio output change")
            return
        self._output_tasks.add(task)
        task.add_done_callback(self._output_tasks.discard)
        task.add_done_callback(self._log_output_change_failure)

    def _log_output_change_failure(self, task: asyncio.Future[None]) -> None:
        """Nobody awaits an output change: its failure would only surface at garbage collection."""
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            logger.error("[%s] Audio output change failed", self.player_name, exc_info=exc)

    def _output_change_lock(self) -> asyncio.Lock:
        if self._output_lock is None:
            self._output_lock = asyncio.Lock()
        return self._output_lock

    async def _output_lost(self) -> None:
        """The output was unplugged: park the daemon on the standby null sink.

        Nothing may play to another output meanwhile, so the only move target
        is the bridge's own null sink; without it the daemon is stopped.
        """
        async with self._output_change_lock():
            daemon_pid = self._daemon_proc.pid if self.is_running() and self._daemon_proc else None
            self._mark_output_missing("sink_missing")
            if not daemon_pid:
                return
            from sendspin_bridge.services.audio import pulse

            if not await pulse.aensure_null_sink():
                logger.warning("[%s] No standby sink — stopping the player until its output is back", self.player_name)
                await self.stop_sendspin()
                return
            try:
                await self.send_command(SetStandby(sink=pulse.STANDBY_SINK_NAME))
                await self.send_available(False)
            except IPCError as exc:
                logger.debug("[%s] set_standby IPC failed (daemon may have exited): %s", self.player_name, exc)
            moved = await pulse.amove_pid_sink_inputs(daemon_pid, pulse.STANDBY_SINK_NAME)
            logger.info("[%s] Output unplugged — moved %d stream(s) to the standby sink", self.player_name, moved)

    async def _output_found(self, sink_name: str) -> None:
        """The output is back (possibly renamed): play to it again, or start the player."""
        async with self._output_change_lock():
            if not self.running:
                return
            was_missing = bool(self.status.get("sink_missing"))
            await self._adopt_output(sink_name, method=None)
            daemon = self._daemon_proc if self.is_running() else None
            if daemon is not None:
                from sendspin_bridge.services.audio import pulse

                try:
                    await self.send_command(SetStandby(sink=sink_name))
                    await self.send_available(True)
                except IPCError as exc:
                    logger.debug("[%s] set_standby IPC failed: %s", self.player_name, exc)
                moved = await pulse.amove_pid_sink_inputs(daemon.pid, sink_name)
                logger.info("[%s] Output back as %s — moved %d stream(s)", self.player_name, sink_name, moved)
            if was_missing:
                device_events.publish_device_event(
                    self._event_device_id(),
                    DeviceEventType.SINK_RESTORED,
                    message=f"Audio output is back: {sink_name}",
                    details={"sink": sink_name},
                )
        if daemon is None:
            # Outside the lock: the spawn takes it to read the sink it plays to.
            await self.start_sendspin()

    async def _adopt_output(self, sink_name: str, *, method: str | None) -> None:
        """Play to *sink_name* from now on; a new name is saved to the config."""
        self.bluetooth_sink_name = sink_name
        self._update_status(
            {"audio_sink": sink_name, "sink_missing": False, "sink_match_status": "ok"},
        )
        if sink_name == self.configured_sink:
            return
        from sendspin_bridge.services.bluetooth.device_activation import record_rematched_sink

        previous = self.configured_sink
        self.configured_sink = sink_name
        if self._output_monitor is not None:
            self._output_monitor.set_presence_stored_name(self.player_id, sink_name)
        # A config write: off the loop that serves every player's IPC.
        await asyncio.get_running_loop().run_in_executor(
            None, record_rematched_sink, self.player_id, previous, sink_name, method
        )

    def _mark_output_missing(self, match_status: str) -> None:
        """No output to play to: never start, and say so once if it was there."""
        was_present = self.bluetooth_sink_name is not None
        self.bluetooth_sink_name = None
        self._update_status({"sink_missing": True, "sink_match_status": match_status, "bt_power_save": False})
        if was_present:
            device_events.publish_device_event(
                self._event_device_id(),
                DeviceEventType.SINK_LOST,
                level="warning",
                message="Audio output unplugged — the player waits on the standby sink",
                details={"sink": self.configured_sink, "status": match_status},
            )

    async def _rematch_output(self) -> None:
        """Before a (re)start: find the output again rather than trust a stale name."""
        monitor = self._output_monitor
        if monitor is None or not monitor.has_presence(self.player_id):
            return
        from sendspin_bridge.services.audio.sink_inventory import SinkInventoryUnavailable

        try:
            found = await monitor.rematch(self.player_id)
        except SinkInventoryUnavailable as exc:
            # PulseAudio is unreachable — so is any other output; keep the name.
            logger.debug("[%s] Could not re-read the audio outputs: %s", self.player_name, exc)
            return
        if found.status == "ok" and found.sink is not None:
            await self._adopt_output(found.sink.name, method=found.method)
        else:
            self._mark_output_missing(found.status)

    async def _enter_standby(self, *, reason: str = "idle_timeout", disconnect_bt: bool = True) -> None:
        """Disconnect BT (optionally) and park daemon on null sink to let the speaker save power.

        Phase 2 behavior: daemon stays alive on a PA null sink so the player
        remains visible in MA.  When MA sends play, the bridge auto-reconnects BT.
        """
        if self.status.get("bt_standby"):
            return
        status_updates: dict[str, Any] = {
            "bt_standby": True,
            "bt_standby_since": datetime.now(tz=UTC).isoformat(),
            "bt_released_by": reason,
        }
        if reason == "unexpected_disconnect":
            status_updates["reconnecting"] = False
            status_updates["reconnect_attempt"] = 0
        self._update_status(status_updates)
        # Move daemon streams to null sink instead of killing daemon
        daemon_pid = self._daemon_proc.pid if self._daemon_proc else None
        if daemon_pid:
            from sendspin_bridge.services.audio.pulse import STANDBY_SINK_NAME, aensure_null_sink, amove_pid_sink_inputs

            if await aensure_null_sink():
                # Redirect PULSE_SINK so new streams go to null sink (not missing BT sink)
                try:
                    await self.send_command(SetStandby(sink=STANDBY_SINK_NAME))
                except IPCError as exc:
                    logger.debug("[%s] set_standby IPC failed (daemon may have exited): %s", self.player_name, exc)
                moved = await amove_pid_sink_inputs(daemon_pid, STANDBY_SINK_NAME)
                logger.info("[%s] Moved %d stream(s) to null sink", self.player_name, moved)
            else:
                logger.warning("[%s] Could not create null sink — falling back to daemon stop", self.player_name)
                await self.stop_sendspin()

        # Disconnect BT to save speaker battery (skip when already disconnected)
        if disconnect_bt:
            await self._disconnect_bt_for_standby()
        event_msg = (
            "Speaker entered standby after unexpected disconnect"
            if reason == "unexpected_disconnect"
            else "Speaker entered standby after idle timeout"
        )
        device_events.publish_device_event(
            self._event_device_id(),
            DeviceEventType.BLUETOOTH_STANDBY_ENTERED,
            message=event_msg,
            details={"idle_minutes": self.idle_disconnect_minutes, "reason": reason},
        )
        logger.info("[%s] Entered standby (reason=%s, daemon on null sink)", self.player_name, reason)

    async def enter_standby_on_disconnect(self) -> bool:
        """Park an ``auto_disconnect`` speaker in standby after an unexpected BT drop (#608).

        Returns True when the daemon is parked on the null sink so ``bt_monitor``
        skips reconnect polling and daemon teardown.
        """
        if getattr(self, "idle_mode", "default") != "auto_disconnect":
            return False
        if self.status.get("bt_standby") or self.status.get("bt_waking"):
            return False
        if not self.is_subprocess_running():
            return False
        if not self.status.get("group_id"):
            await self.send_command(Pause(), best_effort=True)
            await asyncio.sleep(0.2)
        await self._enter_standby(reason="unexpected_disconnect", disconnect_bt=False)
        return bool(self.status.get("bt_standby") and self.is_subprocess_running())

    async def _start_in_standby(self) -> bool:
        """Park a Bluetooth speaker on the null sink at bridge startup (#578).

        Returns True when the player was started in standby and the initial BT
        connect should be skipped until Music Assistant starts playback.
        """
        from sendspin_bridge.services.audio.pulse import aensure_null_sink

        if not await aensure_null_sink():
            logger.warning(
                "[%s] Could not create null sink for start_in_standby — falling back to normal startup connect",
                self.player_name,
            )
            return False
        self._update_status(
            {
                "bt_standby": True,
                "bt_standby_since": datetime.now(tz=UTC).isoformat(),
                "bt_released_by": "startup_standby",
            }
        )
        await self.start_sendspin()
        device_events.publish_device_event(
            self._event_device_id(),
            DeviceEventType.BLUETOOTH_STANDBY_ENTERED,
            message="Speaker started in standby",
            details={"reason": "startup_standby"},
        )
        logger.info("[%s] Started in standby (BT not connected, daemon on null sink)", self.player_name)
        return True

    async def wake_from_standby(self) -> None:
        """Begin BT reconnect while keeping daemon alive on null sink.

        Sets ``bt_waking=True`` so bt_monitor reconnects BT without killing
        the daemon.  ``bt_standby`` stays True until ``_reroute_to_bt_sink()``
        successfully moves streams to the BT sink.

        Starts BT reconnect directly via ``run_in_executor`` for minimal
        latency — bt_monitor still handles the post-connect flow.
        """
        if not self.status.get("bt_standby") or self.status.get("bt_waking"):
            return

        self._update_status(
            {
                "bt_waking": True,
                "bt_released_by": None,
            }
        )
        if self.bt_manager:
            self.bt_manager.allow_reconnect()
            self.bt_manager.signal_standby_wake()
            # Kick off BT connect directly — don't wait for bt_monitor's loop.
            await self._connect_bt_for_wake()
        device_events.publish_device_event(
            self._event_device_id(),
            DeviceEventType.BLUETOOTH_STANDBY_EXITED,
            message="Speaker waking from standby",
        )
        logger.info("[%s] Waking from standby — direct BT reconnect started", self.player_name)

    async def _on_standby_play_detected(self) -> None:
        """Auto-wake: MA started playback while in standby — reconnect BT.

        Called from ``_read_subprocess_output()`` when ``playing=True`` arrives
        while ``bt_standby=True``.  The daemon is alive on the null sink;
        audio streams there silently until BT reconnects and streams are moved.
        """
        if not self.status.get("bt_standby") or self.status.get("bt_waking"):
            return
        logger.info("[%s] Play detected during standby — auto-waking", self.player_name)
        await self.wake_from_standby()

    async def _reroute_to_bt_sink(self) -> bool:
        """After BT reconnect, move streams from null sink to the BT sink and reanchor.

        Called from ``_start_sendspin_inner()`` when daemon is still alive after
        standby wake.  Clears ``bt_standby`` / ``bt_waking`` on success.

        Returns ``True`` if streams were rerouted, ``False`` if no streams
        existed (ALSA errors during standby may have destroyed them).
        """
        daemon_pid = self._daemon_proc.pid if self._daemon_proc else None
        if not daemon_pid or not self.bluetooth_sink_name:
            return False
        from sendspin_bridge.services.audio.pulse import amove_pid_sink_inputs

        # Restore PULSE_SINK to BT sink before rerouting so future streams target it
        try:
            # Name the sink: a daemon started in standby has the null sink as its default.
            await self.send_command(SetStandby(sink=self.bluetooth_sink_name))
        except IPCError as exc:
            logger.debug("[%s] set_standby clear IPC failed: %s", self.player_name, exc)
        moved = await amove_pid_sink_inputs(daemon_pid, self.bluetooth_sink_name)
        # Clear standby state regardless of streams moved
        self._update_status(
            {
                "bt_standby": False,
                "bt_standby_since": None,
                "bt_waking": False,
            }
        )
        # SinkMonitor may have fired on_idle while bt_standby was still True
        # (race window).  Re-arm the idle timer now that standby is cleared.
        sm = getattr(self, "_sink_monitor", None)
        sink = getattr(self, "bluetooth_sink_name", None)
        if sm and sink and getattr(sm, "_sink_states", {}).get(sink) != "running":
            self._on_sink_idle()
        if moved > 0:
            logger.info("[%s] Rerouted %d stream(s) to BT sink %s", self.player_name, moved, self.bluetooth_sink_name)
            try:
                await self.send_command(Reconnect(delay_s=1.0))
            except IPCError as exc:
                logger.debug("[%s] reanchor IPC failed after wake: %s", self.player_name, exc)
            else:
                logger.info("[%s] Sent reanchor after wake", self.player_name)
            return True

        # No streams survived (ALSA errors destroyed them) — trigger MA
        # reconnect inside the daemon.  This is much faster than a full
        # subprocess restart because it skips process spawn + mDNS registration.
        logger.info("[%s] No streams to reroute — sending MA reconnect to daemon", self.player_name)
        try:
            await self.send_command(Reconnect(delay_s=0.5))
        except IPCError as exc:
            logger.debug("[%s] MA reconnect IPC failed: %s", self.player_name, exc)
        return True

    def _cancel_ma_reconnect_task(self) -> None:
        task = self._ma_reconnect_task
        if task is not None and not task.done():
            task.cancel()
        self._ma_reconnect_task = None

    def _clear_ma_reconnecting(self) -> None:
        self._cancel_ma_reconnect_task()
        if self.get_status_value("ma_reconnecting", False):
            self._update_status({"ma_reconnecting": False})

    def _schedule_ma_reconnect_timeout(self) -> None:
        self._cancel_ma_reconnect_task()

        async def _timeout_clear() -> None:
            try:
                await asyncio.sleep(_MA_RECONNECT_TIMEOUT_S)
                if self.get_status_value("ma_reconnecting", False):
                    self._update_status({"ma_reconnecting": False})
            except asyncio.CancelledError:
                return

        self._ma_reconnect_task = asyncio.create_task(_timeout_clear())

    def _mark_ma_reconnecting(self) -> None:
        if not self.get_status_value("ma_reconnecting", False):
            self._update_status({"ma_reconnecting": True})
        self._schedule_ma_reconnect_timeout()

    # ── BluetoothManagerHost protocol implementation ──────────────────

    def update_status(self, updates: dict) -> None:
        """Public status update entry point (BluetoothManagerHost protocol)."""
        self._update_status(updates)

    def get_status_value(self, key: str, default=None):
        """Thread-safe single-value read (BluetoothManagerHost protocol)."""
        with self._status_lock:
            return self.status.get(key, default)

    def is_subprocess_running(self) -> bool:
        """Check if daemon subprocess is alive (BluetoothManagerHost protocol)."""
        return self.is_running()

    # ── Spawn history & pattern detection (issue #291 follow-up) ───────────

    def recent_spawn_records(self, n: int = 5) -> list[dict[str, Any]]:
        """A JSON-serialisable view of the last *n* spawns, for diagnostics."""
        return self._supervisor.recent(n)

    @property
    def restart_delay(self) -> float:
        """The backoff the next daemon restart would wait, in seconds.

        Read by the diagnostics bundle and the demo dashboard: they used to
        reach for the client's own attribute, and reported the default rather
        than the delay actually in force once the supervisor took it over.
        """
        return self._supervisor.restart_delay

    async def stop_subprocess(self) -> None:
        """Stop the daemon subprocess (BluetoothManagerHost protocol)."""
        await self.stop_sendspin()

    async def start_subprocess(self) -> None:
        """Start the daemon subprocess (BluetoothManagerHost protocol)."""
        await self.start_sendspin()

    async def send_command(self, cmd: Command, *, best_effort: bool = False) -> None:
        """Send a typed :class:`Command` to the daemon subprocess stdin.

        By default (``best_effort=False``), write/drain failures on a live
        subprocess raise :class:`IPCError` so transactional callers can avoid
        committing inconsistent parent state. Callers in background monitor
        loops pass ``best_effort=True`` so concurrent daemon shutdown does not
        crash their tasks.
        """
        try:
            await self._ipc_transport.send(self._daemon_proc, cmd)
        except IPCError as exc:
            if not best_effort:
                raise
            logger.debug("[%s] %s IPC failed: %s", self.player_name, type(cmd).__name__, exc)

    def get_subprocess_pid(self) -> int | None:
        """Return daemon subprocess PID if alive (BluetoothManagerHost protocol)."""
        proc = self._daemon_proc
        if proc is not None and proc.returncode is None:
            return proc.pid
        return None

    @property
    def sendspin_client_id(self) -> str | None:
        """The client id the daemon says hello with (its identity key)."""
        return self.status.get("sendspin_client_id") or None

    @property
    def ma_player_id(self) -> str:
        """The id Music Assistant knows this speaker by.

        The player MA learned for us from ``players/all`` first, else the
        Sendspin client id MA registered, else our own player id.
        """
        from sendspin_bridge.services.music_assistant.ma_runtime_state import get_ma_player_id

        return get_ma_player_id(self.player_id) or self.sendspin_client_id or self.player_id

    def get_ip_address(self) -> str:
        """Get the primary IP address of this machine"""
        from sendspin_bridge.config import get_local_ip

        return get_local_ip() or "unknown"

    async def _status_monitor_loop(self):
        """Periodic status monitoring loop (BT state + daemon health)."""
        logger.debug("Status monitoring loop started")
        while self.running:
            try:
                if self.bt_manager:
                    # Read cached connected flag — monitor_and_reconnect() polls
                    # is_device_connected() on its own schedule and keeps this up-to-date,
                    # so we avoid a redundant bluetoothctl subprocess here.
                    bt_connected = self.bt_manager.connected
                    if bt_connected != self.status["bluetooth_connected"]:
                        self._update_status(
                            {
                                "bluetooth_connected": bt_connected,
                                "bluetooth_connected_at": datetime.now(tz=UTC).isoformat(),
                            }
                        )
                    self._sync_bt_profile_status()

                # Check daemon subprocess health
                if self._daemon_proc is not None:
                    if self._daemon_proc.returncode is not None:
                        # Subprocess exited — capture exit context (#291).
                        exit_code = self._daemon_proc.returncode
                        sig = -exit_code if exit_code is not None and exit_code < 0 else None
                        tail: list[str] = []
                        try:
                            tail = self._stderr_service.tail() if self._stderr_service else []
                        except Exception:
                            tail = []
                        was_unexpected = not self._explicit_stop_pending
                        if self._current_spawn is not None:
                            now_ts = datetime.now(tz=UTC)
                            self._current_spawn.exit_at = now_ts
                            self._current_spawn.exit_code = exit_code
                            self._current_spawn.signal = sig
                            self._current_spawn.lifetime_s = (now_ts - self._current_spawn.spawn_at).total_seconds()
                            self._current_spawn.stderr_tail = list(tail)
                            self._current_spawn.unexpected = was_unexpected
                            spawn_pid = self._current_spawn.pid
                            lifetime = self._current_spawn.lifetime_s
                        else:
                            spawn_pid = 0
                            lifetime = None
                        self._current_spawn = None
                        self._explicit_stop_pending = False

                        status_updates: dict[str, Any] = {
                            "server_connected": False,
                            "connected": False,
                            # The sensor belonged to the daemon that exited.
                            "air_sensor": None,
                            "group_name": None,
                            "group_id": None,
                            "pairing_pin": None,
                            "pairing_window_open": False,
                            "pairing_state": (
                                "unpaired" if load_config().get("SENDSPIN_PAIRING", False) else "disabled"
                            ),
                        }
                        # Surface exit context as last_error so the device card
                        # and diagnostics report show *something* even when the
                        # daemon exits cleanly (no stderr traceback, no IPC
                        # error envelope) — the issue #291 silent-exit pattern.
                        if was_unexpected and lifetime is not None:
                            tail_snippet = " | ".join(tail[-3:]) if tail else "<no stderr>"
                            status_updates["last_error"] = (
                                f"Sendspin daemon exited after {lifetime:.1f}s "
                                f"(code={exit_code}, signal={sig}); tail: {tail_snippet}"
                            )
                            status_updates["last_error_at"] = datetime.now(tz=UTC).isoformat()
                        self._update_status(status_updates)

                        recurring = self._supervisor.repeating_lifetime()
                        if recurring is not None:
                            logger.warning(
                                "[%s] Daemon dies at consistent ~%.1fs intervals over the last 3 spawns "
                                "— likely a connection-handshake timeout. Check SENDSPIN_SERVER / "
                                "SENDSPIN_PORT and that Music Assistant's Sendspin provider is enabled.",
                                self.player_name,
                                recurring,
                            )
                            self._update_status({"daemon_recurring_lifetime_s": recurring})
                        elif self.status.get("daemon_recurring_lifetime_s") is not None:
                            self._update_status({"daemon_recurring_lifetime_s": None})

                        self._clear_ma_reconnecting()
                        self._daemon_proc = None
                        # Don't restart if BT is disconnected — monitor_and_reconnect
                        # will call start_sendspin() once BT reconnects.
                        decision = self._supervisor.on_death(
                            bt_connected=self.bt_manager.connected if self.bt_manager else None
                        )
                        if isinstance(decision, Halted):
                            await asyncio.sleep(decision.delay_s)
                        elif isinstance(decision, RestartAfter):
                            logger.warning(
                                "[%s] Daemon subprocess exited (PID %d): code=%s signal=%s "
                                "lifetime=%s; restarting in %.0fs",
                                self.player_name,
                                spawn_pid,
                                exit_code,
                                sig,
                                f"{lifetime:.1f}s" if lifetime is not None else "unknown",
                                decision.delay_s,
                            )
                            await asyncio.sleep(decision.delay_s)
                            await self.start_sendspin()
                        else:
                            logger.info("Daemon subprocess stopped; waiting for BT to reconnect")
                    else:
                        # Daemon alive — clear backoff, halt and bind-failure state
                        self._supervisor.on_alive()
                        if self._bind_failures:
                            self._bind_failures = 0

                # Zombie playback watchdog: playing=True but no audio data for too long
                self._check_zombie_playback()

                await asyncio.sleep(5)
            except Exception as e:
                logger.error("Error updating status: %s", e)
                await asyncio.sleep(5)

    def _check_zombie_playback(self) -> None:
        """Detect zombie state (playing=True, streaming=False) and schedule restart.

        Only triggers when audio has NEVER arrived in the current play session.
        If audio was streaming before within the same ongoing play session
        (re-anchor, group resync, track change),
        PA buffers keep playing — this is normal, not a zombie.
        """
        need_restart = False
        elapsed = 0.0
        restart_count = 0
        with self._status_lock:
            need_restart, elapsed, restart_count = self._playback_health.check_zombie_playback(
                is_playing=bool(self.status.get("playing")),
                is_streaming=bool(self.status.get("audio_streaming")),
                daemon_alive=self._daemon_proc is not None and self._daemon_proc.returncode is None,
                now=time.monotonic(),
            )

        if not need_restart:
            return

        logger.warning(
            "[%s] Zombie playback detected: playing=True but no audio for %.0fs "
            "(restart %d/%d) — restarting subprocess",
            self.player_name,
            elapsed,
            restart_count,
            self._playback_health.max_zombie_restarts,
        )
        # Schedule restart on the event loop (we're called from an async context)
        asyncio.create_task(self._zombie_restart())

    async def _zombie_restart(self) -> None:
        """Restart subprocess to recover from zombie playback."""
        await self._restart_daemon(settle_s=1.0)

    def _headset_owns_link(self) -> bool:
        """Whether the Source feed owns this link: a Microphone hand-off is under way or stuck."""
        from sendspin_bridge.services.bluetooth.headset import owns_link

        mac = getattr(getattr(self, "bt_manager", None), "mac_address", None)
        return isinstance(mac, str) and owns_link(mac)

    async def start_sendspin(self) -> None:
        """Start the sendspin daemon as an isolated subprocess with PULSE_SINK routing."""
        from sendspin_bridge.services.bluetooth.headset import get_headset_profiles

        mac = getattr(getattr(self, "bt_manager", None), "mac_address", None)
        if isinstance(mac, str) and mac:
            if self._headset_owns_link():
                return
            async with get_headset_profiles().player_start(mac) as allowed:
                if allowed:
                    await self._start_sendspin_owned()
            return
        await self._start_sendspin_owned()

    async def _start_sendspin_owned(self) -> None:
        lock = self._start_sendspin_lock
        if lock is None:
            await self._start_sendspin_inner()
            return
        self._start_sendspin_requests += 1
        if lock.locked():
            logger.debug("[%s] start_sendspin already in progress, queueing follow-up run", self.player_name)
            return
        async with lock:
            while self._start_sendspin_processed < self._start_sendspin_requests:
                self._start_sendspin_processed = self._start_sendspin_requests
                await self._start_sendspin_inner()

    def _config_entry(self, config: dict) -> dict:
        """This player's entry in *config*'s ``players`` (empty when it has none)."""
        entry = find_player_by_id(config, self.config_id) if self.config_id else None
        mac = getattr(self.bt_manager, "mac_address", None)
        if entry is None and isinstance(mac, str) and mac:
            entry = find_player_by_mac(config, mac)
        return entry or {}

    async def _resolve_own_server(self) -> OwnServer | None:
        """The Music Assistant this bridge belongs to, as far as its configuration says."""
        config = load_config()
        if not config.get("SENDSPIN_OWN_SERVER_ONLY", True):
            return None
        from sendspin_bridge.services.music_assistant.ma_runtime_state import get_ma_api_credentials

        try:
            return await resolve_own_server(
                sendspin_server=self.server_host,
                ma_api_urls=[config.get("MA_API_URL"), get_ma_api_credentials()[0]],
            )
        except Exception as exc:
            logger.debug("[%s] Could not work out the bridge's Music Assistant: %s", self.player_name, exc)
            return None

    def _sync_bt_profile_status(self) -> None:
        """Copy the Bluetooth manager's profile evidence into the device status."""
        manager = getattr(self, "bt_manager", None)
        if manager is None:
            return
        updates: dict[str, Any] = {}
        for name in ("a2dp_available", "hfp_available", "microphone_available", "profile_mode"):
            value = getattr(manager, name, None)
            if name == "microphone_available":
                value = getattr(manager, "hfp_available", None)
            if value is not None and self.status.get(name) != value:
                updates[name] = value
        if updates:
            self._update_status(updates)

    async def retry_a2dp(self) -> bool:
        """Retry on the bridge loop through the profile owner, never a worker thread."""
        from sendspin_bridge.services.bluetooth.headset import get_headset_profiles

        manager = getattr(self, "bt_manager", None)
        if manager is None or not manager.connected:
            return False
        return await get_headset_profiles().retry_a2dp(manager.mac_address)

    async def _start_sendspin_inner(self) -> None:
        """Spawn daemon_process.py subprocess with PULSE_SINK in its environment."""
        if self._headset_owns_link():
            # The Source feed has taken the card (microphone) or is restoring
            # it; it resumes the Player itself once the A2DP sink is proven.
            logger.debug("[%s] Source capture owns the link — not starting the daemon", self.player_name)
            return
        is_pulse_sink = getattr(self, "backend_type", BLUETOOTH) == PULSE_SINK
        if is_pulse_sink:
            await self._rematch_output()
        if is_pulse_sink and not self.bluetooth_sink_name:
            # Without its sink the daemon would play to the default sink —
            # someone else's output.  It starts once the sink is found.
            logger.info("[%s] Audio output not present — player not started", self.player_name)
            self._update_status({"sink_missing": True})
            return
        if is_pulse_sink and self.reset_output_on_start and self.bluetooth_sink_name:
            self.reset_output_on_start = False
            from sendspin_bridge.services.audio import pulse

            self._mark_suspend_requested()
            await pulse.asuspend_sink(self.bluetooth_sink_name, True)
            self._mark_suspend_requested()
            await pulse.asuspend_sink(self.bluetooth_sink_name, False)
        try:
            # Pre-flight gate (#291): refuse to spawn when SENDSPIN_SERVER is
            # malformed (scheme prefix, embedded port, slashes, whitespace).
            # The web-UI form rejects these values up front and the migration
            # check warns on stored ones, but a raw config.json edit or
            # addon-options.json edit could still slip through.  Without this
            # gate we'd build `ws://http://host:port:port/sendspin` and the
            # daemon would silently exit at the websockets open_timeout (~10s)
            # with no traceback — exactly the issue #291 scenario.
            server_issue = validate_sendspin_server_format(self.server_host)
            if server_issue is not None:
                logger.error(
                    "[%s] %s — refusing to spawn daemon until the value is fixed.",
                    self.player_name,
                    server_issue.message,
                )
                self._update_status(
                    {
                        "last_error": server_issue.message,
                        "last_error_at": datetime.now(tz=UTC).isoformat(),
                        "server_connected": False,
                    }
                )
                return

            # Configure BT audio sink if not yet done (offloaded to executor
            # because configure_bluetooth_audio is a blocking call that sleeps
            # during sink discovery retries — up to ~18 s).
            if self.bt_manager and self.bt_manager.connected and not self.bluetooth_sink_name:
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, self.bt_manager.configure_bluetooth_audio)
            if not is_pulse_sink and self.bt_manager:
                self._sync_bt_profile_status()
                # #586: never start a Bluetooth player when the host only
                # registered an HFP profile. The daemon would otherwise play
                # into a call-mode sink and MA would claim playback.
                if (
                    getattr(self.bt_manager, "audio_sink_ready", None) is False
                    and getattr(self.bt_manager, "a2dp_available", None) is False
                ):
                    self._update_status(
                        {
                            "a2dp_available": False,
                            "profile_mode": "hfp_only"
                            if getattr(self.bt_manager, "hfp_available", False)
                            else "unavailable",
                            "sink_missing": True,
                            "playing": False,
                        }
                    )
                    logger.warning(
                        "[%s] A2DP sink is unavailable; not starting the player (#586)",
                        self.player_name,
                    )
                    return

            # Phase 2 standby wake: daemon is alive on null sink — reroute streams
            # to the BT sink instead of spawning a new subprocess.
            if self.is_running() and self.bluetooth_sink_name:
                logger.info(
                    "[%s] Daemon already running — rerouting to BT sink %s",
                    self.player_name,
                    self.bluetooth_sink_name,
                )
                if await self._reroute_to_bt_sink():
                    return
                # Reroute failed (ALSA errors during standby destroyed PA
                # streams) — fall through to full daemon restart.
                logger.info("[%s] Reroute found 0 streams — full daemon restart", self.player_name)

            # Stop any existing subprocess first
            await self.stop_sendspin()

            # Reset play-session tracking for new subprocess
            self._playback_health.reset_for_new_subprocess()

            client_id = self.player_id

            if self.static_delay_ms is not None:
                static_delay_ms = self.static_delay_ms
            else:
                raw_delay_env = os.environ.get("SENDSPIN_STATIC_DELAY_MS", "0")
                try:
                    static_delay_ms = float(raw_delay_env)
                except (TypeError, ValueError):
                    logger.warning(
                        "[%s] Invalid SENDSPIN_STATIC_DELAY_MS=%r; using 0",
                        self.player_name,
                        raw_delay_env,
                    )
                    static_delay_ms = 0.0
                if not math.isfinite(static_delay_ms):
                    static_delay_ms = 0.0
                elif static_delay_ms < 0 or static_delay_ms > 5000:
                    clamped = max(0.0, min(5000.0, static_delay_ms))
                    logger.warning(
                        "[%s] SENDSPIN_STATIC_DELAY_MS=%s out of range; clamped to %.0f",
                        self.player_name,
                        raw_delay_env,
                        clamped,
                    )
                    static_delay_ms = clamped

            server_url: str | None = None
            if self.server_host and self.server_host.lower() not in ("auto", "discover", ""):
                effective_port = self.server_port
                # Always probe (not just when port == DEFAULT). MA's actual
                # Sendspin port is 8927 and the bridge's default flipped from
                # 9000 to 8927 in the issue #291 follow-up.  Users still on
                # an explicit `SENDSPIN_PORT: 9000` would otherwise dial a
                # closed port forever.  The probe returns the configured port
                # immediately if it responds (~10 ms cost in the happy path)
                # and walks the candidate ladder only on failure.
                probed = await _probe_port_if_default(self.server_host, self.server_port)
                if probed is not None and probed != self.server_port:
                    logger.warning(
                        "[%s] Sendspin port %d did not respond, but port %d did — using %d",
                        self.player_name,
                        self.server_port,
                        probed,
                        probed,
                    )
                    effective_port = probed
                server_url = f"ws://{self.server_host}:{effective_port}/sendspin"
                logger.info(
                    "Starting Sendspin player '%s' connecting to %s (port %s)",
                    self.player_name,
                    server_url,
                    self.listen_port,
                )
            else:
                logger.info(
                    "Starting Sendspin player '%s' with auto-discovery (port %s)", self.player_name, self.listen_port
                )

            # Host-side bind preflight: aiosendspin's ClientListener (aiohttp
            # TCPSite) does not auto-shift on EADDRINUSE, so a stale process
            # holding our port would crash the daemon on every restart cycle.
            # Probe the wildcard interface ("0.0.0.0") because the daemon
            # subprocess receives only listen_port in params — its listener
            # binds wildcard by default, so probing a specific listen_host
            # would miss collisions on other interfaces.
            requested_port = int(self.listen_port)
            available_port = find_available_bind_port(requested_port, host="0.0.0.0", max_attempts=DEFAULT_MAX_ATTEMPTS)
            if available_port is None:
                self._bind_failures += 1
                hint = (
                    f"Cannot bind any port in range "
                    f"{requested_port}-{requested_port + DEFAULT_MAX_ATTEMPTS - 1}. "
                    f"Run 'lsof -i :{requested_port}' on the host to find the owner."
                )
                logger.error("[%s] %s", self.player_name, hint)
                self._update_status(
                    {
                        "last_error": hint,
                        "last_error_at": datetime.now(tz=UTC).isoformat(),
                        "port_collision": True,
                    }
                )
                if self._bind_failures >= _MAX_BIND_FAILURES:
                    logger.error(
                        "[%s] %d consecutive bind failures — halting restart loop",
                        self.player_name,
                        self._bind_failures,
                    )
                    self._supervisor.halt()
                return
            if available_port != requested_port:
                logger.info(
                    "[%s] listen_port %d unavailable — auto-shifted to %d",
                    self.player_name,
                    requested_port,
                    available_port,
                )
                self._update_status({"port_collision": True, "active_listen_port": available_port})
            else:
                # Clean start — clear any stale collision flag from a prior cycle
                # so the UI does not show a permanent "port_collision" indicator.
                if self.status.get("port_collision") or self.status.get("active_listen_port") is not None:
                    self._update_status({"port_collision": False, "active_listen_port": None})
            self.listen_port = available_port

            # Pull per-device BT identity from BlueZ so the daemon can advertise
            # the real speaker name + vendor in client/hello.device_info instead
            # of the generic "Sendspin BT Bridge vX" / hostname pair (#237 follow-up).
            # Empty strings on read failure → daemon falls back to bridge identity.
            bt_product_name = ""
            bt_manufacturer = ""
            device = self.bt_manager.device if self.bt_manager else None
            if device is not None:
                # One round trip for both facts: the alias an operator may have
                # given the speaker, and the vendor id behind its modalias.
                identity = await device.identity()
                bt_product_name = identity.name
                bt_manufacturer = vendor_from_modalias(identity.modalias)

            # An unplug may land in any await since the rematch.  The sink is
            # read once under the output-change lock; an unplug during the spawn
            # waits for the daemon to exist and then parks it on the standby sink.
            spawn_guard = self._output_change_lock() if is_pulse_sink else contextlib.nullcontext()
            async with spawn_guard:
                spawn_sink = self.bluetooth_sink_name
                standby_spawn = bool(not is_pulse_sink and not spawn_sink and self.status.get("bt_standby"))
                if standby_spawn:
                    from sendspin_bridge.services.audio.pulse import STANDBY_SINK_NAME

                    spawn_sink = STANDBY_SINK_NAME
                if is_pulse_sink and not spawn_sink:
                    logger.info("[%s] Audio output gone before the start — player not started", self.player_name)
                    self._update_status({"sink_missing": True})
                    return
                own_server = await self._resolve_own_server()
                self._seen_server_delay_seq = 0
                spawn_config = load_config()
                player_cfg = self._config_entry(spawn_config)
                # The switch needs a restart: what counts is whether the air sensor service runs
                # now, not the saved value (toggled at runtime, nothing half-applies).
                air_effective, air_reason = air_sensor_effective(
                    player_cfg, {**spawn_config, "EXPERIMENTAL_AIR_SENSOR": get_air_sensor_service() is not None}
                )
                state_owner_id = str((player_cfg or {}).get("id") or self.config_id or self.player_id or "")
                state_entry = player_state(spawn_config, state_owner_id) if state_owner_id else {}
                self.air_host_offset_map = valid_air_host_offset_map(state_entry.get("air_host_offset"))
                self.delay_profiles_map = valid_delay_profile_map(state_entry.get("delay_profiles"))
                if self.delay_profiles_map:
                    self._update_status({"delay_profiles": self.delay_profiles_map})
                if air_reason != "switch_off":
                    # Switch on: a speaker the sensor is not effective for reports why (its daemon
                    # never builds the sensor); an effective one leaves the value to its daemon.
                    # Switch off: never set (stays None).
                    self._update_status(
                        {"air_sensor": None if air_effective else {"state": "off", "reason": air_reason}}
                    )
                spawn_air_target = self._resolve_air_host_target() if air_effective else (None, None, None, None)
                spawn_air_sensor: dict[str, Any] = {"enabled": True, "host_offset_ms": spawn_air_target[0]}
                params = json.dumps(
                    with_protocol_version(
                        {
                            "player_name": self.player_name,
                            "client_id": str(client_id),
                            "listen_port": self.listen_port,
                            "url": server_url,
                            "static_delay_ms": static_delay_ms,
                            "required_lead_time_ms": self.required_lead_time_ms,
                            "min_buffer_ms": self.min_buffer_ms,
                            "bluetooth_sink_name": spawn_sink,
                            # Where BlueZ actually has this speaker, for the daemon's
                            # own logs and for a bug report to name the controller.
                            "bluetooth_device_path": device.object_path if device is not None else None,
                            "volume": self.status.get("volume", 100),
                            "muted": bool(self.status.get("muted", False)),
                            "settings_dir": f"/tmp/sendspin-{self._safe_id}",
                            "artwork_cache_dir": getattr(self, "artwork_cache_dir", None),
                            "artwork_cache_key": self.player_id,
                            "preferred_format": self.preferred_format,
                            "volume_controller": getattr(self, "volume_controller", "pa"),
                            "config_schema_version": CONFIG_SCHEMA_VERSION,
                            "bt_product_name": bt_product_name,
                            "bt_manufacturer": bt_manufacturer,
                            "require_pairing": bool(spawn_config.get("SENDSPIN_PAIRING", False)),
                            "local_pairing_enabled": bool(os.environ.get("SUPERVISOR_TOKEN")),
                            "own_server": own_server.to_params() if own_server else None,
                            "own_server_only": bool(spawn_config.get("SENDSPIN_OWN_SERVER_ONLY", True)),
                            "compensate_output_latency": bool(spawn_config.get("COMPENSATE_OUTPUT_LATENCY", True)),
                            "playout_diag": bool(spawn_config.get("PLAYOUT_DIAG", False)),
                            # PLAYOUT_SYNC: off (legacy player) / measure / loop.
                            # A speaker that opted out (playout_sync_enabled=false) always runs "off".
                            "playout": {"mode": effective_playout_mode(player_cfg, spawn_config)},
                            # The pre-open (#555) is skipped when the speaker is meant to sleep.
                            "idle_mode": str(getattr(self, "idle_mode", "default") or "default"),
                            "power_save_delay_minutes": int(getattr(self, "power_save_delay_minutes", 1) or 0),
                            "warm_hold_seconds": int(getattr(self, "warm_hold_seconds", 30)),
                            "measurement_mode": bool(getattr(self, "measurement_mode", False)),
                            # EXPERIMENTAL_AIR_SENSOR: only a speaker the sensor is effective for
                            # gets the key; without it the daemon builds nothing (switch off).
                            **({"air_sensor": spawn_air_sensor} if air_effective else {}),
                        }
                    )
                )

                env = os.environ.copy()
                env["PULSE_PROP_application.name"] = f"sendspin-{self.player_id}"
                # The bridge's own environment holds PULSE_LATENCY_MSEC as of start-up; a value
                # saved since (Settings respawns every daemon) must reach the new daemon.
                saved_latency = spawn_config.get("PULSE_LATENCY_MSEC")
                if isinstance(saved_latency, int) and not isinstance(saved_latency, bool) and saved_latency > 0:
                    env["PULSE_LATENCY_MSEC"] = str(saved_latency)
                for cfg_key in ("SENDSPIN_PLAYOUT_DEBUG", "SENDSPIN_AIR_DEBUG", "PLAYOUT_RATE"):
                    if not os.environ.get(cfg_key) and spawn_config.get(cfg_key):
                        env[cfg_key] = "1"
                if (is_pulse_sink or standby_spawn) and spawn_sink:
                    env["PULSE_SINK"] = spawn_sink

                self._daemon_proc = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-m",
                    "sendspin_bridge.services.ipc.daemon_process",
                    params,
                    stdout=asyncio.subprocess.PIPE,
                    stdin=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=env,
                    cwd=os.path.dirname(os.path.abspath(__file__)),
                    limit=1024
                    * 1024,  # 1 MB readline buffer — leaves headroom for occasional fat status frames (track metadata + queue context)
                    # The kernel reaps the daemon if this process dies outright.
                    # Graceful stop is still the normal path; this covers OOM,
                    # `docker kill` and the Supervisor watchdog, after which a
                    # surviving daemon would hold its listen port against the
                    # next start.
                    **spawn_kwargs(),
                )
                if air_effective:
                    # The spawn param already carries it: no command until the value changes.
                    self._air_calibrated_proc, self._air_calibrated_value = self._daemon_proc, spawn_air_target
                self._update_status({"playing": False})
                self._clear_ma_reconnecting()
                self._pending_reconnect_unmute_sync = True

                # Start async tasks to consume subprocess stdout and stderr
                self._daemon_task = asyncio.create_task(self._read_subprocess_output())
                self._stderr_task = asyncio.create_task(self._read_subprocess_stderr())

                handler = self._make_reader_done_handler()
                self._daemon_task.add_done_callback(handler)
                self._stderr_task.add_done_callback(handler)
                logger.info(
                    "Sendspin daemon subprocess started (PID %s) for '%s'", self._daemon_proc.pid, self.player_name
                )
                # Open a spawn-history entry — the death handler fills the rest.
                self._current_spawn = SpawnRecord(
                    pid=int(self._daemon_proc.pid),
                    spawn_at=datetime.now(tz=UTC),
                )
                self._supervisor.record(self._current_spawn)

        except Exception as e:
            logger.error("Failed to start Sendspin daemon subprocess: %s", e)
            self._update_status({"last_error": str(e), "server_connected": False})

    _STDOUT_IDLE_TIMEOUT_SECS: float = 120.0
    _PERSIST_DEBOUNCE_SECS: float = 1.0

    def _take_server_static_delay(self, updates: dict, mac: str | None) -> None:
        """Keep a delay Music Assistant set on the daemon, and only that.

        MA's ``set_output_delay`` is applied inside the daemon, which mirrors
        it into its status with ``static_delay_server_seq`` counted up; a delay
        the bridge sets itself never moves that counter.  On a new count the
        delay becomes the parent's (a warm restart re-spawns with it) and is
        saved to the player's config (a full restart starts with it), labelled
        ``music_assistant``.  Nothing is sent back to the daemon or to MA.
        """
        seq = updates.get("static_delay_server_seq")
        delay = updates.get("static_delay_ms")
        if not isinstance(seq, int) or isinstance(seq, bool) or seq <= self._seen_server_delay_seq:
            return
        if not isinstance(delay, (int, float)) or isinstance(delay, bool):
            return
        self._seen_server_delay_seq = seq
        set_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        from sendspin_bridge.services.audio.speaker_timing import timing_for

        timing_for(self).observe_server(float(delay), set_at)
        logger.info("[%s] Music Assistant set the delay to %.0f ms", self.player_name, delay)

    def _schedule_persist(self, key: str, fn, mac: str, value: float) -> None:
        """Debounce a daemon-driven config write and run it off the loop.

        Mirrors ``routes/api._schedule_volume_persist``: a ``threading.Timer``
        (its own thread, not the asyncio loop) fires ``fn(mac, value)`` after a
        quiet window, and a newer value cancels the pending one.  This keeps the
        synchronous ``config.json`` fsync off the event-loop thread and coalesces
        an MA volume ramp into a single write.
        """
        with self._persist_timers_lock:
            old = self._persist_timers.pop(key, None)
            if old is not None:
                old.cancel()
            timer = threading.Timer(self._PERSIST_DEBOUNCE_SECS, self._run_persist, args=(key, fn, mac, value))
            timer.daemon = True
            self._persist_timers[key] = timer
            timer.start()

    def _run_persist(self, key: str, fn, mac: str, value: float) -> None:
        # Runs on the Timer's own thread — the fsync never touches the loop.
        # Drop this run's entry (keys with a unique suffix would pile up otherwise);
        # a newer timer under the same key stays.
        with self._persist_timers_lock:
            if self._persist_timers.get(key) is threading.current_thread():
                del self._persist_timers[key]
        try:
            fn(mac, value)
        except Exception:  # pragma: no cover - best-effort persistence
            logger.exception("[%s] failed to persist %s=%s", self.player_name, key, value)

    async def _flush_persist_timers(self) -> None:
        """Run the debounced writes still waiting, off the loop (called on stop).

        A stop or warm restart inside the debounce window would otherwise lose
        a delay Music Assistant just set: the respawn uses it, the config not.
        """
        with self._persist_timers_lock:
            pending = [timer for timer in self._persist_timers.values() if not timer.finished.is_set()]
            for timer in pending:
                timer.cancel()
            self._persist_timers.clear()
        for timer in pending:
            await asyncio.to_thread(timer.function, *timer.args)

    def _cancel_persist_timers(self) -> None:
        """Cancel any pending debounced writes (called on stop/teardown)."""
        with self._persist_timers_lock:
            for timer in self._persist_timers.values():
                timer.cancel()
            self._persist_timers.clear()

    def _make_reader_done_handler(self):
        """Build the done-callback for the stdout/stderr reader tasks.

        A reader that dies leaves nobody draining the daemon's stdout.  The
        daemon writes status through a blocking ``print``, so once the 64 KB
        pipe fills its event loop wedges: no commands, no stop, no reconnect,
        while audio keeps playing from the audio thread and the speaker looks
        healthy.  Killing the daemon turns that into a restart the supervisor
        can act on.
        """

        def _on_reader_done(task: asyncio.Task) -> None:
            # A cancelled reader is the bridge stopping it; that path owns the
            # daemon.  Anything else — an exception *or* a quiet return, which
            # the reader does when its process handle is already gone — means
            # the daemon has nobody reading it any more.  Only the exception
            # used to count, and a daemon whose reader simply returned sat
            # blocked in a full pipe with nothing in the log to say so.
            if task.cancelled():
                return
            proc = self._daemon_proc
            if proc is None or proc.returncode is not None:
                return
            error = task.exception()
            if error is None and getattr(self, "_explicit_stop_pending", False):
                # A requested stop: the daemon closes stdout a moment before it
                # exits, so the reader sees EOF while it is still running. The
                # stop path owns it; killing it here cut its shutdown short.
                return
            if error is not None:
                logger.error("[%s] stdout reader error: %s", self.player_name, error)
            else:
                logger.error("[%s] stdout reader stopped while the daemon is still running", self.player_name)
            logger.error(
                "[%s] Killing daemon PID %s — its stdout is no longer being read",
                self.player_name,
                getattr(proc, "pid", "?"),
            )
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            except Exception as exc:
                logger.warning("[%s] Could not kill the unread daemon: %s", self.player_name, exc)

        return _on_reader_done

    async def _read_subprocess_output(self) -> None:
        """Read daemon stdout and merge status into ``self.status``.

        The loop itself belongs to :class:`SubprocessIpcService` — this
        supplies the two things it cannot know: when an idle stretch means a
        dead subprocess, and what a status update should trigger here.
        """
        if self._daemon_proc is None or self._daemon_proc.stdout is None:
            # Nothing to read: the handle went away between the spawn and this
            # task's first run.  Said out loud, because a daemon left with no
            # reader blocks in a full pipe and looks healthy from outside.
            logger.warning("[%s] stdout reader started with no daemon handle", self.player_name)
            return
        await self._ipc_service.read_stream(
            self._daemon_proc.stdout,
            idle_timeout=self._STDOUT_IDLE_TIMEOUT_SECS,
            on_idle=self._stdout_idle,
            on_message=self._handle_daemon_message,
        )

    def _stdout_idle(self) -> bool:
        """True when an idle stdout means the subprocess is gone."""
        proc = self._daemon_proc
        if proc is None or proc.returncode is not None:
            return True
        logger.debug(
            "[%s] subprocess idle (no stdout for %.0fs)",
            self.player_name,
            self._STDOUT_IDLE_TIMEOUT_SECS,
        )
        return False

    async def _handle_daemon_message(self, msg: dict) -> None:
        """Apply one daemon message and run the side effects a status implies."""
        if msg.get("type") != "status":
            self._ipc_service.handle_message(msg)
            return

        # handle_message applies updates atomically via _update_status;
        # use the returned updates dict to detect volume changes without
        # separate lock acquisitions that could race.
        was_playing = self.status.get("playing")
        updates = self._ipc_service.handle_message(msg)
        if not updates:
            return

        if updates.get("server_connected") is True:
            self._clear_ma_reconnecting()
        # Auto-wake: MA started playback while daemon is on null sink
        if not was_playing and updates.get("playing") is True and self.status.get("bt_standby"):
            schedule_on_bridge_loop(self._on_standby_play_detected(), description="standby play detected")
        new_volume = updates.get("volume")
        _mac = self.bt_manager.mac_address if self.bt_manager else None
        if isinstance(new_volume, int) and _mac:
            self._schedule_persist("volume", save_device_volume, _mac, new_volume)
        elif isinstance(new_volume, int) and self.backend_type == PULSE_SINK and self.config_id:
            self._schedule_persist("volume", save_player_volume, self.config_id, new_volume)
        self._take_server_static_delay(updates, _mac)
        # Sync unmute to MA after reconnect (#132) and after
        # initial spawn (the daemon mutes the PA sink during
        # startup to hide format-probe noise; MA polls
        # volume_controller.get_state() in that window and
        # records volume_muted=True even though the bridge
        # never *intended* to be muted).  Wait until the daemon
        # reports ``server_connected=True`` (and MA has resolved
        # our player ID) before clearing ``_pending_reconnect_unmute_sync``,
        # so an early startup frame doesn't fire against an
        # unresolvable UUID in MA 2.11+.  Only succeeds once per
        # (re)spawn so explicit user mute commands aren't
        # overridden (#155).
        if getattr(self, "_pending_reconnect_unmute_sync", False) and (
            updates.get("sink_muted") is False or updates.get("server_connected") is True
        ):
            await self.maybe_sync_pending_unmute()

    async def maybe_sync_pending_unmute(self) -> bool:
        """Sync unmute to MA once the daemon is connected and its PA sink is unmuted."""
        if not getattr(self, "_pending_reconnect_unmute_sync", False) or getattr(self, "_unmute_sync_in_flight", False):
            return False
        if not self.status.get("server_connected") or self.status.get("sink_muted"):
            return False
        self._unmute_sync_in_flight = True
        try:
            ok = await self._sync_unmute_to_ma(force=True)
            if ok:
                self._pending_reconnect_unmute_sync = False
            return ok
        finally:
            self._unmute_sync_in_flight = False

    async def _sync_unmute_to_ma(self, *, force: bool = False) -> bool:
        """Sync PA sink unmute to MA after the daemon's startup-mute window.

        Two related cases:

        1. **BT reconnect (#132)** — daemon unmutes the PA sink after a
           reconnect; MA may still hold muted=True from the previous
           session. Forward the unmute so the two stay in sync.
        2. **Initial daemon spawn (#user-report)** — daemon mutes the PA
           sink during startup to hide format-probe and routing glitches
           (``services/daemon_process.py:685``). MA's first
           ``volume_controller.get_state()`` poll happens during that
           window and reads ``(100, True)``, so MA records
           ``player.volume_muted=True`` in its state.  ~15 s later the
           startup-unmute watcher releases the PA sink mute, but the
           daemon's local ``status["muted"]`` was always ``False`` —
           hence the early-exit below would treat it as "already in sync"
           and never push the unmute back to MA.  HA's MA UI then keeps
           the volume slider greyed out and the player labelled muted
           even though audio is playing normally.

        The ``force=True`` path is for case #2: caller (the
        ``_pending_reconnect_unmute_sync`` branch in
        ``_read_subprocess_output``) knows we just observed the daemon
        going from sink-muted to sink-unmuted on initial spawn — push
        unconditionally because the local ``status["muted"]`` flag does
        not reflect MA's view at that moment.
        """
        from sendspin_bridge.services.music_assistant.ma_runtime_state import is_ma_connected

        if not is_ma_connected():
            return False
        if not force and not self.status.get("muted"):
            return False  # already in sync
        pid = self.ma_player_id
        if not pid:
            return False
        try:
            from sendspin_bridge.services.music_assistant.ma_monitor import send_player_cmd

            ok = await send_player_cmd("players/cmd/volume_mute", {"player_id": pid, "muted": False})
            if ok:
                logger.info("[%s] Synced unmute to MA after startup/reconnect", self.player_name)
                self._update_status({"muted": False})
                return True
        except Exception:
            logger.debug("[%s] Failed to sync unmute to MA", self.player_name, exc_info=True)
        return False

    async def _read_subprocess_stderr(self) -> None:
        """Forward daemon subprocess stderr lines with severity matching their content."""
        if self._daemon_proc is None or self._daemon_proc.stderr is None:
            return
        await self._stderr_service.read_stream(self._daemon_proc.stderr)

    def _handle_subprocess_stderr_line(self, line: str) -> None:
        """Compatibility proxy for stderr classification tests and legacy call sites."""
        self._stderr_service.handle_line(line)

    #: Above this many bytes buffered on the daemon's stdin an air command is skipped, not queued.
    #: 32 KiB keeps control commands (volume, stop, ...) well below the pipe's high-water mark.
    AIR_WRITE_BUFFER_LIMIT = 32 * 1024

    @property
    def air_accepts(self) -> tuple[int, ...]:
        """Air payload versions the daemon advertised in ``status.air_sensor.accepts`` (R-6); ``()`` if none."""
        info = self.status.get("air_sensor")
        accepts = info.get("accepts") if isinstance(info, dict) else None
        if not isinstance(accepts, list):
            return ()
        return tuple(v for v in accepts if type(v) is int)

    def send_air_command(self, cmd: AirCommand) -> bool:
        """Write one air command to the daemon's stdin without waiting; ``False`` when not written.

        Not written when the daemon has not advertised the air payload version, is not running,
        or its stdin transport holds more than ``AIR_WRITE_BUFFER_LIMIT`` bytes (the caller keeps
        the command and retries next round instead of awaiting ``drain()``).
        """
        if AIR_ENVELOPE_VERSION not in self.air_accepts:
            return False
        proc = self._daemon_proc
        stdin = proc.stdin if proc is not None and proc.returncode is None else None
        transport = getattr(stdin, "transport", None)
        if stdin is None or transport is None:
            return False
        try:
            if transport.is_closing() or transport.get_write_buffer_size() > self.AIR_WRITE_BUFFER_LIMIT:
                return False
            stdin.write((json.dumps(encode_command(cmd)) + "\n").encode())
        except Exception as exc:
            logger.debug("[%s] air command write failed: %s", self.player_name, type(exc).__name__)
            return False
        return True

    async def send_reconnect(self) -> None:
        """Trigger the sendspin subprocess to reconnect to MA server.

        This causes the subprocess to send a fresh client_hello with the
        current bridge version and hostname, updating stale device_info in MA.
        Only call when the player is not actively playing.

        A 3-second delay is inserted after disconnect so that MA has time to
        process ClientRemovedEvent and unregister the old player before the
        new client_hello arrives (workaround for MA using register() instead
        of register_or_update() — see music-assistant/support#5049).
        """
        proc = self._daemon_proc
        if proc is None or proc.returncode is not None or not self.status.get("server_connected"):
            return
        self._mark_ma_reconnecting()
        try:
            await self.send_command(Reconnect(delay_s=3.0))
        except IPCError as exc:
            logger.debug("[%s] MA reconnect IPC failed: %s", self.player_name, exc)
            self._clear_ma_reconnecting()

    async def send_transport_command(self, action: str, value: object = None) -> bool:
        """Send a native Sendspin transport command to the daemon subprocess.

        Returns True if the command was dispatched, False otherwise.
        """
        if self._daemon_proc is None or self._daemon_proc.returncode is not None:
            return False
        try:
            await self.send_command(Transport(action=action, value=value))
        except IPCError as exc:
            logger.debug("[%s] transport %s IPC failed: %s", self.player_name, action, exc)
            return False
        return True

    async def send_available(self, available: bool) -> bool:
        """Advertise availability change to Sendspin server when daemon is running."""
        if self._daemon_proc is None or self._daemon_proc.returncode is not None:
            return False
        try:
            await self.send_command(SetAvailable(available=bool(available)))
        except IPCError as exc:
            logger.debug("[%s] set_available IPC failed: %s", self.player_name, exc)
            return False
        return True

    async def send_leave_group(self) -> bool:
        """Send native Sendspin ``client/leave`` via daemon subprocess."""
        if self._daemon_proc is None or self._daemon_proc.returncode is not None:
            return False
        try:
            await self.send_command(LeaveGroup())
        except IPCError as exc:
            logger.debug("[%s] leave_group IPC failed: %s", self.player_name, exc)
            return False
        return True

    async def close_pairing_window(self) -> bool:
        """Close or cancel the Sendspin pairing window on the daemon subprocess."""
        if self._daemon_proc is None or self._daemon_proc.returncode is not None:
            return False
        try:
            await self.send_command(ClosePairingWindow())
        except IPCError as exc:
            logger.debug("[%s] close_pairing_window IPC failed: %s", self.player_name, exc)
            return False
        return True

    # ── Reconfigure (hot-apply / warm-restart) ────────────────────────────

    # Parent-only fields that take effect by mutating self.<field> — they do
    # not require an IPC round-trip nor a subprocess restart.
    _RECONFIG_PARENT_ONLY_FIELDS: tuple[str, ...] = (
        "idle_mode",
        "start_in_standby",
        "idle_disconnect_minutes",
        "power_save_delay_minutes",
        "keepalive_enabled",
        "keepalive_interval",
        "room_id",
        "room_name",
    )

    async def apply_hot_config(self, fields_payload: dict[str, object]) -> list[str]:
        """Apply hot-update fields to this client without restarting the subprocess.

        Returns the list of fields that were actually applied (useful for the
        UI summary).  Unknown fields are silently ignored — the caller is
        expected to pass only keys classified as HOT_APPLY by
        :mod:`services.config_diff`.

        Per-key transactional: for fields that round-trip through the daemon
        (currently only ``static_delay_ms``), the IPC command is sent first;
        parent-side state (``self.<field>``) is committed only after the IPC
        succeeded.  When the daemon is alive but the write fails, the field
        is dropped from the returned list and parent-state stays consistent
        with what the daemon actually saw.  Parent-only fields apply
        unconditionally.
        """
        applied: list[str] = []

        for key, value in fields_payload.items():
            if key in ("static_delay_ms", "required_lead_time_ms", "min_buffer_ms"):
                from sendspin_bridge.application.errors import UseCaseError
                from sendspin_bridge.services.audio.speaker_timing import timing_for

                try:
                    await timing_for(self).apply_runtime(key, value)
                except (TypeError, ValueError, IPCError, UseCaseError) as exc:
                    logger.warning("[%s] Could not apply %s: %s", self.player_name, key, exc)
                    continue
                applied.append(key)
            elif key == "keepalive_interval":
                try:
                    interval = max(30, int(value) if value is not None else 30)  # type: ignore[call-overload]
                except (TypeError, ValueError):
                    logger.warning("[%s] Ignoring invalid keepalive_interval: %r", self.player_name, value)
                    continue
                self.keepalive_interval = interval
                applied.append(key)
            elif key == "keepalive_enabled":
                # Honour the explicit flag OR'd with the current idle_mode so
                # enabling keep_alive via either knob has the same effect.
                self.keepalive_enabled = bool(value) or self.idle_mode == "keep_alive"
                applied.append(key)
            elif key == "idle_mode":
                new_mode = str(value or "default")
                self.idle_mode = new_mode
                # idle_mode is the authoritative source for keepalive — switching
                # away from keep_alive must turn keepalive off (unless the same
                # payload also sets the legacy keepalive_enabled flag).
                explicit_keepalive = bool(fields_payload.get("keepalive_enabled", False))
                self.keepalive_enabled = new_mode == "keep_alive" or explicit_keepalive
                self._update_status({"idle_mode": new_mode})
                applied.append(key)
            elif key == "warm_hold_seconds":
                try:
                    seconds = max(0, min(300, int(30 if value is None else value)))  # type: ignore[call-overload]
                except (TypeError, ValueError):
                    logger.warning("[%s] Ignoring invalid warm_hold_seconds: %r", self.player_name, value)
                    continue
                self.warm_hold_seconds = seconds
                self._update_status({"warm_hold_seconds": seconds})
                if self.is_running():
                    with contextlib.suppress(IPCError):
                        await self.send_command(SetWarmHoldSeconds(value=seconds))
                applied.append(key)
            elif key in {"static_delay_source", "static_delay_calibrated_at", "static_delay_codec"}:
                self._update_status({key: value})
                applied.append(key)
            elif key in self._RECONFIG_PARENT_ONLY_FIELDS:
                if hasattr(self, key):
                    setattr(self, key, value)
                    applied.append(key)

        self._sync_keepalive_task()
        return applied

    async def warm_restart(self, new_device: dict[str, object]) -> None:
        """Stop the subprocess and re-spawn it with the new device config.

        Updates the parent-side fields (``player_name``, ``listen_port``,
        ``listen_host``, ``preferred_format``, ``static_delay_ms``,
        ``idle_mode``, idle timers, etc.) from ``new_device`` before the
        restart so the fresh subprocess boots with the new parameters.
        """
        self._update_status({"reloading": True})
        try:
            self._apply_warm_restart_fields(new_device)
            await self._restart_daemon()
        finally:
            self._update_status({"reloading": False})

    async def _restart_daemon(self, *, settle_s: float = 0.0) -> None:
        """Stop the daemon and spawn its replacement as one operation.

        The spawn path coalesces concurrent starts behind a lock; a restart
        that stopped and spawned outside it could neither see a start in
        flight nor be seen by one.  Two spawns then landed a millisecond
        apart, the second overwrote the tracked handle, and the first daemon
        kept the Bluetooth sink and the listen port with nothing watching it.
        """
        lock = self._start_sendspin_lock
        if lock is None:
            await self.stop_sendspin()
            if settle_s:
                await asyncio.sleep(settle_s)
            if self.running and not self._headset_owns_link():
                await self._start_sendspin_inner()
            return
        async with lock:
            await self.stop_sendspin()
            if settle_s:
                await asyncio.sleep(settle_s)
            if self.running and not self._headset_owns_link():
                # Every start request raised up to this point is served by the
                # spawn below — including the ones that queued while we were
                # stopping.  Stamped here rather than on entry so those are
                # counted, and not at all when nothing is spawned: a stopped
                # client or a blocked gate has served nobody.
                self._start_sendspin_processed = self._start_sendspin_requests
                await self._start_sendspin_inner()

    def adopt_device_config(self, device: dict[str, object]) -> None:
        """Take a device's config without restarting: name, port, adapter, idle mode.

        For a released client being reclaimed — its daemon is not running,
        and the next reconnect starts it with these values.
        """
        self._apply_warm_restart_fields(device)

    def _apply_warm_restart_fields(self, device: dict[str, object]) -> None:
        """Mutate self.<field> from the new device config before respawn."""
        if "player_name" in device:
            new_name = str(device["player_name"] or self.player_name)
            # The effective bridge suffix must be preserved on rename.
            suffix = f" @ {self._effective_bridge}" if self._effective_bridge else ""
            if suffix and not new_name.endswith(suffix):
                new_name = f"{new_name}{suffix}"
            self.player_name = new_name
        if "listen_port" in device and device["listen_port"] is not None:
            try:
                self.listen_port = int(device["listen_port"])  # type: ignore[call-overload]
            except (TypeError, ValueError):
                pass
        if "listen_host" in device:
            host_val = device.get("listen_host")
            self.listen_host = str(host_val) if host_val else None
        if "preferred_format" in device:
            fmt_val = device.get("preferred_format")
            self.preferred_format = str(fmt_val) if fmt_val else None
        if "adapter" in device and self.bt_manager is not None:
            self.bt_manager.retarget_adapter(str(device.get("adapter") or ""))
        if "prefer_sbc" in device and self.bt_manager is not None:
            raw_sbc = device.get("prefer_sbc")
            if isinstance(raw_sbc, bool):
                self.bt_manager.prefer_sbc = raw_sbc
            else:
                self.bt_manager.prefer_sbc = bool((load_config() or {}).get("PREFER_SBC_CODEC", False))
        if "static_delay_ms" in device:
            raw = device.get("static_delay_ms")
            try:
                self.static_delay_ms = float(raw) if raw is not None else None  # type: ignore[arg-type]
            except (TypeError, ValueError):
                self.static_delay_ms = None
        for hot_key in self._RECONFIG_PARENT_ONLY_FIELDS:
            if hot_key in device and hasattr(self, hot_key):
                setattr(self, hot_key, device[hot_key])
        if "warm_hold_seconds" in device:
            raw_wh = device.get("warm_hold_seconds")
            if isinstance(raw_wh, bool):
                self.warm_hold_seconds = 30
            elif isinstance(raw_wh, int | float | str):
                try:
                    self.warm_hold_seconds = max(0, min(300, int(raw_wh)))
                except (TypeError, ValueError):
                    self.warm_hold_seconds = 30
            else:
                self.warm_hold_seconds = 30
        if "keepalive_interval" in device:
            # Same floor as __init__ and the hot path: a fresh UI row carries
            # 0, and the burst loop would spin on asyncio.sleep(0).
            try:
                self.keepalive_interval = max(30, int(device["keepalive_interval"] or 0))  # type: ignore[call-overload]
            except (TypeError, ValueError):
                self.keepalive_interval = 30
        # Re-derive keepalive_enabled from the new idle_mode + explicit legacy
        # flag, mirroring SendspinClient.__init__.  Without this, a warm restart
        # that changes idle_mode away from keep_alive would leave keepalive
        # permanently on (the setattr loop copies the stale parent-side value).
        if "idle_mode" in device or "keepalive_enabled" in device:
            mode_for_keepalive = str(device.get("idle_mode", self.idle_mode) or "default")
            explicit_flag = bool(device.get("keepalive_enabled", False))
            self.keepalive_enabled = mode_for_keepalive == "keep_alive" or explicit_flag
        self._sync_keepalive_task()
        # Refresh status mirror so the UI reflects renames / idle mode change
        # immediately, without waiting for the subprocess to emit.
        self._update_status(
            {
                "idle_mode": self.idle_mode,
                "warm_hold_seconds": self.warm_hold_seconds,
                "listen_port": self.listen_port,
                **{
                    key: device[key]
                    for key in ("static_delay_source", "static_delay_calibrated_at", "static_delay_codec")
                    if key in device
                },
            }
        )

    # ── Keepalive ─────────────────────────────────────────────────────────

    def _sync_keepalive_task(self) -> None:
        """Run the burst loop exactly while keep_alive is on and the client runs."""
        task = self._keepalive_task
        alive = task is not None and not task.done()
        if self.keepalive_enabled and self.running and not alive:
            try:
                self._keepalive_task = asyncio.get_running_loop().create_task(self._keepalive_loop())
            except RuntimeError:
                # No loop on this thread: run() starts it.
                self._keepalive_task = None
        elif not self.keepalive_enabled and alive:
            assert task is not None
            task.cancel()
            self._keepalive_task = None

    async def _keepalive_loop(self) -> None:
        """Periodically send an infrasound burst to the BT sink to prevent speaker auto-disconnect."""
        try:
            # Stagger startup across devices to avoid simultaneous paplay bursts
            await asyncio.sleep(random.uniform(0, self.keepalive_interval))
            while self.running and self.keepalive_enabled:
                await asyncio.sleep(self.keepalive_interval)
                if (
                    self.bt_manager
                    and self.bt_manager.connected
                    and self.bluetooth_sink_name
                    and not self.status.get("audio_streaming")
                    and not self.status.get("bt_standby")
                ):
                    await self._send_keepalive_burst()
        except asyncio.CancelledError:
            return

    async def _transport_telemetry_loop(self) -> None:
        """Poll optional BlueZ transport telemetry without blocking the loop."""
        if not self.bt_manager:
            return
        while self.running:
            device = self.bt_manager.device if self.bt_manager else None
            if device is not None:
                snapshot = await device.transport_snapshot()
                line = transport_connect_line(self._described_transport_path, snapshot)
                if line is not None:
                    logger.info("[%s] %s", self.player_name, line)
                    self._logged_transport_delay_ms = snapshot.delay_ms
                elif (change := delay_change_line(self._logged_transport_delay_ms, snapshot)) is not None:
                    logger.info("[%s] %s", self.player_name, change)
                    self._logged_transport_delay_ms = snapshot.delay_ms
                if snapshot.path is None:
                    self._logged_transport_delay_ms = None
                self._described_transport_path = snapshot.path
                codec_name = (
                    snapshot.codec_name
                    or ("sbc" if getattr(self.bt_manager, "prefer_sbc", False) else None)
                    or self.status.get("bt_codec_name")
                )
                rec_ctx = self._timing_recommendation_context()
                active_codec, active_rate, active_adapter = self._air_calibration_key()
                if not active_codec and codec_name:
                    active_codec = str(codec_name).strip().lower()
                live_cfg = load_config()
                if self.delay_profiles_map is None and self.config_id:
                    raw_ps = live_cfg.get("PLAYER_STATE")
                    entry = raw_ps.get(str(self.config_id)) if isinstance(raw_ps, dict) else None
                    if isinstance(entry, dict):
                        self.delay_profiles_map = valid_delay_profile_map(entry.get("delay_profiles"))
                        if self.delay_profiles_map:
                            self._update_status({"delay_profiles": self.delay_profiles_map})
                cached_profile = (
                    resolve_delay_profile(
                        {"delay_profiles": self.delay_profiles_map},
                        active_codec,
                        active_rate,
                        active_adapter,
                    )
                    if self.delay_profiles_map
                    else None
                )
                profile_kwargs: dict[str, Any] = {}
                if cached_profile is not None:
                    profile_kwargs["calibrated_delay_ms"] = cached_profile["static_delay_ms"]
                    profile_kwargs["calibration_source"] = "delay_profile"
                recommendation = build_latency_recommendation(
                    reported_bt_delay_ms=snapshot.delay_ms,
                    codec_name=codec_name,
                    **profile_kwargs,
                    **rec_ctx,
                )
                revision = f"{snapshot.path}:{snapshot.delay_tenths_ms}:{snapshot.codec_id}"
                backend_latency = self.status.get("backend_output_latency_ms")
                # A compensated pipeline latency is taken out of the schedule,
                # so it can no longer count twice with the speaker's Delay.
                double_count_risk = bool(
                    not output_latency_compensated(live_cfg)
                    and snapshot.delay_ms is not None
                    and isinstance(backend_latency, (int, float))
                    and backend_latency >= snapshot.delay_ms * 0.75
                )
                explanation = recommendation.explanation
                if double_count_risk:
                    explanation += (
                        " The audio backend reports a similar latency; verify by ear to avoid double compensation."
                    )
                playout_info = self.status.get("playout") if isinstance(self.status.get("playout"), dict) else {}
                air_info = self.status.get("air_sensor") if isinstance(self.status.get("air_sensor"), dict) else {}
                act_air_active = bool(
                    playout_info.get("air_bias_state") in ("seeded", "active") or air_info.get("state") == "locked"
                )
                air_host_entry = playout_info.get("air_host_offset")
                act_air_offset = (
                    air_host_entry.get("offset_ms")
                    if isinstance(air_host_entry, dict)
                    and isinstance(air_host_entry.get("offset_ms"), (int, float))
                    and not isinstance(air_host_entry.get("offset_ms"), bool)
                    else None
                )
                mismatch = detect_delay_profile_mismatch(
                    calibrated_delay_ms=self.status.get("static_delay_ms"),
                    calibrated_source=self.status.get("static_delay_source"),
                    calibrated_profile=self._calibrated_profile_snapshot(),
                    calibrated_codec=self.status.get("static_delay_codec"),
                    active_codec=active_codec,
                    active_rate=active_rate,
                    active_adapter=active_adapter,
                    active_avdtp_ms=snapshot.delay_ms,
                    active_air_sensor_active=act_air_active,
                    active_air_host_offset_ms=act_air_offset,
                    delay_profiles=self.delay_profiles_map,
                    is_grouped=bool(rec_ctx.get("grouped")),
                )
                self._update_status(
                    {
                        "bt_transport_path": snapshot.path,
                        "bt_transport_state": snapshot.state,
                        "bt_codec_id": snapshot.codec_id,
                        "bt_codec_name": snapshot.codec_name,
                        "bt_reported_delay_ms": snapshot.delay_ms,
                        "bt_delay_reporting_supported": snapshot.delay_supported,
                        "bt_delay_updated_at": snapshot.updated_at,
                        "suggested_static_delay_ms": recommendation.value_ms,
                        "latency_suggestion_source": recommendation.source,
                        "latency_suggestion_confidence": recommendation.confidence,
                        "latency_suggestion_explanation": explanation,
                        "latency_suggestion_revision": revision,
                        "latency_double_count_risk": double_count_risk,
                        "delay_profile_mismatch": mismatch,
                    }
                )
                await self._apply_initial_latency_recommendation(recommendation, codec_name)
            await asyncio.sleep(5.0 if self.status.get("audio_streaming") else 15.0)

    async def _apply_initial_latency_recommendation(
        self,
        recommendation: LatencyRecommendation,
        codec_name: object | None,
    ) -> bool:
        """Consume the one-shot delay initializer for a newly registered device.

        ``auto_pending`` is the sole opt-in.  Once a value is applied, its real
        provenance replaces the marker both in runtime state and config, so
        future BlueZ changes can never overwrite a manual adjustment.
        """
        from sendspin_bridge.services.audio.speaker_timing import timing_for

        codec = str(codec_name).strip() if codec_name else None
        if not await timing_for(self).initialize(recommendation, codec):
            return False
        logger.info(
            "[%s] Applied initial static delay %d ms from %s; automatic initialization is now complete",
            self.player_name,
            recommendation.value_ms,
            recommendation.source,
        )
        return True

    def _timing_recommendation_context(self) -> dict:
        from sendspin_bridge.services.audio.speaker_timing import recommendation_context

        return recommendation_context(self)

    async def _send_keepalive_burst(self) -> None:
        """Write the configured keepalive payload to the BT PulseAudio sink via paplay.

        Payload selection follows ``self.keep_alive_method``:
        ``infrasound`` (default 2 Hz subsonic), ``silence`` (zero PCM,
        same length), or ``none`` (skip).  See :func:`_generate_keepalive_buffer`.
        """
        buf = _generate_keepalive_buffer(self.keep_alive_method)
        if not buf:
            return  # method == "none" — let the speaker time out naturally
        try:
            proc = await asyncio.create_subprocess_exec(
                "paplay",
                f"--device={self.bluetooth_sink_name}",
                "--raw",
                "--format=s16le",
                "--rate=44100",
                "--channels=2",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            if proc.stdin:
                proc.stdin.write(buf)
                await proc.stdin.drain()
                proc.stdin.close()
            await asyncio.wait_for(proc.wait(), timeout=5.0)
            logger.debug("[%s] Keepalive burst sent to %s", self.player_name, self.bluetooth_sink_name)
        except Exception as exc:
            logger.debug("[%s] Keepalive burst failed: %s", self.player_name, exc)

    def _calibration_sink(self) -> str | None:
        """The sink calibration audio can play on right now, or None.

        A local audio output is usable while its sink is present; a Bluetooth
        speaker only while it is connected.
        """
        if not self.bluetooth_sink_name:
            return None
        if self.backend_type == PULSE_SINK:
            return None if self.status.get("sink_missing") else self.bluetooth_sink_name
        return self.bluetooth_sink_name if self.status.get("bluetooth_connected") else None

    async def play_calibration_tone(self) -> bool:
        """Play a bounded calibration chirp directly on this device's sink."""
        if self._calibration_sink() is None:
            return False
        try:
            logger.info(
                "[%s] Starting calibration chirp on %s",
                self.player_name,
                self.bluetooth_sink_name,
            )
            proc = await asyncio.create_subprocess_exec(
                "paplay",
                f"--device={self.bluetooth_sink_name}",
                "--raw",
                "--format=s16le",
                "--rate=48000",
                "--channels=2",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await asyncio.wait_for(
                proc.communicate(build_calibration_pcm(duration_seconds=2)),
                timeout=12.0,
            )
            if proc.returncode == 0:
                logger.info("[%s] Calibration chirp completed", self.player_name)
                return True
            detail = stderr.decode(errors="replace").strip() if stderr else "no stderr"
            logger.warning(
                "[%s] Calibration chirp exited with code %s: %s",
                self.player_name,
                proc.returncode,
                detail,
            )
            return False
        except Exception as exc:
            logger.warning("[%s] Calibration tone failed: %s", self.player_name, exc)
            return False

    async def _prewarm_a2dp_for_measurement(self) -> None:
        """Warm the A2DP PulseAudio sink with silent PCM when MA calibration starts."""
        if (
            getattr(self, "backend_type", BLUETOOTH) == PULSE_SINK
            or not self.bluetooth_sink_name
            or not self.status.get("bluetooth_connected")
        ):
            return
        if self.status.get("playing") or self.status.get("audio_streaming"):
            self._update_status({"a2dp_prewarm_state": "ready"})
            return
        self._update_status({"a2dp_prewarm_state": "warming"})
        proc: asyncio.subprocess.Process | None = None
        try:
            if self.status.get("bt_power_save"):
                with contextlib.suppress(Exception):
                    await self._exit_power_save()
            silence = b"\x00" * (48000 * 2 * 2 * 3 // 2)
            proc = await asyncio.create_subprocess_exec(
                "paplay",
                f"--device={self.bluetooth_sink_name}",
                "--raw",
                "--format=s16le",
                "--rate=48000",
                "--channels=2",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            if proc.stdin:
                proc.stdin.write(silence)
                await proc.stdin.drain()
                proc.stdin.close()
            await asyncio.wait_for(proc.wait(), timeout=4.0)
            if proc.returncode == 0:
                self._update_status({"a2dp_prewarm_state": "ready"})
                logger.info("[%s] A2DP sink pre-warmed for measurement mode", self.player_name)
            else:
                self._update_status({"a2dp_prewarm_state": "failed"})
                logger.debug("[%s] A2DP pre-warm exited with code %s", self.player_name, proc.returncode)
        except asyncio.CancelledError:
            if proc is not None and proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                with contextlib.suppress(Exception):
                    await proc.wait()
            self._update_status({"a2dp_prewarm_state": "idle"})
            raise
        except Exception as exc:
            if proc is not None and proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                with contextlib.suppress(Exception):
                    await proc.wait()
            self._update_status({"a2dp_prewarm_state": "failed"})
            logger.debug("[%s] A2DP pre-warm failed: %s", self.player_name, exc)

    async def set_measurement_mode(self, enabled: bool, *, ttl_s: float | None = None) -> None:
        """Freeze rate/jump actuation and extend warm-hold during MA calibration / Room Correction."""
        flag = bool(enabled)
        was_enabled = bool(getattr(self, "measurement_mode", False))
        timer = getattr(self, "_measurement_mode_timer", None)
        if timer is not None:
            timer.cancel()
            self._measurement_mode_timer = None
        self.measurement_mode = flag
        if flag and ttl_s is not None and ttl_s > 0:
            with contextlib.suppress(RuntimeError):
                loop = asyncio.get_running_loop()
                self._measurement_mode_timer = loop.call_later(
                    ttl_s,
                    lambda: schedule_on_bridge_loop(
                        self.set_measurement_mode(False),
                        description=f"measurement mode TTL expire ({self.player_name})",
                    ),
                )
        prewarm_task = getattr(self, "_a2dp_prewarm_task", None)
        if flag and not was_enabled:
            if prewarm_task is not None and not prewarm_task.done():
                prewarm_task.cancel()
            if (
                getattr(self, "backend_type", BLUETOOTH) != PULSE_SINK
                and self.bluetooth_sink_name
                and self.status.get("bluetooth_connected")
            ):
                with contextlib.suppress(RuntimeError):
                    loop = asyncio.get_running_loop()
                    self._a2dp_prewarm_task = loop.create_task(self._prewarm_a2dp_for_measurement())
        elif not flag:
            if prewarm_task is not None and not prewarm_task.done():
                prewarm_task.cancel()
            self._a2dp_prewarm_task = None
            self._update_status({"a2dp_prewarm_state": "idle"})
        if self.is_running():
            try:
                await self.send_command(SetMeasurementMode(enabled=flag))
            except IPCError as exc:
                logger.debug("[%s] set_measurement_mode(%s) IPC skipped: %s", self.player_name, flag, exc)

    async def stop_sendspin(self) -> None:
        """Stop the daemon subprocess gracefully."""
        timer = getattr(self, "_measurement_mode_timer", None)
        if timer is not None:
            timer.cancel()
            self._measurement_mode_timer = None
        prewarm_task = getattr(self, "_a2dp_prewarm_task", None)
        if prewarm_task is not None and not prewarm_task.done():
            prewarm_task.cancel()
        self._a2dp_prewarm_task = None
        await self._flush_persist_timers()
        # Flag the upcoming death as expected so the death-handler does NOT
        # populate ``last_error`` or emit the "exited unexpectedly" log.  Only
        # set when there's actually a daemon to stop — otherwise a no-op call
        # would shadow a genuine unexpected death from a later spawn.
        if self._daemon_proc is not None and getattr(self._daemon_proc, "returncode", None) is None:
            self._explicit_stop_pending = True
        cleared_tasks = await self._stop_service.stop_process(
            self._daemon_proc,
            send_stop=self.send_command,
            player_name=self.player_name,
            reader_tasks={
                "_daemon_task": self._daemon_task,
                "_stderr_task": self._stderr_task,
            },
        )
        if cleared_tasks:
            self._daemon_task = cleared_tasks["_daemon_task"]
            self._stderr_task = cleared_tasks["_stderr_task"]
        else:
            self._daemon_task = None
            self._stderr_task = None
        self._daemon_proc = None
        self._clear_ma_reconnecting()
        clear_artwork(self.artwork_cache_dir, self.player_id)

        self._update_status(
            {
                "server_connected": False,
                "connected": False,
                "playing": False,
                "audio_streaming": False,
                "current_track": None,
                "current_artist": None,
                "audio_format": None,
                "reanchoring": False,
                "group_name": None,
                "group_id": None,
                "seek_max_ms": None,
                "track_progress_ms": None,
                "track_progress_updated_at": None,
                "track_duration_ms": None,
                "artwork_revision": None,
                "artwork_mime": None,
                "track_color": None,
                # The engine's snapshot belongs to the daemon that is gone; a restart
                # in another mode must not inherit it.
                "playout": None,
                "air_sensor": None,
                "effective_required_lead_time_ms": None,
                "playback_sync_error_ms": None,
            }
        )

    def is_running(self) -> bool:
        """Return True if the daemon subprocess is alive."""
        return self._daemon_proc is not None and self._daemon_proc.returncode is None

    def snapshot(self) -> dict:
        """Return all client attributes for status reporting under a single lock.

        Captures mutable state atomically so that ``build_device_snapshot``
        does not suffer TOCTOU races from reading attributes across multiple
        lock acquisitions.
        """
        bt_mgr = self.bt_manager
        with self._status_lock:
            return {
                "status": self.status.copy(),
                "bluetooth_sink_name": self.bluetooth_sink_name,
                "bt_management_enabled": self.bt_management_enabled,
                "connected_server_url": self.connected_server_url,
                "is_running": self._daemon_proc is not None and self._daemon_proc.returncode is None,
                "player_name": self.player_name,
                "player_id": self.player_id,
                "listen_port": self.listen_port,
                "server_host": self.server_host,
                "server_port": self.server_port,
                "static_delay_ms": self.static_delay_ms,
                "required_lead_time_ms": self.required_lead_time_ms,
                "min_buffer_ms": self.min_buffer_ms,
                "bt_manager": bt_mgr,
                "bluetooth_mac": bt_mgr.mac_address if bt_mgr else None,
                "effective_adapter_mac": getattr(bt_mgr, "effective_adapter_mac", None) if bt_mgr else None,
                "adapter": getattr(bt_mgr, "adapter", None) if bt_mgr else None,
                "adapter_hci_name": getattr(bt_mgr, "adapter_hci_name", "") if bt_mgr else "",
                "battery_level": getattr(bt_mgr, "battery_level", None) if bt_mgr else None,
                "paired": getattr(bt_mgr, "paired", None) if bt_mgr else None,
                "max_reconnect_fails": int(getattr(bt_mgr, "max_reconnect_fails", 0) or 0) if bt_mgr else 0,
            }

    def timing_history_snapshot(self) -> list[dict[str, object]]:
        """Return the bounded in-memory timing history."""
        with self._status_lock:
            return [dict(sample) for sample in self._timing_history]

    async def run(self) -> None:
        """Main run loop — connects BT, starts subprocess, monitors health."""
        self.running = True
        self._start_sendspin_lock = asyncio.Lock()
        self._start_sendspin_requests = 0
        self._start_sendspin_processed = 0

        if self.backend_type == PULSE_SINK:
            from sendspin_bridge.services.lifecycle.bridge_runtime_state import get_sink_monitor

            monitor = self._sink_monitor or get_sink_monitor()
            if monitor is not None and hasattr(monitor, "register_presence"):
                self.follow_output(monitor)
        else:
            from sendspin_bridge.services.lifecycle.bridge_runtime_state import get_sink_monitor

            self._attach_suspend_listener(self._sink_monitor or get_sink_monitor())

        # Start Sendspin player: immediately if no BT device or start_in_standby,
        # otherwise deferred until BT connects.
        started_in_standby = False
        if not self.bt_management_enabled:
            logger.info("[%s] BT management disabled — skipping sendspin startup", self.player_name)
        elif not self.bt_manager:
            # No BT device configured — start on default audio immediately
            await self.start_sendspin()
        elif self.start_in_standby:
            started_in_standby = await self._start_in_standby()
            if not started_in_standby:
                logger.info("[%s] Waiting for BT connection before starting player", self.player_name)
        else:
            # BT device configured — defer daemon start until BT actually connects
            logger.info("[%s] Waiting for BT connection before starting player", self.player_name)

        # Start background tasks
        tasks = [asyncio.create_task(self._status_monitor_loop())]
        self._sync_keepalive_task()

        # Handle Bluetooth connection in background if configured
        logger.info("Bluetooth manager present: %s", self.bt_manager is not None)
        if self.bt_manager:
            logger.info("Starting Bluetooth connection task...")

            async def connect_bluetooth_async():
                """Connect Bluetooth in background without blocking"""
                logger.info("Bluetooth async task started, waiting 2 seconds...")
                await asyncio.sleep(2)  # Let sendspin start first
                if not self.bt_management_enabled:
                    return
                logger.info("Connecting Bluetooth speaker...")
                try:
                    # The whole ladder — connect plus the link-state read that
                    # follows it — runs off the loop and under the adapter
                    # lease.  The state read used to run inline: a five-second
                    # ``bluetoothctl`` deadline on the shared loop stalled
                    # every device's IPC and the status stream.
                    loop = asyncio.get_running_loop()
                    handle = getattr(self.bt_manager, "adapter_handle", None)
                    lease = handle.try_lease(f"startup connect {self.player_name}") if handle is not None else None
                    if lease is None:
                        logger.info(
                            "[%s] Adapter busy at startup — leaving the connect to the monitor loop",
                            self.player_name,
                        )
                        return
                    try:
                        await loop.run_in_executor(bt_executor(), self.bt_manager.connect_device)
                        bt_now = await loop.run_in_executor(bt_executor(), self.bt_manager.is_device_connected)
                    finally:
                        lease.release()
                    if bt_now != self.status["bluetooth_connected"]:
                        self._update_status(
                            {
                                "bluetooth_connected": bt_now,
                                "bluetooth_connected_at": datetime.now(tz=UTC).isoformat(),
                            }
                        )
                    # Restart daemon with correct BT audio device now that sink is known.
                    # At start_sendspin() time bluetooth_sink_name was None (BT not yet
                    # connected), so the daemon was bound to the default audio device.
                    # Re-starting here ensures each player routes audio to its own BT sink.
                    # NOTE: bluetooth_sink_name is set by _on_sink_found() which runs
                    # synchronously inside connect_device() → configure_bluetooth_audio(),
                    # so it is guaranteed to be set before run_in_executor returns.
                    if bt_now and self.bluetooth_sink_name:
                        logger.info(
                            "[%s] BT connected with sink %s — starting player",
                            self.player_name,
                            self.bluetooth_sink_name,
                        )
                        await self.start_sendspin()
                except Exception as e:
                    logger.error("Error connecting Bluetooth: %s", e)

            if not started_in_standby:
                tasks.append(asyncio.create_task(connect_bluetooth_async()))
            mon_task = asyncio.create_task(self.bt_manager.monitor_and_reconnect())

            def _on_monitor_done(t):
                if not t.cancelled() and t.exception():
                    logger.error("[%s] monitor_and_reconnect task DIED: %s", self.player_name, t.exception())

            mon_task.add_done_callback(_on_monitor_done)
            tasks.append(mon_task)

            # v2.63.0-rc.7: live RSSI for connected BR/EDR peers via the
            # kernel mgmt socket.  Spawned alongside monitor_and_reconnect
            # so the same shutdown cancel() loop tears it down.  Failures
            # in the wrapper are swallowed inside the tick — the
            # done-callback only fires for surprises (e.g. an asyncio
            # internal error) so we know to investigate.
            rssi_task = asyncio.create_task(self.bt_manager.run_rssi_refresh_loop())

            def _on_rssi_done(t):
                if not t.cancelled() and t.exception():
                    logger.error(
                        "[%s] run_rssi_refresh_loop task DIED: %s",
                        self.player_name,
                        t.exception(),
                    )

            rssi_task.add_done_callback(_on_rssi_done)
            tasks.append(rssi_task)
            tasks.append(asyncio.create_task(self._transport_telemetry_loop()))

        try:
            # Keep running
            while self.running:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            logger.info("Client shutting down...")
        finally:
            # Cleanup
            for task in tasks:
                task.cancel()
            if self._keepalive_task is not None:
                self._keepalive_task.cancel()
                self._keepalive_task = None
            self.stop_following_output()
            await self.stop_sendspin()

    async def stop(self) -> None:
        """Stop the client and its subprocess."""
        self.running = False

    def _get_bt_release_lock(self) -> threading.Lock:
        lock = getattr(self, "_bt_release_lock", None)
        if lock is None:
            lock = threading.Lock()
            self._bt_release_lock = lock
        return lock

    def _bump_bt_management_seq(self) -> int:
        with self._get_bt_release_lock():
            seq = int(getattr(self, "_bt_management_seq", 0)) + 1
            self._bt_management_seq = seq
            return seq

    def _is_bt_management_seq_current(self, seq: int) -> bool:
        with self._get_bt_release_lock():
            return int(getattr(self, "_bt_management_seq", 0)) == seq

    def _commit_bt_release_result(
        self,
        seq: int,
        result: BtReleaseResult,
        *,
        connected_update: bool | None = None,
    ) -> bool:
        with self._get_bt_release_lock():
            if int(getattr(self, "_bt_management_seq", 0)) != seq:
                return False
            updates: dict[str, Any] = {"bt_release_result": result.to_dict()}
            if connected_update is not None:
                updates["bluetooth_connected"] = connected_update
            self._update_status(updates)
        if connected_update is not None and self.bt_manager and hasattr(self.bt_manager, "apply_connected_state"):
            if self._is_bt_management_seq_current(seq):
                self.bt_manager.apply_connected_state(connected_update)
        self._publish_bt_release_internal_event("bt-release-completed", result.to_dict())
        return True

    def _publish_bt_release_internal_event(self, event_type: str, payload: dict[str, Any]) -> None:
        subject_id = str(getattr(self, "player_id", "") or getattr(self, "player_name", "") or "unknown")
        try:
            device_events.publish_internal_event(
                event_type=event_type,
                category="device_status",
                subject_id=subject_id,
                payload=dict(payload),
            )
        except Exception as exc:
            logger.debug(
                "[%s] Failed to publish %s internal event: %s", getattr(self, "player_name", ""), event_type, exc
            )

    @staticmethod
    def _disconnect_for_release(bt_manager: Any) -> tuple[bool, str | None]:
        try:
            try:
                ok = bool(bt_manager.disconnect_device(update_connected_state=False))
            except TypeError:
                ok = bool(bt_manager.disconnect_device())
        except Exception as exc:
            return False, str(exc) or type(exc).__name__
        if ok:
            return True, None
        detail = getattr(bt_manager, "last_disconnect_error", None)
        return False, str(detail).strip() if detail else "disconnect returned False"

    @staticmethod
    def _probe_link_for_release(bt_manager: Any) -> tuple[LinkState, str | None]:
        try:
            try:
                state = bt_manager.link_state(require_present=True)
            except TypeError:
                state = bt_manager.link_state()
        except Exception as exc:
            return LinkState.UNKNOWN, str(exc) or type(exc).__name__
        if isinstance(state, LinkState):
            return state, None
        return LinkState.UNKNOWN, f"unexpected link state: {state!r}"

    def set_bt_management_enabled(
        self,
        enabled: bool,
        *,
        restore_only: bool = False,
        verify_timeout: float | None = None,
        verify_interval: float | None = None,
    ) -> BtReleaseResult | None:
        """Release or reclaim the BT adapter.

        Restoring a persisted release state must not disconnect
        a device or stop a daemon during activation.

        When explicitly releasing (``enabled=False, restore_only=False``),
        verifies the controller ACL link state under the adapter lease and
        returns an operation-scoped :class:`BtReleaseResult` (or ``None`` if
        superseded by a newer reclaim/release call).
        """
        if enabled:
            with self._get_bt_release_lock():
                self._bt_management_seq = int(getattr(self, "_bt_management_seq", 0)) + 1
                self.bt_management_enabled = True
                self._update_status(
                    {
                        "bt_management_enabled": True,
                        "bt_released_by": None,
                        "bt_release_result": None,
                    }
                )
            self._publish_bt_release_internal_event("bt-release-cleared", {"bt_management_enabled": True})
            if self.bt_manager:
                self.bt_manager.allow_reconnect()
            logger.info("[%s] BT adapter reclaimed — monitor will reconnect", self.player_name)
            return None

        if restore_only:
            with self._get_bt_release_lock():
                self._bt_management_seq = int(getattr(self, "_bt_management_seq", 0)) + 1
                self.bt_management_enabled = False
                self._update_status(
                    {
                        "bt_management_enabled": False,
                        "bt_released_by": "user",
                        "bt_release_result": None,
                    }
                )
            if self.bt_manager:
                self.bt_manager.cancel_reconnect()
            logger.info(
                "[%s] Restored BT release state without disconnecting",
                self.player_name,
            )
            return None

        operation_id = uuid.uuid4().hex[:12]
        started_at = datetime.now(tz=UTC).isoformat()
        in_progress = BtReleaseResult(
            operation_id=operation_id,
            outcome=BtReleaseOutcome.IN_PROGRESS,
            started_at=started_at,
            released_by="user",
        )
        with self._get_bt_release_lock():
            seq = int(getattr(self, "_bt_management_seq", 0)) + 1
            self._bt_management_seq = seq
            self.bt_management_enabled = False
            self._update_status(
                {
                    "bt_management_enabled": False,
                    "bt_released_by": "user",
                    "bt_release_result": in_progress.to_dict(),
                }
            )
        self._publish_bt_release_internal_event("bt-release-started", in_progress.to_dict())
        if self.bt_manager:
            self.bt_manager.cancel_reconnect()

        # Stop daemon via asyncio event loop (subprocess objects are not thread-safe)
        if self.is_running() and self._daemon_proc:
            logger.info("[%s] BT released — stopping sendspin daemon", self.player_name)
            loop = bridge_runtime_state.get_main_loop()
            if loop and loop.is_running():
                fut = asyncio.run_coroutine_threadsafe(self.stop_sendspin(), loop)
                try:
                    fut.result(timeout=5.0)
                except (TimeoutError, asyncio.CancelledError, RuntimeError) as exc:
                    logger.debug("[%s] stop_sendspin timed out on BT release: %s", self.player_name, exc)
            else:
                # Fallback: direct os.kill is safe from any thread
                try:
                    self._daemon_proc.kill()
                except Exception as exc:
                    logger.debug("daemon proc kill on BT release failed: %s", exc)

        if not self._is_bt_management_seq_current(seq):
            return None

        if not self.bt_manager:
            no_mgr_result = BtReleaseResult(
                operation_id=operation_id,
                outcome=BtReleaseOutcome.UNKNOWN,
                command_ok=None,
                command_error="No Bluetooth manager",
                verified_link_state="unknown",
                started_at=started_at,
                completed_at=datetime.now(tz=UTC).isoformat(),
                released_by="user",
            )
            if self._commit_bt_release_result(seq, no_mgr_result):
                logger.warning(
                    "[%s] BT management released without Bluetooth manager (op=%s)", self.player_name, operation_id
                )
                return no_mgr_result
            return None

        handle = getattr(self.bt_manager, "adapter_handle", None)
        lease = None
        if handle is not None:
            try:
                lease = handle.lease(f"release {self.player_name}", timeout=_BT_RELEASE_LEASE_TIMEOUT_S)
            except TimeoutError as exc:
                busy_result = BtReleaseResult(
                    operation_id=operation_id,
                    outcome=BtReleaseOutcome.ADAPTER_BUSY,
                    command_ok=None,
                    command_error=str(exc) or "Adapter busy",
                    verified_link_state=None,
                    started_at=started_at,
                    completed_at=datetime.now(tz=UTC).isoformat(),
                    released_by="user",
                )
                if self._commit_bt_release_result(seq, busy_result):
                    logger.warning(
                        "[%s] Adapter busy — BT management released without dropping or verifying link (op=%s)",
                        self.player_name,
                        operation_id,
                    )
                    return busy_result
                return None

        try:
            if not self._is_bt_management_seq_current(seq):
                return None
            command_ok, command_error = self._disconnect_for_release(self.bt_manager)
            if not command_ok:
                logger.warning("[%s] Disconnect on release failed: %s", self.player_name, command_error)

            timeout_s = _BT_RELEASE_VERIFY_TIMEOUT_S if verify_timeout is None else max(0.0, float(verify_timeout))
            interval_s = _BT_RELEASE_VERIFY_INTERVAL_S if verify_interval is None else max(0.0, float(verify_interval))
            deadline = time.monotonic() + timeout_s
            verified = LinkState.UNKNOWN
            verify_error: str | None = None
            while True:
                if not self._is_bt_management_seq_current(seq):
                    return None
                verified, verify_error = self._probe_link_for_release(self.bt_manager)
                if verified is LinkState.DISCONNECTED:
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(interval_s, remaining))
        finally:
            if lease is not None:
                lease.release()

        if not self._is_bt_management_seq_current(seq):
            return None

        completed_at = datetime.now(tz=UTC).isoformat()
        if verified is LinkState.DISCONNECTED:
            outcome = BtReleaseOutcome.DISCONNECTED
            verified_link_state = "disconnected"
            connected_update: bool | None = False
        elif verified is LinkState.CONNECTED:
            outcome = BtReleaseOutcome.STILL_CONNECTED
            verified_link_state = "connected"
            connected_update = True
        else:
            outcome = BtReleaseOutcome.UNKNOWN
            verified_link_state = "unknown"
            connected_update = None
            if command_error is None and verify_error:
                command_error = verify_error

        result = BtReleaseResult(
            operation_id=operation_id,
            outcome=outcome,
            command_ok=command_ok,
            command_error=command_error,
            verified_link_state=verified_link_state,
            started_at=started_at,
            completed_at=completed_at,
            released_by="user",
        )
        if not self._commit_bt_release_result(seq, result, connected_update=connected_update):
            return None

        if outcome is BtReleaseOutcome.DISCONNECTED:
            if command_ok:
                logger.info(
                    "[%s] BT adapter released to host (disconnect verified, op=%s)", self.player_name, operation_id
                )
            else:
                logger.warning(
                    "[%s] BT adapter released to host (link verified down despite disconnect error %r, op=%s)",
                    self.player_name,
                    command_error,
                    operation_id,
                )
        elif outcome is BtReleaseOutcome.STILL_CONNECTED:
            logger.warning(
                "[%s] BT adapter management released, but speaker link remains connected (error=%r, op=%s)",
                self.player_name,
                command_error,
                operation_id,
            )
        else:
            logger.warning(
                "[%s] BT adapter management released, link state unknown after release (error=%r, op=%s)",
                self.player_name,
                command_error,
                operation_id,
            )
        return result


async def main():
    """Main entry point"""
    orchestrator = BridgeOrchestrator()
    bootstrap = await orchestrator.initialize_runtime()
    # ``initialize_runtime`` calls ``BreadcrumbStore.init_boot`` which
    # rotates the previous run's ``boot.json`` to ``boot.prev.json``.
    # Logging the warning *before* rotation would describe a run two
    # restarts ago, not the immediately prior one — so we wait until
    # rotation has happened.
    _log_previous_run_summary(orchestrator)

    try:
        from sendspin_bridge.services.bluetooth import persist_device_enabled as _persist_enabled
    except ImportError:
        _persist_enabled = None

    try:
        await orchestrator.run_bridge_lifecycle(
            bootstrap,
            version=get_runtime_version(),
            client_factory=SendspinClient,
            bt_manager_factory=BluetoothManager,
            filter_devices_fn=_filter_duplicate_bluetooth_devices,
            load_saved_volume_fn=_load_saved_device_volume,
            persist_enabled_fn=_persist_enabled,
            load_player_volume_fn=load_player_volume,
        )
    except asyncio.CancelledError:
        logger.info("Client shutting down...")


def _log_previous_run_summary(orchestrator: BridgeOrchestrator) -> None:
    """Emit one WARNING line if the previous run ended ungracefully.

    Reads ``boot.prev.json`` / ``exit.prev.json`` (rotated by
    ``init_boot`` later in the startup path) and surfaces a single line
    into the ring buffer + stdout.  Best-effort; any exception is
    swallowed.
    """
    try:
        prev = orchestrator.breadcrumbs.read_previous()
    except Exception:
        logger.debug("breadcrumbs: read_previous failed", exc_info=True)
        return
    if prev is None or prev.exit_kind in (None, "graceful"):
        return
    logger.warning(
        "Previous run ended ungracefully: kind=%s last_phase=%s last_phase_status=%s "
        "exit_code=%s exit_signal=%s started_at=%s bridge_version=%s",
        prev.exit_kind,
        prev.last_phase,
        prev.last_phase_status,
        prev.exit_code,
        prev.exit_signal,
        prev.started_at,
        prev.bridge_version,
    )


def _handle_cli_short_circuits() -> None:
    """Handle CLI flags that should exit before the full async runtime starts."""
    import sys

    if "--version" in sys.argv or "-V" in sys.argv:
        print(get_runtime_version())
        sys.exit(0)


if __name__ == "__main__":
    _handle_cli_short_circuits()
    asyncio.run(main())
