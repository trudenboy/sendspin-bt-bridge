"""Per-speaker daemon: aiosendspin client + GStreamer player + status callbacks."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import signal
import socket
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version
from typing import TYPE_CHECKING, Any, Literal, Protocol
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

from aiosendspin.models.artwork import ArtworkChannel, ArtworkStatePayload
from aiosendspin.models.core import (
    DeviceInfo,
    GroupUpdatePayload,
    ServerCommandPayload,
    ServerStatePayload,
)
from aiosendspin.models.types import (
    ArtworkSource,
    ClientLevelCommand,
    PictureFormat,
    PlayerCommand,
    Roles,
    UndefinedField,
)

from sendspin_bridge.config import VERSION as _BRIDGE_VERSION
from sendspin_bridge.services.audio.player.pipeline import default_pulsesink_factory, playout_pulsesink_factory
from sendspin_bridge.services.audio.player.player import InPlaceShift, PcmFormat, StreamPlayer
from sendspin_bridge.services.audio.playout.air_bias import AirFeed, AirSample
from sendspin_bridge.services.audio.playout.air_sensor import AirSensor, AirWindow
from sendspin_bridge.services.audio.playout.air_tap import INTERNAL_ERROR as _AIR_INTERNAL_ERROR
from sendspin_bridge.services.audio.playout.air_tap import WrittenEnvelope
from sendspin_bridge.services.audio.playout.engine import PlayoutSettings
from sendspin_bridge.services.audio.playout.gst_output import LEAD_MS as _PLAYOUT_LEAD_MS
from sendspin_bridge.services.audio.playout.gst_output import PlayoutPlayer, raw_now_us
from sendspin_bridge.services.audio.playout.stats import RateLimitedLog
from sendspin_bridge.services.audio.sink_names import is_bluez_sink_name
from sendspin_bridge.services.ipc.artwork_cache import (
    clear_artwork,
    default_artwork_cache_dir,
    write_artwork,
)
from sendspin_bridge.services.ipc.commands import (
    AIR_ENVELOPE_VERSION,
    AirCommand,
    AirEnvelope,
    AirFold,
    AirSource,
    ClosePairingWindow,
    Command,
    LeaveGroup,
    OpenPairingWindow,
    Pause,
    Play,
    Reconnect,
    SetAirHostOffset,
    SetAvailable,
    SetMeasurementMode,
    SetMinBufferMs,
    SetMute,
    SetRequiredLeadTimeMs,
    SetStandby,
    SetStaticDelayMs,
    SetVolume,
    SetWarmHoldSeconds,
    Transport,
)
from sendspin_bridge.services.ipc.own_server import OwnServer, ServerGate, normalize_host, peer_host_var
from sendspin_bridge.services.ipc.status_store import StatusStore

UTC = timezone.utc

logger = logging.getLogger(__name__)

# Player commands the bridge accepts. Sendspin 1.0.0-rc1 declares them in
# client/state (never the hello) and names the delay command set_output_delay.
# Delay changes closer together than this are applied as one resync.
_DELAY_RESYNC_QUIET_S = 0.15
# A delay change up to this size is applied on the running output (the
# PulseAudio stream is kept, so a Bluetooth speaker does not re-buffer with a
# new offset); a larger one rebuilds the output.
_MAX_IN_PLACE_SHIFT_US = 2_000_000
# A compensated chunk must reach PulseAudio before the sink renders it, i.e.
# the sink's lookahead (PA "sink latency") ahead of its play time; the declared
# lead covers a measured lookahead plus this much.
_LEAD_MARGIN_MS = 50.0
# The modes that run the playout engine (PLAYOUT_SYNC); anything else is ``off``.
PLAYOUT_MODES = ("measure", "loop")
# In those modes a chunk must reach the engine before the PulseAudio buffer, the
# appsrc lead and this margin ahead of its play time: the declared start lead is
# raised to cover them.
_PLAYOUT_LEAD_MARGIN_MS = 100.0
_LEAD_BUDGET_WARN_MS = 1500.0
_monotonic = time.monotonic
# Bounded natural end-of-stream drain window (#616): when MA finishes a short
# clip (like TTS) without multi-second send-ahead left, flush the decoder tail
# and let PulseAudio/A2DP play it out instead of cutting off the last word.
_NATURAL_END_MIN_REMAINING_US = -5_000_000
_NATURAL_END_MAX_REMAINING_US = 1_000_000
_END_DRAIN_MARGIN_S = 0.25
_MAX_END_DRAIN_S = 2.5
# Opening a PulseAudio output can take a second or more (a Bluetooth sink waits
# for its A2DP transport). It runs in a worker thread; the chunks that arrive
# meanwhile wait here (oldest dropped beyond this many, ~50 s of 25 ms chunks).
_MAX_OPENING_CHUNKS = 2048
# An open still running after this long is abandoned (its output is closed if it
# ever finishes); the next stream start or chunk opens anew.
_OPEN_TIMEOUT_S = 5.0
# #555: opening a Bluetooth output costs ~1.0-1.5 s, and a stream start that pays it
# while the first chunk is already due loses that chunk's head (110-210 ms dropped)
# and starts late. The daemon opens the output right after it starts instead, when the
# sink is known, and holds it until audio comes; a stream that starts in that window
# finds an open output. The hold ends when the output has been idle this long (the
# speaker can idle out again) or when the stream starts.
_PREOPEN_DELAY_S = 1.5
_PREOPEN_HOLD_S = 180.0
# A failed open is retried no sooner than this, doubling per failure up to the max.
_OPEN_RETRY_MIN_S = 0.5
_OPEN_RETRY_MAX_S = 10.0
# PyAV (the FLAC decoder) is imported in a worker thread this long after the
# daemon starts, so neither the handshake nor the first stream/start waits for it.
_DECODER_WARMUP_DELAY_S = 5.0


def _load_decoder_library() -> None:
    import importlib

    importlib.import_module("av")


def _warm_decoder_library() -> None:
    try:
        _load_decoder_library()
    except Exception as exc:  # the first FLAC stream then loads it (or reports it)
        logger.debug("decoder library warm-up failed: %s", exc)


# The stream start timing line waits until the output has settled.
_START_TIMING_DELAY_S = 2.0
_CLOCK_DIAG_INTERVAL_S = 1.0
_PLAYER_COMMANDS = [
    PlayerCommand.VOLUME,
    PlayerCommand.MUTE,
    PlayerCommand.SET_OUTPUT_DELAY,
    PlayerCommand.SET_MULTICHANNEL_GROUP,
]


@dataclass(frozen=True, slots=True)
class DaemonArgs:
    client_id: str
    client_name: str
    url: str | None = None
    listen_port: int = 8928
    static_delay_ms: float = 0.0
    initial_volume: int = 100
    initial_muted: bool = False
    interface: str | None = None
    sink_name: str | None = None
    pulse_latency_msec: int = 600
    slave_method: str = "skew"
    identity_path: str | None = None
    pairing_store_path: str | None = None
    require_pairing: bool = False
    # ``pa``: volume and mute are the sink's own (PulseVolumeController).
    # ``sendspin``: they scale this daemon's stream; the sink is never touched.
    volume_controller: str = "pa"
    # Fix the pipeline latency to the PulseAudio buffer and take it out of
    # every timestamp (SENDSPIN_COMPENSATE_OUTPUT_LATENCY, default on).
    compensate_output_latency: bool = True
    # Let pulsesink provide its audio clock so its rate can be logged
    # (SENDSPIN_PLAYOUT_DIAG=1). The pipeline stays on the system clock.
    playout_diag: bool = False
    # PLAYOUT_SYNC: ``off`` keeps the legacy StreamPlayer (3.1.0-beta.5
    # behaviour); ``measure`` and ``loop`` run the playout engine.
    playout_mode: str = "off"
    # The spawn's ``playout`` dict: PlayoutSettings fields beyond the mode.
    playout: dict | None = None
    # The player's idle mode: ``power_save``/``auto_disconnect`` mean the speaker is meant to
    # sleep, so the output is not pre-opened (#555) and held against its idle timers.
    idle_mode: str = "default"
    # The spawn's ``air_sensor`` dict ({"enabled": True, "host_offset_ms": …}), sent only when the
    # sensor is effective for this speaker; None (switch off) = no sensor, no tap, no air commands.
    air_sensor: dict | None = None
    # How long the output stays open after stream/end (0..300 s), the power-save idle delay it is
    # capped by, and whether an external measurement (MA calibration / room correction) is running.
    warm_hold_seconds: int = 30
    power_save_delay_minutes: int = 1
    measurement_mode: bool = False
    artwork_cache_dir: str | None = None
    artwork_cache_key: str | None = None
    local_pairing_enabled: bool = False
    local_pairing_host: str = "172.30.32.1"
    multichannel_group: dict | None = None
    multichannel_group_path: str | None = None


def _log_command_task_result(task: asyncio.Future[Any], label: str) -> None:
    """Log a background command task failure without treating cancellation as an error."""
    if task.cancelled():
        return
    try:
        error = task.exception()
    except asyncio.CancelledError:
        return
    if error is not None:
        logger.debug("%s error: %s", label, error)


class _AirCalibrationTee:
    """The air sink: every command goes to the sensor; a host offset also seeds the feed."""

    def __init__(self, sensor: AirSensor, set_host_offset: Callable[[float | None], None]) -> None:
        self._sensor = sensor
        self._set_host_offset = set_host_offset

    def submit(self, command: AirCommand) -> None:
        if isinstance(command, SetAirHostOffset):
            self._set_host_offset(command.offset_ms)
        else:
            self._sensor.submit(command)


class AirSink(Protocol):
    """Where the daemon hands validated air commands (the AirSensor, wired in later).

    ``submit`` runs on the daemon loop and must not block; whatever it raises is
    counted and contained by :meth:`BridgeDaemon.air_intake`.
    """

    def submit(self, command: AirCommand) -> None: ...


class BridgeDaemon:
    """Mirrors aiosendspin + Player status into the bridge status dict."""

    # Single source of truth for the player state advertised in client/state
    # messages we emit (e.g. when pushing a Web-UI-driven static_delay_ms back
    # to MA). aiosendspin's handshake calls send_player_state with
    # PlayerStateType.SYNCHRONIZED once at connect, and the bridge currently
    # has no concept of error / buffering states surfaced over client/state —
    # the AudioPlayer either streams or stops, with errors reported out-of-band
    # (status envelope, daemon stderr). Keeping this as a class attribute lets
    # future state-management code mutate it in one place without touching
    # every send_player_state call site.
    _last_player_state: object | None = None  # set in __init__ from PlayerStateType

    def __init__(
        self,
        args: DaemonArgs,
        status: StatusStore | dict,
        bluetooth_sink_name: str | None,
        on_status_change: Callable[[], None] | None = None,
        *,
        bt_product_name: str = "",
        bt_manufacturer: str = "",
        required_lead_time_ms: float = 250.0,
        min_buffer_ms: float = 250.0,
        own_server: OwnServer | None = None,
        own_server_only: bool = True,
    ) -> None:
        self._args = args
        self._gate = ServerGate(
            own_server,
            enforce=own_server_only,
            on_refused=self._publish_refusals,
            logger=logger,
        )
        self._client: Any = None
        self._listener: Any = None
        self._connection_lock: asyncio.Lock | None = None
        self._player: StreamPlayer | PlayoutPlayer | None = None
        self._audio_handler: Any = None
        # The sink the current player plays to, and whether the playout engine
        # gave up for the rest of this process (see fall_back_to_legacy).
        self._sink_name: str | None = None
        self._playout_fell_back = False
        self._decoder: Any = None
        self._decoder_format: tuple[str, int, int, int, bytes | None] | None = None
        self._next_play_time_us: int | None = None
        self._pending_play_time_us: int | None = None
        self._pairing_window_task: asyncio.Task[None] | None = None
        self._volume = args.initial_volume
        self._muted = args.initial_muted
        self._available = True
        self._volume_controller: Any = None
        self._sink_write_seq = 0
        self._local_pairing_server: Any = None
        self._multichannel_group: dict | None = self._load_initial_multichannel_group()
        if self._multichannel_group is not None:
            status["multichannel_group"] = self._multichannel_group
        self._static_delay_ms = max(0.0, min(5000.0, args.static_delay_ms))
        self._server_delay_seq = 0
        # The output delay the queued audio is timed with, the latest one set,
        # and the pending coalesced resync (see _on_output_delay_change).
        self._player_delay_ms: float | None = None
        self._target_delay_ms: float | None = None
        self._delay_resync_handle: asyncio.TimerHandle | None = None
        self._end_drain_handle: asyncio.TimerHandle | None = None
        self._bridge_status = status
        self._bluetooth_sink_name = bluetooth_sink_name
        self._on_status_change = on_status_change
        # Per-device identity advertised to MA via client/hello.device_info.
        # Empty strings mean "fall back to the bridge-wide identity" so MA
        # always sees something useful even when BlueZ Modalias is missing
        # or the speaker hasn't reported a friendly Name/Alias yet.
        self._bt_product_name = bt_product_name
        self._bt_manufacturer = bt_manufacturer
        self._required_lead_time_ms = required_lead_time_ms
        self._min_buffer_ms = min_buffer_ms
        self._clock_diag_task: asyncio.Task[None] | None = None
        self._start_timing_task: asyncio.Task[None] | None = None
        # Largest PulseAudio sink lookahead measured at a stream start (ms).
        self._sink_lookahead_ms: float | None = None
        # What the last stream start that opened a new output cost, in ms:
        # {"output_open_ms", "loop_block_ms"} (the latter only when opened off the loop).
        self._start_cost: dict[str, float] | None = None
        self._decoder_warmup_task: asyncio.Task[None] | None = None
        # An output being opened off the loop, and the chunks waiting for it.
        self._opening: asyncio.Future[Any] | None = None
        self._opening_chunks: deque[tuple[int, bytes, PcmFormat]] = deque(maxlen=_MAX_OPENING_CHUNKS)
        self._opening_discard = False
        self._opening_began = 0.0
        self._loop_block_ms = 0.0
        self._opening_from_start = False
        # A pre-open (#555): the output is opened before any stream, so no input format is set at
        # adopt; the first start(format) does that. Its hold timers are cancelled by that start.
        self._opening_from_preopen = False
        self._opening_set_format = True
        self._preopen_awaiting_stream = False
        self._preopen_handle: asyncio.TimerHandle | None = None
        self._preopen_expiry: asyncio.TimerHandle | None = None
        self._opening_watchdog: asyncio.TimerHandle | None = None
        self._open_failures = 0
        self._open_retry_at = 0.0
        self._warned_hung_open = False
        self._first_arrival_lead_us: int | None = None
        self._warned_min_latency = False
        self._warned_zero_sink_latency = False
        self._warned_lead_budget = False
        # Air commands from the parent: validated ones go to the sink; without
        # one they are counted as ignored (R-6: the parent should not send them).
        self._air_sink: AirSink | None = None
        self.air_counters: dict[str, int] = {"accepted": 0, "ignored": 0, "invalid": 0, "errors": 0}
        self.air_log = RateLimitedLog(logger, clock=time.monotonic)
        # The air sensor (built only when the parent asked for it in measure mode), the tap
        # every playout player of this daemon writes into, and the loop its events run on.
        self._air_tap: WrittenEnvelope | None = None
        self._air_sensor: AirSensor | None = None
        self._air_feed: AirFeed | None = None
        self._air_loop: asyncio.AbstractEventLoop | None = None
        self._air_no_loop_logged = False
        # Warm hold (output kept open after stream/end) and the measurement-mode flag.
        self._warm_hold_seconds = int(self._args.warm_hold_seconds)
        self._measurement_mode = bool(self._args.measurement_mode)
        self._warm_hold_active = False
        self._warm_hold_handle: asyncio.TimerHandle | None = None
        self._controller_owns_queue_state = False
        self._artwork_cache_dir = self._args.artwork_cache_dir or default_artwork_cache_dir()
        self._artwork_cache_key = self._args.artwork_cache_key or self._args.client_id
        self._command_tasks: set[asyncio.Task[Any]] = set()
        self._reconnect_task: asyncio.Task[Any] | None = None
        self._observed_reanchor_marker_us: int | None = None
        self._build_air_sensor()

    def _build_air_sensor(self) -> None:
        """Build the sensor and take air commands, if the spawn asked for it (measure and loop modes)."""
        params = self._args.air_sensor
        if not isinstance(params, dict) or params.get("enabled") is not True:
            return
        if self._args.playout_mode not in ("measure", "loop"):
            return
        self._air_tap = WrittenEnvelope()
        if self._args.playout_mode == "loop":
            self._air_feed = AirFeed()
            self._air_feed.set_host_offset(params.get("host_offset_ms"))
        self._air_sensor = AirSensor(
            tap=self._air_tap,
            now_us=raw_now_us,
            on_window=self._air_feed_push if self._air_feed is not None else None,
        )
        self.attach_air_sink(_AirCalibrationTee(self._air_sensor, self._air_set_host_offset))

    def _air_set_host_offset(self, offset_ms: float | None) -> None:
        """A remembered clean-start host offset seeds the bias of the next engine (loop mode)."""
        if self._air_feed is not None:
            self._air_feed.set_host_offset(offset_ms)

    def _air_feed_push(self, win: AirWindow, confidence: float | None) -> None:
        """The sensor's ``on_window`` hook (daemon loop): one accepted window to the engine's feed."""
        feed = self._air_feed
        if feed is None or confidence is None or not (win.x_lo_ns < win.x_hi_ns):
            return
        feed.push(
            AirSample(
                tap_gen=win.gen,
                x_lo_ns=win.x_lo_ns,
                x_hi_ns=win.x_hi_ns,
                at_us=win.at_us,
                h_us=win.h_us,
                confidence=confidence,
            )
        )

    def _air_engine_event(self, kind: str) -> None:
        """The player's listener (feeder or caller thread): the sensor sees the event on the loop.

        Without a usable loop the event is dropped (the sensor is loop-only, never run on the
        feeder); after a fallback the retired player's events are dropped too.
        """
        if self._air_sensor is None or self._playout_fell_back:
            return
        loop = self._air_loop
        if loop is None or loop.is_closed():
            if not self._air_no_loop_logged:
                self._air_no_loop_logged = True
                logger.debug("air sensor: no event loop for engine events; dropping %s", kind)
            return
        try:
            loop.call_soon_threadsafe(self._air_on_loop, kind)
        except RuntimeError:  # the loop closed in between
            logger.debug("air sensor: engine event %s dropped (loop closed)", kind)

    def _air_on_loop(self, kind: Any) -> None:
        sensor = self._air_sensor
        if sensor is None or self._playout_fell_back:
            return
        try:
            sensor.on_engine_event(kind)
        except Exception:
            logger.debug("air sensor: engine event %s failed", kind, exc_info=True)

    async def air_step(self) -> None:
        """One sensor step (daemon loop); whatever it raises disables only the sensor."""
        sensor = self._air_sensor
        if sensor is None:
            return
        try:
            await sensor.step()
            feed = self._air_feed
            if feed is not None:
                feed.set_lock(*sensor.lock_state())
                feed.set_key(*sensor.key())
        except Exception:
            with contextlib.suppress(Exception):
                sensor.fail()

    def air_snapshot(self) -> dict[str, object] | None:
        """The ``air_sensor`` status (daemon loop); None when no sensor was built (no status key)."""
        sensor = self._air_sensor
        if sensor is None:
            return None
        try:
            snap = dict(sensor.snapshot())
        except Exception:
            with contextlib.suppress(Exception):
                sensor.fail()
            snap = {"state": "unavailable", "reason": _AIR_INTERNAL_ERROR}
        snap["accepts"] = self.air_accepts()
        return snap

    def attach_air_sink(self, sink: AirSink) -> None:
        self._air_sink = sink

    def detach_air_sink(self) -> None:
        self._air_sink = None

    def air_accepts(self) -> list[int]:
        """The air payload versions this daemon takes now (``air_sensor.accepts``)."""
        return [AIR_ENVELOPE_VERSION] if self._air_sink is not None else []

    def air_intake(self, command: AirCommand) -> None:
        """Hand one validated air command to the sink; never raises."""
        sink = self._air_sink
        if sink is None:
            self.air_ignore()
            return
        try:
            sink.submit(command)
        except Exception as exc:
            self.air_counters["errors"] += 1
            self.air_log.warning("errors", "Air sensor rejected a command: %s", type(exc).__name__)
            return
        self.air_counters["accepted"] += 1

    def air_ignore(self) -> None:
        """Count one air command that arrived while no sensor takes them."""
        self.air_counters["ignored"] += 1
        self.air_log.warning("ignored", "Ignoring air commands: this daemon has no air sensor")

    def air_note_invalid(self, reason: str) -> None:
        """Count one dropped air message; ``reason`` names the field, never its value."""
        self.air_counters["invalid"] += 1
        self.air_log.warning("invalid", "Dropping invalid air command (%s); one warning per 10 min", reason)

    def _notify(self) -> None:
        """Notify subscriber that status has changed (no-op if no callback)."""
        if self._on_status_change:
            try:
                self._on_status_change()
            except Exception as exc:
                logger.warning("on_status_change callback failed: %s", exc)

    def _spawn_command_task(self, coro: Coroutine[Any, Any, Any], label: str) -> asyncio.Task[Any]:
        """Track a fire-and-forget command coroutine so daemon shutdown cancels it."""
        if not hasattr(self, "_command_tasks"):
            self._command_tasks = set()
        task: asyncio.Task[Any] = asyncio.ensure_future(coro)
        self._command_tasks.add(task)
        task.add_done_callback(self._command_tasks.discard)

        def _on_done(done: asyncio.Future[Any]) -> None:
            _log_command_task_result(done, label)

        task.add_done_callback(_on_done)
        return task

    def cancel_command_tasks(self) -> None:
        """Cancel and clear any pending background tasks spawned by IPC commands."""
        tasks = getattr(self, "_command_tasks", None)
        if not tasks:
            return
        for task in list(tasks):
            task.cancel()
        tasks.clear()

    @property
    def playout_enabled(self) -> bool:
        """Whether the daemon was configured with the playout sync engine active."""
        return getattr(getattr(self, "_args", None), "playout_mode", "off") in PLAYOUT_MODES

    def read_playout_snapshot(self) -> dict[str, Any] | None:
        """Return a shallow copy of the current player's playout metrics, or ``None``."""
        audio_handler = getattr(self, "_audio_handler", None)
        metrics_fn = getattr(audio_handler, "metrics", None)
        if not callable(metrics_fn):
            return None
        metrics = metrics_fn()
        playout = metrics.get("playout") if isinstance(metrics, dict) else None
        return dict(playout) if isinstance(playout, dict) else None

    def collect_timing_snapshot(self) -> dict[str, object] | None:
        """Collect a timing telemetry snapshot if both audio handler and client exist."""
        audio_handler = getattr(self, "_audio_handler", None)
        client = getattr(self, "_client", None)
        if audio_handler is None or client is None:
            return None
        from sendspin_bridge.services.audio.timing_telemetry import collect_timing_snapshot

        return collect_timing_snapshot(audio_handler, client)

    def observe_reanchor(self) -> tuple[bool, float | None]:
        """Detect a new structured re-anchor marker on the active audio handler."""
        audio_handler = getattr(self, "_audio_handler", None)
        if audio_handler is None:
            return (False, None)
        try:
            marker = int(getattr(audio_handler, "_last_reanchor_loop_time_us", 0) or 0)
        except (TypeError, ValueError, OverflowError):
            return (False, None)
        previous = getattr(self, "_observed_reanchor_marker_us", None)
        self._observed_reanchor_marker_us = marker
        if marker <= 0 or marker == previous:
            return (False, None)
        try:
            sync_error_ms: float | None = float(getattr(audio_handler, "_sync_error_filtered_us", 0.0)) / 1000.0
        except (TypeError, ValueError, OverflowError):
            sync_error_ms = None
        return (True, sync_error_ms)

    async def handle_command(self, cmd: Command, *, default_sink: str | None = None) -> None:
        """Execute a decoded parent IPC command against this daemon."""
        if isinstance(cmd, (Pause, Play)):
            client = getattr(self, "_client", None)
            if client and getattr(client, "connected", False):
                from aiosendspin.models.types import MediaCommand

                mc = MediaCommand.PAUSE if isinstance(cmd, Pause) else MediaCommand.PLAY
                self._spawn_command_task(client.send_group_command(mc), "send_group_command")
            return
        if isinstance(cmd, SetVolume):
            self._bridge_status["volume"] = cmd.value
            self._notify()
            self.apply_bridge_volume(volume=cmd.value)
            return
        if isinstance(cmd, SetMute):
            self._bridge_status["muted"] = cmd.muted
            self._notify()
            self.apply_bridge_volume(muted=cmd.muted)
            return
        if isinstance(cmd, Reconnect):
            client = getattr(self, "_client", None)
            if client is not None:

                async def _delayed_reconnect(_client=client, _delay=cmd.delay_s) -> None:
                    from aiosendspin.models.types import GoodbyeReason

                    # ``restart``: the point is to come straight back. The
                    # default ``shutdown`` made the server stop dialling us.
                    await _client.disconnect(GoodbyeReason.RESTART)
                    if _delay > 0:
                        # Give MA time to process ClientRemovedEvent and unregister
                        # the old player before the auto-reconnect sends a new client_hello
                        await asyncio.sleep(_delay)

                self._reconnect_task = self._spawn_command_task(_delayed_reconnect(), "reconnect")
            return
        if isinstance(cmd, SetStaticDelayMs):
            await self._handle_set_static_delay_ms(cmd.value)
            return
        if isinstance(cmd, (SetRequiredLeadTimeMs, SetMinBufferMs)):
            await self._handle_lead_or_buffer_command(cmd)
            return
        if isinstance(cmd, Transport):
            self._handle_transport_command(cmd)
            return
        if isinstance(cmd, SetStandby):
            target = cmd.sink or default_sink
            self.retarget_sink(target)
            logger.info("Player sink retargeted to %s", target)
            return
        if isinstance(cmd, OpenPairingWindow):
            self.open_pairing_window()
            logger.info("Opened Sendspin pairing window")
            return
        if isinstance(cmd, ClosePairingWindow):
            self.close_pairing_window()
            logger.info("Closed Sendspin pairing window")
            return
        if isinstance(cmd, SetAvailable):
            await self.set_available(cmd.available)
            return
        if isinstance(cmd, LeaveGroup):
            await self.leave_group()
            return
        if isinstance(cmd, SetWarmHoldSeconds):
            seconds = max(0, min(300, int(cmd.value)))
            self.set_warm_hold_seconds(seconds)
            self._bridge_status["warm_hold_seconds"] = seconds
            self._notify()
            return
        if isinstance(cmd, SetMeasurementMode):
            self.set_measurement_mode(cmd.enabled)
            return
        if isinstance(cmd, (AirEnvelope, AirSource, SetAirHostOffset, AirFold)):
            if self.air_accepts():
                self.air_intake(cmd)
            else:
                self.air_ignore()

    async def _handle_set_static_delay_ms(self, raw_delay_ms: float) -> None:
        delay_ms = max(0.0, min(5000.0, float(raw_delay_ms)))
        client = getattr(self, "_client", None)
        setter = getattr(client, "set_output_delay_ms", None) if client else None
        applied = False
        if callable(setter):
            try:
                setter(delay_ms)
                applied = True
            except Exception as exc:
                logger.warning("set_output_delay_ms failed: %s", exc)
        else:
            logger.warning("set_output_delay_ms not supported by current sendspin client — value ignored")
        # Only refresh the daemon-level cache if the local apply actually
        # succeeded. The cache feeds _create_client(self._static_delay_ms)
        # on the next server reconnect; updating it after a failed/ignored
        # apply would silently retry the broken value across reconnects.
        if applied:
            self._static_delay_ms = delay_ms
            self._bridge_status["static_delay_ms"] = round(delay_ms)
            self._check_lead_budget()
            self._notify()
        # Push the updated player state to MA so its slider repaints.
        # aiosendspin.set_output_delay_ms updates the delay locally
        # but does NOT auto-emit client/state — explicit push is required.
        if applied and client is not None and getattr(client, "connected", False):
            try:
                await client.send_player_state(
                    available=True,
                    volume=int(getattr(self, "_volume", 100)),
                    muted=bool(getattr(self, "_muted", False)),
                )
            except Exception as exc:
                logger.warning("Failed to push static_delay_ms to MA: %s", exc)

    async def _handle_lead_or_buffer_command(self, cmd: SetRequiredLeadTimeMs | SetMinBufferMs) -> None:
        cmd_name = "set_required_lead_time_ms" if isinstance(cmd, SetRequiredLeadTimeMs) else "set_min_buffer_ms"
        client = getattr(self, "_client", None)
        if client is None:
            logger.warning("%s ignored — client not available", cmd_name)
            return
        value_ms = max(0.0, min(30000.0, float(cmd.value)))
        attr = "required_lead_time_ms" if isinstance(cmd, SetRequiredLeadTimeMs) else "min_buffer_ms"
        setter = getattr(client, f"set_{attr}", None)
        if not callable(setter):
            logger.warning("%s not supported by current sendspin client", cmd_name)
            return
        try:
            if attr == "required_lead_time_ms":
                sent = float(self.declared_lead_time_ms(value_ms))
                self._bridge_status["declared_lead_time_ms"] = round(sent)
            else:
                sent = value_ms
            setter(sent)
            setattr(self, f"_{attr}", value_ms)
            self._bridge_status[attr] = round(value_ms)
            if attr == "required_lead_time_ms":
                self._bridge_status["effective_required_lead_time_ms"] = round(self._effective_lead_ms())
            self._check_lead_budget()
            self._notify()
            if getattr(client, "connected", False):
                await client.send_player_state(
                    available=True,
                    volume=int(getattr(self, "_volume", 100)),
                    muted=bool(getattr(self, "_muted", False)),
                )
        except Exception as exc:
            logger.warning("%s failed: %s", cmd_name, exc)

    def _handle_transport_command(self, cmd: Transport) -> None:
        client = getattr(self, "_client", None)
        if not client or not getattr(client, "connected", False):
            logger.warning("Transport command %r ignored — client not connected", cmd.action)
            return
        from aiosendspin.models.types import MediaCommand

        transport_map = {mc.value: mc for mc in MediaCommand}
        mc = transport_map.get(cmd.action)
        if mc is None:
            logger.warning("Unknown transport action: %s", cmd.action)
            return
        kwargs: dict[str, Any] = {}
        value = cmd.value
        if mc == MediaCommand.VOLUME and value is not None:
            try:
                kwargs["volume"] = max(0, min(100, int(value)))
            except (ValueError, TypeError):
                logger.warning("Invalid volume value for transport: %s", value)
                return
        elif mc == MediaCommand.MUTE and value is not None:
            kwargs["mute"] = bool(value)
        elif mc == MediaCommand.SEEK:
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                logger.warning("Invalid seek position for transport: %r", value)
                return
            kwargs["position_ms"] = value
        elif mc == getattr(MediaCommand, "SEEK_RELATIVE", None):
            if isinstance(value, bool) or not isinstance(value, int) or not -3_600_000 <= value <= 3_600_000:
                logger.warning("Invalid seek_relative offset for transport: %r", value)
                return
            kwargs["offset_ms"] = value
        self._spawn_command_task(client.send_group_command(mc, **kwargs), f"transport {cmd.action}")

    async def run(self) -> int:
        logger.info("Starting daemon: %s", self._args.client_id)
        loop = asyncio.get_running_loop()
        if self._air_sensor is not None:
            self._air_loop = loop  # engine events from the feeder threads are handed to this loop
        main_task = asyncio.current_task()
        assert main_task is not None

        def signal_handler() -> None:
            main_task.cancel()

        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(signal.SIGINT, signal_handler)
            loop.add_signal_handler(signal.SIGTERM, signal_handler)

        self._static_delay_ms = max(0.0, min(5000.0, self._args.static_delay_ms))
        # Report the delay the client starts with, so the parent shows it before
        # Music Assistant ever sends one.
        self._bridge_status["static_delay_ms"] = round(self._static_delay_ms)
        await self._load_identity_and_pairing_store()
        if self._identity is not None:
            # MA keys the player by this id, not by the bridge's player id.
            self._bridge_status["sendspin_client_id"] = self._identity.peer_id
        self._client = self._create_client(self._static_delay_ms)
        sink_name = self._args.sink_name or self._bluetooth_sink_name
        self._player = self._make_player(sink_name)
        self._audio_handler = self._player
        self._schedule_preopen()
        self._clock_diag_task = asyncio.create_task(self._clock_diag_loop())
        # Loaded on the first FLAC stream/start, PyAV's import would hold the
        # loop (0.07 s warm, seconds from a cold disk); load it in a worker
        # thread once the daemon has settled instead.
        self._decoder_warmup_task = asyncio.create_task(self._warm_decoder_later())
        if self._scales_stream:
            self._apply_stream_volume()
        elif self._bluetooth_sink_name:
            try:
                from sendspin_bridge.services.audio.pa_volume_controller import PulseVolumeController

                self._volume_controller = PulseVolumeController(self._bluetooth_sink_name)
                await self._volume_controller.start_monitoring(self._on_external_volume)
            except Exception as exc:
                logger.warning("PulseVolumeController unavailable: %s", exc)

        try:
            if self._args.url is not None:
                await self._run_client_initiated()
            else:
                await self._run_server_initiated()
        except asyncio.CancelledError:
            logger.debug("Daemon cancelled")
        finally:
            self.cancel_command_tasks()
            if self._delay_resync_handle is not None:
                self._delay_resync_handle.cancel()
                self._delay_resync_handle = None
            if self._opening is not None:
                # The worker thread cannot be cancelled: let it finish and close its output.
                self._opening_discard = True
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(asyncio.shield(self._opening), timeout=5.0)
            if self._opening_watchdog is not None:
                self._opening_watchdog.cancel()
                self._opening_watchdog = None
            for task in (self._clock_diag_task, self._start_timing_task, self._decoder_warmup_task):
                if task is not None:
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
            self._clock_diag_task = None
            self._start_timing_task = None
            self._decoder_warmup_task = None
            if self._pairing_window_task is not None:
                self._pairing_window_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self._pairing_window_task
                self._pairing_window_task = None
            if self._volume_controller is not None:
                with contextlib.suppress(Exception):
                    await self._volume_controller.stop_monitoring()
            self._cancel_end_drain()
            if self._player is not None:
                self._player.stop()
                self._player = None
            if self._client is not None:
                from aiosendspin.models.types import GoodbyeReason

                # Every stop the parent orders brings the daemon back (link
                # drop, standby, config change, bridge restart). ``shutdown``
                # tells the server not to auto-reconnect, and Music Assistant
                # then never dialled the respawned daemon again.
                await self._client.disconnect(GoodbyeReason.RESTART)
                self._client = None
            await self._stop_local_pairing_server()
            if self._listener is not None:
                await self._listener.stop()
                self._listener = None
            logger.info("Daemon stopped")
        return 0

    async def _run_client_initiated(self) -> None:
        assert self._args.url is not None
        await self._connection_loop(self._args.url)

    async def _wait_for_reconnect_command(self) -> None:
        """Let a pending ``Reconnect`` finish closing the client session, and its delay.

        The disconnect listener fires while ``disconnect()`` is still closing the session,
        and ``connect()`` would reuse that session and fail.
        """
        while (task := getattr(self, "_reconnect_task", None)) is not None and not task.done():
            await asyncio.wait({task})

    async def _connection_loop(self, url: str) -> None:
        from aiohttp import ClientError

        assert self._client is not None
        error_backoff = 1.0
        max_backoff = 300.0
        while True:
            try:
                await self._wait_for_reconnect_command()
                await self._client.connect(url)
                # connect() returns once the server admitted us.
                self._mark_server_connected(None, url=url)
                # The player role waits for the first client/state: aiosendspin sends none on
                # its own, so a plain Sendspin server (the bridge's own source, #563) would
                # never start the stream. Sent a moment later: a state pushed in the same tick
                # as the admission is dropped before the server's handshake finishes.
                asyncio.get_running_loop().call_later(1.0, self._report_player_state)
                error_backoff = 1.0
                disconnect_event = asyncio.Event()
                unsubscribe = self._client.add_disconnect_listener(disconnect_event.set)
                await disconnect_event.wait()
                unsubscribe()
                logger.info("Disconnected from server")
                await self._handle_disconnect()
                logger.info("Reconnecting to %s", url)
            except (TimeoutError, OSError, ClientError) as e:
                logger.warning("Connection error (%s), retrying in %.0fs", type(e).__name__, error_backoff)
                await asyncio.sleep(error_backoff)
                error_backoff = min(error_backoff * 2, max_backoff)
            except Exception:
                logger.exception("Unexpected error during connection")
                break

    async def _load_identity_and_pairing_store(self) -> None:
        identity_path = getattr(self._args, "identity_path", None)
        pairing_path = getattr(self._args, "pairing_store_path", None)
        if identity_path:
            from pathlib import Path

            from sendspin_bridge.services.ipc.client_identity import load_or_create_identity

            self._identity = load_or_create_identity(Path(identity_path))
        if pairing_path:
            from aiosendspin.noise.trust_store import FileClientPairingStore

            self._pairing_store = await FileClientPairingStore.open(pairing_path)
            await self._apply_pairing_policy()
        await self._refresh_pairing_state()
        await self._ensure_local_pairing_server()

    async def _stop_local_pairing_server(self) -> None:
        server = getattr(self, "_local_pairing_server", None)
        self._local_pairing_server = None
        if getattr(self, "_client", None) is not None:
            with contextlib.suppress(Exception):
                self._client._local_pairing_port = None
        if server is not None:
            with contextlib.suppress(Exception):
                await server.stop()

    async def _ensure_local_pairing_server(self) -> None:
        """Serve an ephemeral PSK token on the hassio network when unpaired in HA add-on mode."""
        if (
            not bool(getattr(self._args, "require_pairing", False))
            or not bool(getattr(self._args, "local_pairing_enabled", False))
            or getattr(self, "_pairing_store", None) is None
            or getattr(self, "_identity", None) is None
            or self._bridge_status.get("pairing_state") == "paired"
        ):
            await self._stop_local_pairing_server()
            return
        if getattr(self, "_local_pairing_server", None) is not None:
            return
        try:
            from aiosendspin.noise.pairing_token import PSKPairingToken, encode_psk_token
            from aiosendspin.noise.trust_store import PairingPsk, generate_psk, psk_id_for

            from sendspin_bridge.services.ipc.local_pairing import (
                LOCAL_PAIRING_HOST,
                LocalPairingServer,
                install_local_pairing_hello_hook,
            )

            psk = generate_psk()
            await self._pairing_store.set_pairing_psk(PairingPsk(psk_id=psk_id_for(psk), psk=psk))
            client_id_for_token = self._identity.peer_id
            token = encode_psk_token(PSKPairingToken(client_id=client_id_for_token, pairing_psk=psk))
            install_local_pairing_hello_hook()
            host = str(getattr(self._args, "local_pairing_host", LOCAL_PAIRING_HOST) or LOCAL_PAIRING_HOST)
            server = LocalPairingServer(token, host=host)
            port = await server.start()
            self._local_pairing_server = server
            if getattr(self, "_client", None) is not None:
                self._client._local_pairing_port = port
        except Exception as exc:
            logger.debug("Local auto-pairing unavailable (falling back to PIN): %s", exc)
            await self._stop_local_pairing_server()

    async def _refresh_pairing_state(self) -> None:
        if not bool(getattr(self._args, "require_pairing", False)):
            self._bridge_status["pairing_state"] = "disabled"
            self._notify()
            await self._stop_local_pairing_server()
            return
        store = getattr(self, "_pairing_store", None)
        records = await store.list_records() if store is not None else ()
        paired = any(getattr(record, "server_id", None) for record in records)
        self._bridge_status["pairing_state"] = "paired" if paired else "unpaired"
        self._notify()
        if paired:
            await self._stop_local_pairing_server()

    async def _apply_pairing_policy(self) -> None:
        store = getattr(self, "_pairing_store", None)
        if store is None:
            return
        from dataclasses import replace

        require_pairing = bool(getattr(self._args, "require_pairing", False))
        current = await store.get_pairing_config()
        desired = replace(
            current,
            unpaired_access_enabled=not require_pairing,
            dynamic_pairing_code_enabled=require_pairing,
            static_pairing_code_enabled=False,
        )
        if desired != current:
            await store.store_pairing_config(desired)
            logger.info(
                "Sendspin pairing %s (unpaired access %s)",
                "required" if require_pairing else "disabled",
                "off" if require_pairing else "on",
            )

    def _pairing_support(self):
        if not bool(getattr(self._args, "require_pairing", False)):
            return None
        try:
            from aiosendspin.client.models import PairingSupport
        except Exception:
            return None

        async def _pairing_code_display(code: str | None, *, grouped: str | None = None) -> None:
            # The grouped form ("123 456") is the one meant for people.
            shown = grouped or code
            self._bridge_status["pairing_pin"] = shown
            if shown:
                logger.debug("Sendspin pairing code is ready for display")
                self._bridge_status["pairing_state"] = "pin_displayed"
            else:
                self._bridge_status["pairing_window_open"] = False
                await self._refresh_pairing_state()
            self._notify()

        return PairingSupport(pairing_code_display=_pairing_code_display)

    def open_pairing_window(self) -> None:
        client = getattr(self, "_client", None)
        opener = getattr(client, "open_pairing_window", None) if client is not None else None
        if callable(opener):
            opener()
            self._bridge_status["pairing_window_open"] = bool(getattr(client, "pairing_window_open", True))
            self._bridge_status["pairing_state"] = "window_open"
            self._bridge_status["pairing_abort_reason"] = None
            self._notify()
            if self._pairing_window_task is None or self._pairing_window_task.done():
                self._pairing_window_task = asyncio.create_task(self._watch_pairing_window(client))

    def close_pairing_window(self) -> None:
        """Close/cancel any open Sendspin pairing window on user request."""
        client = getattr(self, "_client", None)
        if client is not None:
            for method_name in ("close_pairing_window", "cancel_pairing"):
                method = getattr(client, method_name, None)
                if callable(method):
                    with contextlib.suppress(Exception):
                        method()
        window_task = getattr(self, "_pairing_window_task", None)
        if window_task is not None:
            window_task.cancel()
            self._pairing_window_task = None
        self._bridge_status["pairing_window_open"] = False
        self._bridge_status["pairing_pin"] = None
        self._bridge_status["pairing_abort_reason"] = None
        self._notify()
        with contextlib.suppress(RuntimeError):
            asyncio.get_running_loop().create_task(self._refresh_pairing_state())

    def _on_pairing_abort(self, reason: Any = None, *_args: Any) -> None:
        """Record pairing abort reason when the server or user cancels an attempt."""
        label = getattr(reason, "value", reason)
        cleaned = str(label or "aborted").strip() or "aborted"
        self._bridge_status["pairing_window_open"] = False
        self._bridge_status["pairing_pin"] = None
        self._bridge_status["pairing_abort_reason"] = cleaned
        self._notify()
        with contextlib.suppress(RuntimeError):
            asyncio.get_running_loop().create_task(self._refresh_pairing_state())

    async def set_available(self, available: bool) -> None:
        """Advertise availability changes cleanly via ``send_available``."""
        self._available = bool(available)
        client = getattr(self, "_client", None)
        if client is None or not getattr(client, "connected", False):
            return
        sender = getattr(client, "send_available", None)
        if callable(sender):
            await sender(available=self._available)
            return
        await client.send_player_state(available=self._available, volume=self._volume, muted=self._muted)

    async def leave_group(self) -> None:
        """Leave the active playback group via native ``client/leave``."""
        client = getattr(self, "_client", None)
        if client is None or not getattr(client, "connected", False):
            logger.warning("leave_group ignored — client not connected")
            return
        sender = getattr(client, "send_leave", None)
        if callable(sender):
            await sender()

    async def _watch_pairing_window(self, client: object) -> None:
        while bool(getattr(client, "pairing_window_open", False)):
            await asyncio.sleep(0.05)
        self._bridge_status["pairing_window_open"] = False
        if not self._bridge_status.get("pairing_pin"):
            await self._refresh_pairing_state()
        self._notify()

    def _on_external_volume(self, volume: int, muted: bool) -> None:
        """The sink changed outside Music Assistant (the bridge's slider, the
        speaker's own buttons). The daemon holds the controller's only
        callback, so it is also the one that tells Music Assistant — otherwise
        MA keeps the old value and restores it later."""
        self._volume = volume
        self._muted = muted
        self._bridge_status["volume"] = volume
        self._bridge_status["muted"] = muted
        self._notify()
        self._report_player_state()

    @property
    def _playout_active(self) -> bool:
        """Whether new players run the playout engine (PLAYOUT_SYNC on, no fallback yet)."""
        args = getattr(self, "_args", None)
        return getattr(args, "playout_mode", "off") in PLAYOUT_MODES and not getattr(self, "_playout_fell_back", False)

    def _make_player(self, sink_name: str | None) -> StreamPlayer | PlayoutPlayer:
        """The player for ``sink_name``: the playout engine in ``measure``/``loop``
        (until a fallback), else the legacy StreamPlayer."""
        self._sink_name = sink_name
        if not self._playout_active:
            return self._new_player(sink_name)
        return self._new_playout_player(sink_name)

    def _playout_settings(self) -> PlayoutSettings:
        known = {f for f in PlayoutSettings.__dataclass_fields__ if f != "mode"}
        extra = {k: v for k, v in (self._args.playout or {}).items() if k in known}
        mode: Literal["measure", "loop"] = "loop" if self._args.playout_mode == "loop" else "measure"
        extra.setdefault("rate", os.environ.get("PLAYOUT_RATE", "").strip().lower() in ("1", "true", "yes"))
        return PlayoutSettings(mode=mode, **extra)

    def _new_playout_player(self, sink_name: str | None) -> PlayoutPlayer:
        buffer_time_us = max(1, int(self._args.pulse_latency_msec)) * 1000
        air: dict[str, Any] = {}
        if self._air_sensor is not None:
            with contextlib.suppress(RuntimeError):
                self._air_loop = asyncio.get_running_loop()
            air = {
                "air_tap": self._air_tap,
                "on_engine_event": self._air_engine_event,
                "air_feed": self._air_feed,
            }
        return PlayoutPlayer(
            sink_factory=playout_pulsesink_factory(
                device=sink_name,
                client_name=self._args.client_name,
                buffer_time_us=buffer_time_us,
            ),
            settings=self._playout_settings(),
            **air,
        )

    def _retire_player(self, player: Any) -> None:
        """Stop a replaced player.

        The legacy StreamPlayer is stopped here, as in 3.1.0-beta.5 (off-mode
        parity). PlayoutPlayer's stop can block (it joins its feeder, up to
        2 s, and sets its pipeline to NULL), so with a running loop it runs in
        a worker; without one (start-up, tests) here.
        """
        if not isinstance(player, PlayoutPlayer):
            player.stop()
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            player.stop()
            return

        def _stopped(done: asyncio.Future[Any]) -> None:
            if not done.cancelled() and done.exception() is not None:
                logger.warning("Stopping the replaced player failed: %s", done.exception())

        loop.run_in_executor(None, player.stop).add_done_callback(_stopped)

    def fall_back_to_legacy(self, reason: str) -> None:
        """Replace the playout engine with the legacy StreamPlayer for the rest of the process.

        Called once by the telemetry watcher when the engine reports the
        ``fallback`` state (no audio clock from the sink, a GStreamer error, a
        feeder failure). The sink, the volume and the mute are kept. The status
        keeps ``playout`` with ``state: "fallback"`` and the reason, so the
        operator sees why the engine is not running.
        """
        if self._playout_fell_back:
            return
        self._playout_fell_back = True
        logger.warning("Playout engine unavailable (%s); falling back to the legacy player", reason)
        previous = self._bridge_status.get("playout")
        playout = dict(previous) if isinstance(previous, dict) else {}
        playout.update(state="fallback", fallback_reason=reason)
        self._bridge_status["playout"] = playout
        sensor = self._air_sensor
        if sensor is not None:
            # R-6: unavailable/playout_fallback, and the parent stops sending (accepts = []).
            self.detach_air_sink()
            with contextlib.suppress(Exception):
                sensor.on_engine_event("fallback")
        old = self._player
        # An open in flight belongs to the engine: its output is closed when it finishes.
        self._forget_open()
        self._player = self._make_player(self._sink_name)
        self._audio_handler = self._player
        self._preopen_awaiting_stream = False
        self._cancel_preopen()
        self._schedule_preopen()
        if old is not None:
            self._retire_player(old)
        if self._scales_stream:
            self._apply_stream_volume()
        self._notify()

    def _new_player(self, sink_name: str | None) -> StreamPlayer:
        buffer_time_us = max(1, int(self._args.pulse_latency_msec)) * 1000
        return StreamPlayer(
            sink_factory=default_pulsesink_factory(
                device=sink_name,
                client_name=self._args.client_name,
                buffer_time_us=buffer_time_us,
                slave_method=self._args.slave_method,
                provide_clock=self._args.playout_diag,
            ),
            output_latency_ns=buffer_time_us * 1000 if self._args.compensate_output_latency else 0,
            max_in_place_shift_us=_MAX_IN_PLACE_SHIFT_US,
            # A rebuild's new output is opened like a stream start's: in a
            # worker, never on the loop.
            defer_rebuild_open=True,
        )

    def declared_lead_time_ms(self, value_ms: float) -> float:
        """The startup lead to declare to the server for a configured value.

        A compensated chunk only has to reach PulseAudio before the sink
        renders it: the sink's own lookahead ahead of its play time. Measured
        on PulseAudio 17 and pipewire-pulse null sinks at buffer 200/600/800 ms,
        a steady 60 ms lead played every chunk on time, so the configured lead
        stands until a stream start measures a sink lookahead that, with a
        margin, needs more. The minimum buffer is never changed.

        The output delay is not part of it: the server adds that on top
        (required_lead_time_ms "excludes output_delay_ms"). Nor is the time an
        output takes to open: that no longer holds the loop, and covering it
        would delay every start of the whole group.
        """
        value_ms = self._effective_lead_for(value_ms)
        lookahead = getattr(self, "_sink_lookahead_ms", None)
        if lookahead is None or not self._args.compensate_output_latency:
            return float(value_ms)
        return max(float(value_ms), lookahead + _LEAD_MARGIN_MS)

    def _effective_lead_for(self, configured_ms: float) -> float:
        """A configured lead raised, in ``measure``/``loop``, to cover the output buffer.

        The engine writes a chunk into a PulseAudio buffer of PULSE_LATENCY_MSEC
        behind an appsrc lead of LEAD_MS: a chunk that arrives later than both
        (plus a margin) ahead of its play time is partly dropped as overdue.
        """
        args = getattr(self, "_args", None)
        if getattr(args, "playout_mode", "off") not in PLAYOUT_MODES:
            return float(configured_ms)
        floor = float(getattr(args, "pulse_latency_msec", 0)) + _PLAYOUT_LEAD_MS + _PLAYOUT_LEAD_MARGIN_MS
        return max(float(configured_ms), floor)

    def _effective_lead_ms(self) -> float:
        """The configured start lead after the playout floor (before any sink lookahead)."""
        return self._effective_lead_for(getattr(self, "_required_lead_time_ms", 250.0))

    def _note_sink_lookahead(self, sink_ms: float) -> None:
        """Keep the largest sink lookahead seen this session (the lead only grows)."""
        if self._sink_lookahead_ms is None or sink_ms > self._sink_lookahead_ms:
            self._sink_lookahead_ms = float(sink_ms)

    def retarget_sink(self, sink_name: str | None) -> None:
        if self._player is None:
            return
        self._cancel_end_drain()
        # An open in flight belongs to the old sink: its output is closed when it finishes.
        self._preopen_awaiting_stream = False
        self._warned_zero_sink_latency = False
        self._forget_open()
        old = self._player
        if not isinstance(old, PlayoutPlayer):
            # Legacy player: stopped before the new one, exactly as before playout sync.
            old.stop()
        self._player = self._make_player(sink_name)
        self._audio_handler = self._player
        if isinstance(old, PlayoutPlayer):
            self._retire_player(old)
        if self._scales_stream:
            self._apply_stream_volume()

    # ── Stream volume (volume_controller: sendspin) ──────────────────────────

    @property
    def _scales_stream(self) -> bool:
        return self._args.volume_controller == "sendspin"

    def _apply_stream_volume(self) -> None:
        """Set the stream's gain on PulseAudio's cubic percent scale, never the sink's."""
        if self._player is None:
            return
        self._player.set_volume((self._volume / 100) ** 3, self._muted)

    def apply_bridge_volume(self, *, volume: int | None = None, muted: bool | None = None) -> None:
        """Apply a volume or mute change made on the bridge (its slider or API), not by MA.

        Under ``pa`` the parent already changed the sink and the controller
        reports it to Music Assistant: nothing to do here.  Under ``sendspin``
        the change is the stream's, so the daemon applies it and tells MA.
        """
        if not self._scales_stream:
            return
        if volume is not None:
            self._volume = volume
        if muted is not None:
            self._muted = muted
        self._apply_stream_volume()
        self._report_player_state()

    # ── Client creation ──────────────────────────────────────────────────────

    def _check_lead_budget(self, declared_lead_ms: float | None = None, *, delay_ms: float | None = None) -> None:
        """Warn when declared lead time plus static delay exceeds 1500 ms."""
        lead = (
            self.declared_lead_time_ms(getattr(self, "_required_lead_time_ms", 250.0))
            if declared_lead_ms is None
            else float(declared_lead_ms)
        )
        target_delay = getattr(self, "_target_delay_ms", None)
        if delay_ms is not None:
            delay = float(delay_ms)
        elif target_delay is not None:
            delay = float(target_delay)
        else:
            delay = float(getattr(self, "_static_delay_ms", 0.0))
        total = lead + delay
        if total <= _LEAD_BUDGET_WARN_MS:
            self._warned_lead_budget = False
            return
        if self._warned_lead_budget:
            return
        self._warned_lead_budget = True
        logger.warning(
            "Combined declared lead time (%.0f ms) + static delay (%.0f ms) = %.0f ms exceeds %.0f ms; "
            "playback start or sync may degrade",
            lead,
            delay,
            total,
            _LEAD_BUDGET_WARN_MS,
        )

    def _declared_lead_for_client(self) -> float:
        lead = self.declared_lead_time_ms(getattr(self, "_required_lead_time_ms", 250.0))
        status = getattr(self, "_bridge_status", None)
        if status is not None:
            status["declared_lead_time_ms"] = round(lead)
            status["effective_required_lead_time_ms"] = round(self._effective_lead_ms())
        self._check_lead_budget(lead)
        return lead

    def _create_client(self, static_delay_ms: float = 0.0):
        """Create client with bridge-specific DeviceInfo and register all listeners."""
        from aiosendspin.models.player import ClientHelloPlayerSupport

        from sendspin_bridge.services.infrastructure.call_kwargs import filter_supported_call_kwargs

        try:
            sw_ver = f"aiosendspin {_pkg_version('aiosendspin')}"
        except PackageNotFoundError:
            sw_ver = "aiosendspin"

        # Prefer the per-device BT-derived identity (read from BlueZ by the
        # parent at spawn time) so each bridged speaker shows up distinctly
        # in MA's player card. Fall back to the bridge-wide identity when
        # the BT props weren't resolvable (e.g. no Modalias for the vendor).
        # software_version always carries the bridge version so MA can
        # correlate behaviour across players regardless of the model surface.
        device_info = DeviceInfo(
            product_name=self._bt_product_name or f"Sendspin BT Bridge v{_BRIDGE_VERSION}",
            manufacturer=self._bt_manufacturer or socket.gethostname(),
            software_version=f"sendspin-bt-bridge {_BRIDGE_VERSION} ({sw_ver})",
        )

        client_roles = [Roles.PLAYER, Roles.METADATA, Roles.CONTROLLER, Roles.ARTWORK, Roles.COLOR]
        supported_formats = _declared_formats()

        from aiosendspin.client import SendspinClient as _AioSendspinClient

        artwork_state = ArtworkStatePayload(
            channels=[
                ArtworkChannel(
                    source=ArtworkSource.ALBUM,
                    format=PictureFormat.JPEG,
                    width=256,
                    height=256,
                )
            ]
        )

        # Use filter_supported_call_kwargs to handle aiosendspin version
        # differences in the constructor surface.
        client_kwargs = filter_supported_call_kwargs(
            _AioSendspinClient,
            {
                "identity": getattr(self, "_identity", None),
                "pairing_store": getattr(self, "_pairing_store", None),
                "pairing_support": self._pairing_support(),
                "client_name": self._args.client_name,
                "roles": client_roles,
                "device_info": device_info,
                "player_support": ClientHelloPlayerSupport(
                    supported_formats=supported_formats,  # type: ignore[arg-type]
                    buffer_capacity=32_000_000,
                ),
                "artwork_state": artwork_state,
                "output_delay_ms": static_delay_ms,
                "required_lead_time_ms": self._declared_lead_for_client(),
                "min_buffer_ms": getattr(self, "_min_buffer_ms", 250.0),
                "initial_volume": getattr(self, "_volume", 100),
                "initial_muted": getattr(self, "_muted", False),
                # Declared in client/state: volume, mute, set_output_delay and set_multichannel_group.
                "state_supported_commands": list(_PLAYER_COMMANDS),
                "client_supported_commands": [ClientLevelCommand.SET_NAME],
                "multichannel_group": self._multichannel_group_model(),
            },
        )

        client = self._own_server_client_class(_AioSendspinClient)(**client_kwargs)  # type: ignore[arg-type]
        if getattr(self, "_local_pairing_server", None) is not None and self._local_pairing_server.port:
            client._local_pairing_port = self._local_pairing_server.port

        client.add_group_update_listener(self._on_group_update)
        client.add_metadata_listener(self._on_metadata_update)
        client.add_controller_state_listener(self._on_controller_state)
        client.add_disconnect_listener(self._on_server_disconnect)
        client.add_server_command_listener(self._handle_server_command)
        if hasattr(client, "add_artwork_listener"):
            client.add_artwork_listener(self._on_artwork_frame)
        if hasattr(client, "add_color_listener"):
            client.add_color_listener(self._on_color_update)
        if hasattr(client, "add_multichannel_group_listener"):
            client.add_multichannel_group_listener(self._on_multichannel_group_update)
        if hasattr(client, "add_client_name_listener"):
            client.add_client_name_listener(self._on_client_name_update)
        if hasattr(client, "add_pairing_abort_listener"):
            client.add_pairing_abort_listener(self._on_pairing_abort)
        if hasattr(client, "add_output_delay_listener"):
            if self._delay_resync_handle is not None:
                self._delay_resync_handle.cancel()
                self._delay_resync_handle = None
            self._player_delay_ms = float(getattr(client, "output_delay_ms", static_delay_ms))
            self._target_delay_ms = self._player_delay_ms
            client.add_output_delay_listener(self._on_output_delay_change)

        # Register visualizer listener if available
        if hasattr(client, "add_visualizer_listener"):
            client.add_visualizer_listener(self._on_visualizer_frames)
        if hasattr(client, "add_audio_chunk_listener"):
            client.add_audio_chunk_listener(self._on_audio_chunk)
        if hasattr(client, "add_stream_start_listener"):
            client.add_stream_start_listener(self._on_stream_start)
        if hasattr(client, "add_stream_end_listener"):
            client.add_stream_end_listener(self._on_stream_end)
        if hasattr(client, "add_stream_clear_listener"):
            client.add_stream_clear_listener(self._on_stream_clear)

        return client

    @property
    def _server_gate(self) -> ServerGate:
        """The admission gate; a daemon built without one accepts every server."""
        gate = self.__dict__.get("_gate")
        if gate is None:
            gate = self.__dict__["_gate"] = ServerGate(None, on_refused=self._publish_refusals, logger=logger)
        return gate

    def _publish_refusals(self, recent: list[dict]) -> None:
        self._bridge_status["refused_servers"] = recent
        self._notify()

    def _own_server_client_class(self, base: type) -> type:
        """The aiosendspin client, with admission limited to the bridge's own server.

        aiosendspin 10 has no public admission hook: whether an incoming server
        takes the player is decided by ``_should_admit_connection``, and a loser
        is told off by ``_reject_connection``.  Both are the seams its own
        multi-server arbitration is built on, so the bridge overrides exactly
        those two.  A refused server gets ``client/goodbye`` with reason
        ``restart``: the server keeps retrying with its exponential backoff
        (capped at five minutes), so a refused server costs one short session
        every few minutes, and the bridge's own server comes back by itself
        once a wrong setting is fixed.  Every other goodbye ends the server's
        retry loop, after which it dials again only on an mDNS change, which
        a restarted bridge does not reliably produce (seen live).  If a
        future aiosendspin drops either method the check degrades to accepting
        every server, with a warning, rather than breaking connections.
        """
        gate = self._server_gate
        if not (hasattr(base, "_should_admit_connection") and hasattr(base, "_reject_connection")):
            logger.warning("aiosendspin has no admission seam: connecting to any Music Assistant server")
            return base

        from aiosendspin.models.types import GoodbyeReason

        class _OwnServerClient(base):  # type: ignore[misc, valid-type]
            def _should_admit_connection(self, incoming):
                if not gate.admits(incoming):
                    return False
                return super()._should_admit_connection(incoming)

            async def _reject_connection(self, connection):
                if gate.take_refused(connection):
                    await self._dismiss_connection(connection, GoodbyeReason.RESTART)
                    await connection.disconnect()
                    return
                await super()._reject_connection(connection)

        return _OwnServerClient

    # ── Connection lifecycle ─────────────────────────────────────────────────

    def _mark_server_connected(self, ws, url: str | None = None) -> None:
        """Publish bridge status only after the new server handshake succeeds.

        ``ws`` is the inbound socket (Music Assistant dialled us); ``url`` the
        server the daemon dialled itself.
        """
        if not self._bridge_status.get("server_connected"):
            self._bridge_status["server_connected_at"] = datetime.now(tz=UTC).isoformat()
        self._bridge_status["server_connected"] = True
        self._bridge_status["connected"] = True
        # Clear group state on new connection so stale IDs don't persist
        self._bridge_status["group_id"] = None
        self._bridge_status["group_name"] = None
        # Capture real MA server IP from the incoming request's peer address
        try:
            req = getattr(ws, "_req", None)
            if req is not None:
                peer = req.remote  # e.g. '192.168.10.10'
                # Rebuild URL using server_port from status (or default 8927)
                port = self._bridge_status.get("server_port", 8927)
                self._bridge_status["connected_server_url"] = f"{peer}:{port}"
        except Exception as _exc:
            logger.debug("Could not extract peer address: %s", _exc)
        if url:
            self._bridge_status["connected_server_url"] = url
        self._publish_connected_server(ws, url)
        self._notify()
        if bool(getattr(self._args, "require_pairing", False)) and self._bridge_status.get("pairing_state") != "paired":
            with contextlib.suppress(RuntimeError):
                asyncio.get_running_loop().create_task(self._refresh_pairing_state())

    def _publish_connected_server(self, ws, url: str | None) -> None:
        """Say which server the player is connected to, and whether it is the bridge's own."""
        info = getattr(self._client, "server_info", None)
        server_id = getattr(info, "server_id", None)
        host: str | None = None
        if url:
            with contextlib.suppress(ValueError):
                host = urlsplit(url).hostname
        else:
            host = getattr(getattr(ws, "_req", None), "remote", None)
        verdict = self._server_gate.verdict_for(server_id, host)
        if verdict.own and server_id:
            self._server_gate.trusted_ids.add(server_id)
        self._bridge_status["connected_server_name"] = getattr(info, "name", None) or None
        self._bridge_status["connected_server_id"] = server_id
        self._bridge_status["connected_server_host"] = normalize_host(host) or None
        self._bridge_status["connected_server_own"] = verdict.own

    async def _handle_disconnect(self) -> None:
        self._on_server_disconnect()

    async def _run_server_initiated(self) -> None:
        """Override upstream to add WebSocket heartbeat on the listener side.

        The upstream ``ClientListener`` creates ``web.WebSocketResponse()``
        without a ``heartbeat`` parameter.  When MA connects to the daemon,
        only MA's client-side heartbeat (30 s) keeps the connection alive.
        Proxies, firewalls, and Docker bridge networks may still drop the
        idle TCP connection because **no server-side pings** are sent.

        This override injects ``heartbeat=30`` so the daemon sends its own
        WebSocket pings — matching the behaviour of the MA server-side
        (``aiosendspin.server.connection``, line 179) and the client-side
        (``aiosendspin.client.client``, line 331).

        See: music-assistant/support#4598, trudenboy/sendspin-bt-bridge#120.

        sendspin 7.3.0 dropped the ``static_delay_ms`` parameter from this
        method; upstream now sets ``self._static_delay_ms`` from
        ``self._args``/``self._settings`` before calling here, so the
        override no longer needs the argument.  Mirror the upstream
        ``host=self._args.interface ...`` listener-bind addition (7.1.0)
        so the bridge honours the ``--interface`` daemon flag end-to-end.
        """
        from aiohttp import hdrs as _hdrs
        from aiohttp import web as _web
        from aiosendspin.client import ClientListener as _BaseListener

        _ws_logger = logging.getLogger("aiosendspin.client.listener")

        class _HeartbeatListener(_BaseListener):
            """ClientListener with server-side WebSocket heartbeat."""

            async def _handle_websocket(self, request: _web.Request) -> _web.WebSocketResponse:
                if _hdrs.ORIGIN in request.headers:
                    raise _web.HTTPForbidden
                ws = _web.WebSocketResponse(heartbeat=30)
                await ws.prepare(request)
                _ws_logger.debug("Incoming server connection from %s", request.remote)
                try:
                    await self._on_connection(ws)
                except Exception:
                    _ws_logger.exception(
                        "Unhandled exception in on_connection callback for %s",
                        request.remote,
                    )
                    if not ws.closed:
                        await ws.close(code=1011, message=b"Internal error")
                return ws

        logger.info(
            "Listening for server connections on port %d (mDNS: _sendspin._tcp.local.)",
            self._args.listen_port,
        )

        self._connection_lock = asyncio.Lock()

        interface = getattr(self._args, "interface", None)
        host = interface if interface is not None else "0.0.0.0"
        self._listener = _HeartbeatListener(
            client_id=self._identity.peer_id,
            on_connection=self._handle_server_connection,
            port=self._args.listen_port,
            client_name=self._args.client_name,
            host=host,
        )
        await self._listener.start()

        while True:
            await asyncio.sleep(3600)

    async def _handle_server_connection(self, ws) -> None:
        """Give an inbound socket to the persistent client's admission machinery."""
        logger.info("Server connected")
        client = self._client
        if client is None:
            raise RuntimeError("Sendspin client is not initialized")

        async def _publish_when_connected() -> None:
            while True:
                admitted = getattr(client, "_admitted_connection", None)
                transport = getattr(admitted, "_ws", None)
                raw_socket = getattr(transport, "_ws", transport)
                owns_socket = admitted is None or raw_socket is ws
                if getattr(client, "connected", False) and owns_socket:
                    self._mark_server_connected(ws)
                    return
                await asyncio.sleep(0.05)

        peer_host_var.set(getattr(getattr(ws, "_req", None), "remote", None))
        publisher = asyncio.create_task(_publish_when_connected())
        try:
            await client.attach_websocket(ws)
        except Exception:
            logger.exception("Error serving inbound server connection")
        finally:
            publisher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await publisher

    def _on_server_disconnect(self) -> None:
        """Clear connection + group state on disconnect."""
        already_disconnected = (
            not self._bridge_status.get("server_connected")
            and not self._bridge_status.get("connected")
            and self._bridge_status.get("group_id") is None
            and self._decoder is None
            and self._next_play_time_us is None
            and self._pending_play_time_us is None
            and not self._bridge_status.get("audio_streaming")
        )
        if already_disconnected:
            return
        self._cancel_end_drain()
        if self._player is not None:
            self._player.clear()
        self._decoder = None
        self._decoder_format = None
        self._next_play_time_us = None
        self._pending_play_time_us = None
        self._bridge_status["server_connected"] = False
        self._bridge_status["connected"] = False
        self._bridge_status["group_name"] = None
        self._bridge_status["group_id"] = None
        # A stale "foreign server" warning must not outlive the connection.
        for key in (
            "connected_server_name",
            "connected_server_id",
            "connected_server_host",
            "connected_server_own",
            "seek_max_ms",
            "track_color",
            "artwork_revision",
            "artwork_mime",
        ):
            self._bridge_status[key] = None
        clear_artwork(self._artwork_cache_dir, self._artwork_cache_key)
        self._notify()

    async def _connection_watchdog(self, delay: float = 30.0, poll_interval: float = 2.0) -> None:
        """Surface a clear error when the daemon cannot reach the Sendspin server.

        Runs as a background task alongside the daemon.  After *delay* seconds
        with ``server_connected`` still False, sets ``last_error`` with the
        target URL so the operator sees an actionable message in the UI.
        Clears the error automatically once the connection succeeds.
        """
        try:
            await asyncio.sleep(delay)
            if self._bridge_status.get("server_connected"):
                return
            url = self._bridge_status.get("server_url")
            if url:
                # Outbound mode: the daemon dials MA — the URL is known and
                # SENDSPIN_PORT mismatches are a real cause.
                self._bridge_status["last_error"] = (
                    f"Cannot connect to Sendspin server at {url}. "
                    "Check that SENDSPIN_PORT matches your Music Assistant Sendspin port."
                )
            else:
                # Inbound mode (SENDSPIN_SERVER=auto): the daemon listens and
                # waits for MA to dial in after discovering the mDNS advert.
                # No URL exists, so blame discovery, not a phantom endpoint.
                self._bridge_status["last_error"] = (
                    "Waiting for Music Assistant to connect — no inbound Sendspin "
                    "connection received. Check mDNS/multicast reachability between "
                    "this host and MA (VPN, firewall, or VLAN filtering blocks the "
                    "_sendspin._tcp advert)."
                )
            self._bridge_status["last_error_at"] = datetime.now(tz=UTC).isoformat()
            self._notify()
            # Keep watching — clear the error once connected
            while not self._bridge_status.get("server_connected"):
                await asyncio.sleep(poll_interval)
            self._bridge_status["last_error"] = None
            self._notify()
        except asyncio.CancelledError:
            return

    # ── Audio / stream events ────────────────────────────────────────────────

    def _handle_format_change(self, codec: str | None, sample_rate: int, bit_depth: int, channels: int) -> None:
        self._bridge_status["audio_format"] = f"{codec or 'PCM'} {sample_rate}Hz/{bit_depth}-bit/{channels}ch"
        self._bridge_status["audio_streaming"] = True  # actual audio data arrived
        self._bridge_status["reanchor_count"] = 0  # reset per-stream re-anchor counter
        self._bridge_status["reanchoring"] = False
        self._bridge_status["last_reanchor_at"] = None
        self._notify()

    def _on_stream_event(self, event: str) -> None:
        is_playing = event == "start"
        if self._bridge_status.get("playing") != is_playing:
            self._bridge_status["playing"] = is_playing
            self._bridge_status["state_changed_at"] = datetime.now(tz=UTC).isoformat()
            self._notify()
        if event == "stop":
            self._bridge_status["audio_streaming"] = False
            self._notify()
        elif event == "start" and self._bridge_status.get("audio_format"):
            # Re-anchor or track change: format_change won't fire again
            # if codec/rate/depth/channels are unchanged, but audio IS flowing.
            self._bridge_status["audio_streaming"] = True
            self._notify()

    # ── Server commands (volume / mute) ──────────────────────────────────────

    def _handle_server_command(self, payload: ServerCommandPayload) -> None:
        # Volume and mute are mirrored into the bridge status (the parent
        # surfaces them to the web UI), applied by ``_apply_sink_volume`` and
        # echoed to Music Assistant.  Where they land depends on the player's
        # ``volume_controller``: ``sendspin`` scales this daemon's own stream
        # and never touches the sink (a local output may be shared); ``pa``
        # sets the sink through ``PulseVolumeController.set_state``.
        if payload.player is None:
            return
        cmd = payload.player
        if cmd.command == PlayerCommand.VOLUME and cmd.volume is not None:
            prev_volume = getattr(self, "_volume", 100)
            prev_muted = getattr(self, "_muted", False)
            self._volume = max(0, min(100, cmd.volume))
            self._apply_volume_or_mute_command(prev_volume, prev_muted)
        elif cmd.command == PlayerCommand.MUTE and cmd.mute is not None:
            prev_volume = getattr(self, "_volume", 100)
            prev_muted = getattr(self, "_muted", False)
            self._muted = cmd.mute
            self._apply_volume_or_mute_command(prev_volume, prev_muted)
        elif cmd.command == PlayerCommand.SET_OUTPUT_DELAY and cmd.output_delay_ms is not None:
            # aiosendspin's SendspinClient._handle_server_command auto-applied
            # the new delay via self.set_output_delay_ms(value) before this
            # listener fires, and its output-delay listener has already
            # resynced the player (_on_output_delay_change). Here we only
            # mirror the value into bridge_status so the parent persists it
            # and the web UI repaints.
            client = getattr(self, "_client", None)
            applied = (
                int(client.output_delay_ms)
                if client is not None and hasattr(client, "output_delay_ms")
                else max(0, min(5000, int(cmd.output_delay_ms)))
            )
            # Numbering the server's delays tells the parent this one came from
            # Music Assistant (to keep and save); a delay the bridge sets goes
            # through set_static_delay_ms and never moves the count.
            self._server_delay_seq = getattr(self, "_server_delay_seq", 0) + 1
            delay_updates = {"static_delay_ms": applied, "static_delay_server_seq": self._server_delay_seq}
            if isinstance(self._bridge_status, StatusStore):
                self._bridge_status.patch(delay_updates)
            else:
                self._bridge_status.update(delay_updates)
            # IMPORTANT: also update the daemon-level cache. _handle_server_connection
            # rebuilds the aiosendspin client via _create_client(self._static_delay_ms)
            # on every server reconnect; without this the next reconnect would
            # snap the delay back to the previous value (the one we were spawned
            # with), undoing the MA-pushed change until the whole subprocess
            # restarts. This mirrors what the local IPC path in daemon_process.py
            # already does for parent-driven set_static_delay_ms commands.
            self._static_delay_ms = float(applied)
            self._notify()

    def _on_output_delay_change(self, delay_ms: float) -> None:
        """Re-time the queued audio once the output delay stops changing.

        aiosendspin calls this for every change, whether Music Assistant sent
        set_output_delay or the bridge set it (set_static_delay_ms). Only later
        chunks get the new play time from ``compute_play_time``; the queued ones
        keep the old one, and GStreamer would absorb a step under 40 ms as
        jitter. The player applies the shift on its running output (or, for a
        very large one, rebuilds it); either way a burst of changes (a slider
        being dragged) is applied once, after a short quiet period.
        """
        self._target_delay_ms = delay_ms
        self._check_lead_budget(delay_ms=delay_ms)
        if self._delay_resync_handle is not None:
            self._delay_resync_handle.cancel()
            self._delay_resync_handle = None
        if self._player_delay_ms is None or delay_ms == self._player_delay_ms:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            self._apply_output_delay()
            return
        self._delay_resync_handle = loop.call_later(_DELAY_RESYNC_QUIET_S, self._apply_output_delay)

    def _queued_delay_correction_us(self) -> int:
        """What keeps a new chunk on the queued audio's timeline until the resync.

        ``compute_play_time`` already uses the new delay; the queue still has
        the old one. A larger delay plays earlier (play time = client time -
        delay), so the chunk moves later by the difference.
        """
        if self._player_delay_ms is None or self._target_delay_ms is None:
            return 0
        return round((self._target_delay_ms - self._player_delay_ms) * 1000)

    def _apply_output_delay(self) -> None:
        self._delay_resync_handle = None
        old_ms, new_ms = self._player_delay_ms, self._target_delay_ms
        if old_ms is None or new_ms is None or old_ms == new_ms:
            return
        shift_us = round((old_ms - new_ms) * 1000)
        self._player_delay_ms = new_ms
        if self._pending_play_time_us is not None:
            self._pending_play_time_us += shift_us
        if self._next_play_time_us is not None:
            self._next_play_time_us += shift_us
        if self._opening_chunks:
            # Waiting for an output being opened: move them like queued audio.
            self._opening_chunks = deque(
                ((t + shift_us, p, f) for t, p, f in self._opening_chunks), maxlen=_MAX_OPENING_CHUNKS
            )
        result: InPlaceShift | bool = False
        was_opening = self._opening is not None
        if self._player is not None:
            try:
                result = self._player.resync(shift_us)
            except Exception:
                logger.exception("Player resync after an output delay change failed")
                return
            reopen = getattr(self._player, "awaiting_reopen", None)
            if result is True and isinstance(reopen, PcmFormat):
                # The rebuild closed the output: open the new one off the loop
                # (its kept audio, and what arrives meanwhile, wait for it).
                self._output_state(reopen)
        if was_opening:
            outcome = "waiting audio shifted (output still opening)"
        elif isinstance(result, InPlaceShift):
            verb = "inserted" if result.shift_us > 0 else "dropped"
            outcome = f"shifted in place ({verb} {abs(result.shift_us) / 1000:g} ms)"
        elif not result:
            outcome = "applies to the next stream"
        elif isinstance(self._player, PlayoutPlayer):
            # The engine re-places the queued audio exactly; its output is never rebuilt.
            outcome = "player resynchronised (placed exactly, output kept)"
        else:
            outcome = "player resynchronised (output rebuilt)"
        logger.info("Output delay changed %g→%g ms; %s", old_ms, new_ms, outcome)

    # ── MA group updates ─────────────────────────────────────────────────────

    def _on_group_update(self, payload: GroupUpdatePayload) -> None:
        self._bridge_status["group_name"] = payload.group_name or None
        self._bridge_status["group_id"] = payload.group_id
        logger.info(
            "Group update: id=%r name=%r state=%s",
            payload.group_id,
            payload.group_name,
            payload.playback_state,
        )
        self._notify()

    # ── Track metadata ───────────────────────────────────────────────────────

    def _on_metadata_update(self, payload: ServerStatePayload | None) -> None:
        """Callback receives ServerStatePayload; track info is in payload.metadata."""
        metadata = getattr(payload, "metadata", None)
        if metadata is None:
            return
        changed = False
        if not isinstance(metadata.title, UndefinedField):
            prev_title = self._bridge_status.get("current_track")
            self._bridge_status["current_track"] = metadata.title
            if metadata.title is None:
                self._bridge_status["track_progress_ms"] = None
                self._bridge_status["track_duration_ms"] = None
                self._bridge_status["track_progress_updated_at"] = None
                self._bridge_status["playback_speed"] = None
                self._bridge_status["artwork_revision"] = None
                self._bridge_status["artwork_mime"] = None
                self._bridge_status["artwork_url"] = None
                self._bridge_status["track_color"] = None
                cache_dir = getattr(self, "_artwork_cache_dir", None)
                cache_key = getattr(self, "_artwork_cache_key", None)
                if cache_dir is not None and cache_key is not None:
                    clear_artwork(cache_dir, cache_key)
            elif metadata.title != prev_title:
                # Gapless / track transition: clear stale artwork and track color until
                # fresh artwork@v1 / color@v1 or explicit artwork_url arrives for the new item.
                self._bridge_status["artwork_revision"] = None
                self._bridge_status["artwork_mime"] = None
                self._bridge_status["artwork_url"] = None
                self._bridge_status["track_color"] = None
                cache_dir = getattr(self, "_artwork_cache_dir", None)
                cache_key = getattr(self, "_artwork_cache_key", None)
                if cache_dir is not None and cache_key is not None:
                    clear_artwork(cache_dir, cache_key)
            changed = True
        if not isinstance(metadata.artist, UndefinedField):
            self._bridge_status["current_artist"] = metadata.artist
            changed = True
        if not isinstance(getattr(metadata, "album", UndefinedField()), UndefinedField):
            self._bridge_status["current_album"] = metadata.album
            changed = True
        if not isinstance(getattr(metadata, "album_artist", UndefinedField()), UndefinedField):
            self._bridge_status["current_album_artist"] = metadata.album_artist
            changed = True
        if not isinstance(getattr(metadata, "artwork_url", UndefinedField()), UndefinedField):
            self._bridge_status["artwork_url"] = metadata.artwork_url
            changed = True
        if not isinstance(getattr(metadata, "year", UndefinedField()), UndefinedField):
            self._bridge_status["track_year"] = metadata.year
            changed = True
        if not isinstance(getattr(metadata, "track", UndefinedField()), UndefinedField):
            self._bridge_status["track_number"] = metadata.track
            changed = True
        if not getattr(self, "_controller_owns_queue_state", False):
            if not isinstance(getattr(metadata, "shuffle", UndefinedField()), UndefinedField):
                self._bridge_status["shuffle"] = bool(metadata.shuffle) if metadata.shuffle is not None else None
                changed = True
            repeat_val = getattr(metadata, "repeat", UndefinedField())
            if not isinstance(repeat_val, UndefinedField):
                self._bridge_status["repeat_mode"] = (
                    repeat_val.value
                    if hasattr(repeat_val, "value")
                    else str(repeat_val)
                    if repeat_val is not None
                    else None
                )
                changed = True
        progress = getattr(metadata, "progress", None)
        if progress is not None:
            tp = getattr(progress, "track_progress", None)
            td = getattr(progress, "track_duration", None)
            ps = getattr(progress, "playback_speed", None)
            if tp is not None:
                self._bridge_status["track_progress_ms"] = int(tp)
                self._bridge_status["track_progress_updated_at"] = time.time()
                changed = True
            if td is not None:
                self._bridge_status["track_duration_ms"] = int(td)
                changed = True
            if ps is not None:
                self._bridge_status["playback_speed"] = int(ps)
                if "track_progress_updated_at" not in self._bridge_status or tp is None:
                    self._bridge_status["track_progress_updated_at"] = time.time()
                changed = True
        if changed:
            self._notify()

    # ── Controller state ─────────────────────────────────────────────────────

    def _on_controller_state(self, payload: ServerStatePayload | None) -> None:
        """Callback receives ServerStatePayload; controller info is in payload.controller."""
        controller = getattr(payload, "controller", None)
        if controller is None:
            return
        changed = False
        supported = getattr(controller, "supported_commands", None)
        if supported is not None:
            self._bridge_status["supported_commands"] = [
                cmd.value if hasattr(cmd, "value") else str(cmd) for cmd in supported
            ]
            changed = True
        vol = getattr(controller, "volume", None)
        if vol is not None:
            self._bridge_status["group_volume"] = int(vol)
            changed = True
        muted = getattr(controller, "muted", None)
        if muted is not None:
            self._bridge_status["group_muted"] = bool(muted)
            changed = True
        shuffle_val = getattr(controller, "shuffle", UndefinedField())
        if not isinstance(shuffle_val, UndefinedField) and shuffle_val is not None:
            self._controller_owns_queue_state = True
            self._bridge_status["shuffle"] = bool(shuffle_val)
            changed = True
        repeat_val = getattr(controller, "repeat", UndefinedField())
        if not isinstance(repeat_val, UndefinedField) and repeat_val is not None:
            self._controller_owns_queue_state = True
            self._bridge_status["repeat_mode"] = repeat_val.value if hasattr(repeat_val, "value") else str(repeat_val)
            changed = True
        seek_max = getattr(controller, "seek_max_ms", UndefinedField())
        if not isinstance(seek_max, UndefinedField):
            self._bridge_status["seek_max_ms"] = int(seek_max) if seek_max is not None else None
            changed = True
        if changed:
            self._notify()

    # ── Native Artwork, Color, Multichannel & Client Name ────────────────────

    def _on_artwork_frame(self, channel: int, data: bytes) -> None:
        """Persist the latest native Sendspin binary artwork frame (channel 0) to cache."""
        if channel != 0:
            return
        cache_dir = getattr(self, "_artwork_cache_dir", None) or default_artwork_cache_dir()
        cache_key = getattr(self, "_artwork_cache_key", None) or self._args.client_id
        if not data:
            clear_artwork(cache_dir, cache_key)
            if (
                self._bridge_status.get("artwork_revision") is not None
                or self._bridge_status.get("artwork_mime") is not None
                or self._bridge_status.get("artwork_url") is not None
            ):
                self._bridge_status["artwork_revision"] = None
                self._bridge_status["artwork_mime"] = None
                self._bridge_status["artwork_url"] = None
                self._notify()
            return
        stored = write_artwork(cache_dir, cache_key, data)
        if stored is None:
            return
        rev, mime = stored
        if rev != self._bridge_status.get("artwork_revision") or mime != self._bridge_status.get("artwork_mime"):
            self._bridge_status["artwork_revision"] = rev
            self._bridge_status["artwork_mime"] = mime
            self._notify()

    def _on_color_update(self, payload: ServerStatePayload | None) -> None:
        """Store track accent color palette from ``color@v1`` as CSS hex values."""
        color = getattr(payload, "color", None)
        if color is None:
            if self._bridge_status.get("track_color") is not None:
                self._bridge_status["track_color"] = None
                self._notify()
            return
        fields = ("background_dark", "background_light", "primary", "accent", "on_dark", "on_light")
        palette: dict[str, str] = {}
        for name in fields:
            rgb = getattr(color, name, None)
            if isinstance(rgb, list | tuple) and len(rgb) == 3:
                palette[name] = f"#{int(rgb[0]):02x}{int(rgb[1]):02x}{int(rgb[2]):02x}"
        next_val = palette or None
        if next_val != self._bridge_status.get("track_color"):
            self._bridge_status["track_color"] = next_val
            self._notify()

    def _load_initial_multichannel_group(self) -> dict | None:
        raw = getattr(self._args, "multichannel_group", None)
        if isinstance(raw, dict) and raw.get("id"):
            return {
                "id": str(raw["id"]),
                "name": raw.get("name"),
                "channels": [str(ch) for ch in (raw.get("channels") or [])],
            }
        path_str = getattr(self._args, "multichannel_group_path", None)
        if not path_str:
            return None
        try:
            from pathlib import Path

            path = Path(path_str)
            if not path.exists():
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id"):
                return {
                    "id": str(data["id"]),
                    "name": data.get("name"),
                    "channels": [str(ch) for ch in (data.get("channels") or [])],
                }
        except Exception as exc:
            logger.debug("Ignoring unreadable multichannel group file %s: %s", path_str, exc)
        return None

    def _save_multichannel_group(self, value: dict | None) -> None:
        path_str = getattr(self._args, "multichannel_group_path", None)
        if not path_str:
            return
        try:
            from pathlib import Path

            path = Path(path_str)
            if value is None:
                if path.exists():
                    path.unlink()
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.tmp")
            tmp.write_text(json.dumps(value), encoding="utf-8")
            tmp.replace(path)
        except Exception as exc:
            logger.warning("Could not persist multichannel group %s: %s", path_str, exc)

    def _multichannel_group_model(self):
        data = getattr(self, "_multichannel_group", None)
        if not isinstance(data, dict) or not data.get("id"):
            return None
        try:
            from aiosendspin.models.player import MultichannelGroup, MultichannelSpeaker

            speakers = [MultichannelSpeaker(channel=str(ch)) for ch in (data.get("channels") or [])]
            return MultichannelGroup(id=str(data["id"]), name=data.get("name"), speakers=speakers)
        except Exception:
            return None

    def _on_multichannel_group_update(self, group: Any) -> None:
        """Store multichannel speaker assignment reported by ``player@v1``."""
        if group is None:
            self._multichannel_group = None
            self._save_multichannel_group(None)
            if self._bridge_status.get("multichannel_group") is not None:
                self._bridge_status["multichannel_group"] = None
                self._notify()
            return
        speakers = getattr(group, "speakers", None) or []
        channels = [
            ch.value if hasattr(ch, "value") else str(ch)
            for s in speakers
            for ch in [getattr(s, "channel", None)]
            if ch is not None
        ]
        next_val = {
            "id": str(getattr(group, "id", "") or ""),
            "name": getattr(group, "name", None),
            "channels": channels,
        }
        self._multichannel_group = next_val
        self._save_multichannel_group(next_val)
        if next_val != self._bridge_status.get("multichannel_group"):
            self._bridge_status["multichannel_group"] = next_val
            self._notify()

    def _on_client_name_update(self, name: str) -> None:
        """Record server-assigned client name from ``ClientLevelCommand.SET_NAME``."""
        cleaned = str(name or "").strip() or None
        if cleaned != self._bridge_status.get("server_client_name"):
            self._bridge_status["server_client_name"] = cleaned
            logger.info("Sendspin server updated client name to %r", cleaned)
            self._notify()

    # ── Visualizer (loudness / spectrum) ─────────────────────────────────────

    def _on_visualizer_frames(self, frames) -> None:
        """Handle visualizer frames (loudness, f_peak, spectrum).

        Visualizer data is stored in status but does NOT trigger a status
        notification — it arrives many times per second and would cause
        constant SSE re-renders that close modals/popups in the web UI.
        """
        if not frames:
            return
        latest = frames[-1]
        viz: dict = {}
        if latest.loudness is not None:
            viz["loudness"] = latest.loudness
        if latest.f_peak is not None:
            viz["f_peak"] = latest.f_peak
        if latest.spectrum is not None:
            viz["spectrum"] = latest.spectrum
        if viz:
            self._bridge_status["visualizer"] = viz

    def _apply_volume_or_mute_command(self, prev_volume: int, prev_muted: bool) -> None:
        """Apply volume/mute from server command and confirm sink state before echoing client/state."""
        if getattr(self, "_scales_stream", False):
            self._bridge_status["volume"] = self._volume
            self._bridge_status["muted"] = self._muted
            self._notify()
            self._apply_stream_volume()
            self._report_player_state()
            return
        controller = getattr(self, "_volume_controller", None)
        if controller is None:
            self._bridge_status["volume"] = self._volume
            self._bridge_status["muted"] = self._muted
            self._notify()
            self._report_player_state()
            return
        seq = getattr(self, "_sink_write_seq", 0) + 1
        self._sink_write_seq = seq
        target_volume, target_muted = self._volume, self._muted
        asyncio.get_running_loop().create_task(
            self._apply_pa_state_and_report(seq, prev_volume, prev_muted, target_volume, target_muted)
        )

    async def _apply_pa_state_and_report(
        self,
        seq: int,
        prev_volume: int,
        prev_muted: bool,
        target_volume: int,
        target_muted: bool,
    ) -> None:
        controller = getattr(self, "_volume_controller", None)
        if controller is None:
            return
        try:
            await controller.set_state(target_volume, muted=target_muted)
        except Exception as exc:
            logger.warning("sink volume/mute apply failed: %s", exc)
            if seq == self._sink_write_seq:
                self._volume = prev_volume
                self._muted = prev_muted
                self._bridge_status["volume"] = prev_volume
                self._bridge_status["muted"] = prev_muted
                self._notify()
                self._report_player_state()
            return
        if seq == self._sink_write_seq:
            self._bridge_status["volume"] = target_volume
            self._bridge_status["muted"] = target_muted
            self._notify()
            self._report_player_state()

    def _apply_sink_volume(self) -> None:
        if self._scales_stream:
            self._apply_stream_volume()
            return
        controller = getattr(self, "_volume_controller", None)
        if controller is None:
            return
        task = asyncio.get_running_loop().create_task(controller.set_state(self._volume, muted=self._muted))

        def _done(done: asyncio.Task) -> None:
            if done.cancelled():
                return
            exc = done.exception()
            if exc is not None:
                logger.warning("sink volume apply failed: %s", exc)

        task.add_done_callback(_done)

    def _report_player_state(self) -> None:
        """Echo volume and mute back in client/state.

        The spec requires a state update whenever a player field changes,
        including through server/command, and aiosendspin does not send one
        on its own. Without it Music Assistant refreshes from the stale value
        and snaps its slider back after Pause/Stop (#464).
        """
        client = self._client
        if client is None or not getattr(client, "connected", False):
            logger.debug("player state report skipped: client not connected")
            return
        available = getattr(self, "_available", True)
        logger.debug("player state report: available=%s, volume %s, muted %s", available, self._volume, self._muted)
        task = asyncio.get_running_loop().create_task(
            client.send_player_state(available=available, volume=self._volume, muted=self._muted)
        )

        def _done(done: asyncio.Task) -> None:
            if done.cancelled():
                return
            exc = done.exception()
            if exc is not None:
                logger.warning("player state report failed: %s", exc)

        task.add_done_callback(_done)

    def _on_stream_start(self, message) -> None:
        payload = getattr(message, "payload", message)
        player_cfg = getattr(payload, "player", None)
        if player_cfg is None:
            player_cfg = getattr(message, "player", None)
        if player_cfg is None:
            # aiosendspin 13+ invokes stream_start listeners with player=None for
            # non-player roles (e.g. artwork@v1 / visualizer@v1) while idle.
            # Marking playing=True without a player stream leaves audio_streaming=False
            # and triggers false zombie-playback restarts and skipped MA reconnects.
            logger.debug("Ignoring stream/start without player payload")
            return
        codec = getattr(player_cfg, "codec", None)
        codec_name = str(getattr(codec, "value", codec or "PCM"))
        sample_rate = int(getattr(player_cfg, "sample_rate", 48000))
        bit_depth = int(getattr(player_cfg, "bit_depth", 16))
        channels = int(getattr(player_cfg, "channels", 2))
        header = getattr(player_cfg, "codec_header", None)
        began = _monotonic()
        self._cancel_preopen()
        self._cancel_warm_hold()
        self._cancel_end_drain()
        self._reset_decoder(codec_name, sample_rate, bit_depth, channels, header)
        self._handle_format_change(codec_name, sample_rate, bit_depth, channels)
        if self._player is not None:
            fmt = PcmFormat(sample_rate=sample_rate, channels=channels, bit_depth=bit_depth)
            state = self._output_state(fmt, from_start=True)
            if state == "opening":
                # An output already being opened serves this stream too.
                self._opening_discard = False
                self._opening_from_start = True
            elif state == "ready":
                self._first_arrival_lead_us = None
                from_preopen = self._preopen_awaiting_stream
                self._preopen_awaiting_stream = False
                generation = self._player.stream_generation
                self._player.start(fmt)
                # A start that keeps a running output from an earlier stream has no new
                # start to describe, but the first stream on a pre-opened output does.
                if self._player.stream_generation != generation or from_preopen:
                    self._start_cost = {"output_open_ms": (_monotonic() - began) * 1000.0}
                    self._schedule_start_timing_line()
        # What this start held the loop for (chunks sent meanwhile wait unread).
        self._loop_block_ms = (_monotonic() - began) * 1000.0
        self._on_stream_event("start")

    def _output_state(self, fmt: PcmFormat, *, from_start: bool = False, from_preopen: bool = False) -> str:
        """Where audio for ``fmt`` goes now: ``ready`` (the player, opening its
        output on the loop if it must: no loop to come back to), ``opening``
        (wait for the output being opened in a worker thread, starting that
        open if needed) or ``unavailable`` (a failed open is backing off)."""
        player = self._player
        if self._opening is not None:
            return "opening"
        if player is None or player.needs_output() is not True:
            return "ready"
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return "ready"
        if _monotonic() < self._open_retry_at:
            return "unavailable"
        self._opening_chunks.clear()
        self._opening_discard = False
        self._opening_from_start = from_start
        self._opening_from_preopen = from_preopen
        self._opening_set_format = not from_preopen
        self._opening_began = _monotonic()
        self._first_arrival_lead_us = None
        opening = asyncio.ensure_future(loop.run_in_executor(None, player.prepare_output, fmt))
        self._opening = opening
        self._opening_watchdog = loop.call_later(_OPEN_TIMEOUT_S, self._abandon_open, opening)
        opening.add_done_callback(lambda done: self._on_output_opened(done, player, fmt))
        return "opening"

    # -- pre-open (#555) ----------------------------------------------------------------

    def _schedule_preopen(self) -> None:
        """Open the output soon after the daemon starts, before any stream asks for it."""
        if not self._playout_active or self._player is None or self._sink_name is None:
            return
        if getattr(self._args, "idle_mode", "default") in ("power_save", "auto_disconnect"):
            return
        if getattr(self, "_preopen_handle", None) is not None or self._preopen_expiry is not None:
            return
        with contextlib.suppress(RuntimeError):
            loop = asyncio.get_running_loop()
            self._preopen_handle = loop.call_later(_PREOPEN_DELAY_S, self._preopen_output)

    def _preopen_output(self) -> None:
        """Start the open without a stream; the first start(format) applies the real format."""
        self._preopen_handle = None
        player = self._player
        if player is None or not self._playout_active or self._player is not player:
            return
        status = self._bridge_status
        if status.get("bt_standby") or status.get("playing") or self._opening is not None:
            return
        if not isinstance(player, PlayoutPlayer) or player.needs_output() is not True:
            return
        # The format is not applied for a pre-open (prepare_output ignores it): any placeholder works.
        placeholder = PcmFormat(sample_rate=48000, channels=2, bit_depth=16)
        if self._output_state(placeholder, from_preopen=True) != "opening":
            return
        with contextlib.suppress(RuntimeError):
            loop = asyncio.get_running_loop()
            self._preopen_expiry = loop.call_later(_PREOPEN_HOLD_S, self._expire_preopen)

    def _expire_preopen(self) -> None:
        """No stream came while the output was held: close it so the speaker can idle out."""
        self._preopen_expiry = None
        self._preopen_awaiting_stream = False
        player = self._player
        if player is None or not self._playout_active or not isinstance(player, PlayoutPlayer):
            return
        if self._bridge_status.get("playing") or player.needs_output() is True:
            return
        logger.info("playout output closed after the pre-open hold: no stream arrived")
        player.stop("pre-open hold expired")

    def _cancel_preopen(self) -> None:
        """A stream started (or the player changed): the hold no longer applies."""
        if self._preopen_handle is not None:
            self._preopen_handle.cancel()
            self._preopen_handle = None
        if self._preopen_expiry is not None:
            self._preopen_expiry.cancel()
            self._preopen_expiry = None

    def _forget_open(self) -> None:
        """Stop waiting for the open in flight; its output is closed when it finishes."""
        if self._opening_watchdog is not None:
            self._opening_watchdog.cancel()
            self._opening_watchdog = None
        self._opening = None
        self._opening_chunks.clear()

    def _abandon_open(self, opening: asyncio.Future[Any]) -> None:
        if self._opening is not opening:
            return
        self._opening_watchdog = None
        if not self._warned_hung_open:
            self._warned_hung_open = True
            logger.warning(
                "The audio output did not open within %.0f s; giving up on it, the next audio opens it anew",
                _OPEN_TIMEOUT_S,
            )
        if self._player is not None and hasattr(self._player, "forget_reopen"):
            self._player.forget_reopen()
        self._forget_open()

    def _on_output_opened(
        self, done: asyncio.Future[Any], player: StreamPlayer | PlayoutPlayer, fmt: PcmFormat
    ) -> None:
        """Adopt the output opened off the loop and hand it the chunks that waited."""
        current = self._opening is done
        chunks: list[tuple[int, bytes, PcmFormat]] = []
        if current:
            chunks = list(self._opening_chunks)
            self._forget_open()
        if done.cancelled():
            return
        exc = done.exception()
        if exc is not None:
            if current:
                self._open_failures += 1
                backoff = min(_OPEN_RETRY_MIN_S * 2 ** (self._open_failures - 1), _OPEN_RETRY_MAX_S)
                self._open_retry_at = _monotonic() + backoff
                logger.warning("Opening the audio output failed: %s; retrying in %.1f s", exc, backoff)
                # Audio a rebuild kept for this output would be stale by the next one.
                if hasattr(player, "forget_reopen"):
                    player.forget_reopen()
            return
        output = done.result()
        if not current or player is not self._player or self._opening_discard:
            player.discard_output(output)
            return
        self._open_failures = 0
        self._open_retry_at = 0.0
        opened_ms = (_monotonic() - self._opening_began) * 1000.0
        preopened = self._opening_from_preopen
        stream_attached = self._opening_from_start or bool(chunks)
        if isinstance(player, PlayoutPlayer):
            player.adopt_output(output, fmt, set_format=self._opening_set_format)
        else:
            player.adopt_output(output, fmt)
        if preopened and not stream_attached:
            # Not this start's cost: the stream will find an open output (no open, no drop).
            # Do not schedule a Stream start timing line while no stream has started.
            self._preopen_awaiting_stream = True
            logger.info("playout output pre-opened in %.0f ms (no stream yet)", opened_ms)
            return
        self._preopen_awaiting_stream = False
        if preopened:
            logger.info(
                "playout output pre-opened in %.0f ms (stream arrived during open, %d waiting chunk(s))",
                opened_ms,
                len(chunks),
            )
        self._start_cost = {"output_open_ms": opened_ms}
        if self._opening_from_start and self._start_cost is not None:
            self._start_cost["loop_block_ms"] = self._loop_block_ms
        self._schedule_start_timing_line()
        try:
            for play_time_us, payload, chunk_fmt in chunks:
                player.start(chunk_fmt)
                player.submit(play_time_us, payload)
        except Exception:
            logger.exception("Handing the waiting audio to the new output failed")

    def _prune_waiting(self, now_us: int) -> None:
        """Drop waiting chunks that end before now: the player would drop them anyway."""
        chunks = self._opening_chunks
        while chunks:
            play_time_us, payload, fmt = chunks[0]
            frame_bytes = fmt.frame_bytes()
            frames = len(payload) // frame_bytes if frame_bytes else 0
            if play_time_us + frames * 1_000_000 // fmt.sample_rate > now_us:
                break
            chunks.popleft()

    async def _warm_decoder_later(self) -> None:
        await asyncio.sleep(_DECODER_WARMUP_DELAY_S)
        await asyncio.to_thread(_warm_decoder_library)

    def _reset_decoder(
        self,
        codec_name: str,
        sample_rate: int,
        bit_depth: int,
        channels: int,
        codec_header: object,
    ) -> None:
        from aiosendspin.audio.codecs import create_decoder

        header = codec_header
        if isinstance(header, str):
            import base64

            try:
                header = base64.b64decode(header)
            except Exception:
                header = None
        codec = str(codec_name or "pcm").split(".")[-1].lower()
        header_bytes = bytes(header) if isinstance(header, (bytes, bytearray)) else None
        signature = (codec, sample_rate, bit_depth, channels, header_bytes)
        if signature == self._decoder_format:
            return
        self._decoder_format = signature
        self._decoder = None
        if codec == "pcm":
            return
        try:
            self._decoder = create_decoder(
                codec,
                sample_rate=sample_rate,
                bit_depth=bit_depth,
                channels=channels,
                codec_header=header_bytes,
            )
        except Exception as exc:
            logger.error("Cannot decode %s: %s", codec, exc)
            self._decoder = None

    def _on_audio_chunk(
        self, server_timestamp_us: int, payload: bytes, audio_format, send_ahead_us: int | None = None
    ) -> None:
        if self._player is None:
            return
        pcm = getattr(audio_format, "pcm_format", audio_format)
        fmt = PcmFormat(
            sample_rate=int(getattr(pcm, "sample_rate", 48000)),
            channels=int(getattr(pcm, "channels", 2)),
            bit_depth=int(getattr(pcm, "bit_depth", 16)),
        )
        codec = getattr(audio_format, "codec", None)
        codec_name = str(getattr(codec, "value", codec or "pcm")).lower()
        header = getattr(audio_format, "codec_header", None)
        self._reset_decoder(codec_name, fmt.sample_rate, fmt.bit_depth, fmt.channels, header)
        client = self._client
        play_time_us = (
            client.compute_play_time(server_timestamp_us)
            if client is not None and hasattr(client, "compute_play_time")
            else server_timestamp_us
        )
        play_time_us += self._queued_delay_correction_us()
        if codec_name != "pcm":
            if self._decoder is None:
                return
            if self._pending_play_time_us is None:
                self._pending_play_time_us = play_time_us
            try:
                payload = self._decoder.decode(payload)
            except Exception:
                logger.exception("audio decode failed")
                return
            if not payload:
                return
            play_time_us = self._pending_play_time_us
            self._pending_play_time_us = None
        else:
            self._pending_play_time_us = None
        state = self._output_state(fmt)
        if state == "opening":
            now_us = self._player.now_us()
            if self._first_arrival_lead_us is None:
                self._first_arrival_lead_us = play_time_us - now_us
            if self._args.compensate_output_latency:
                self._prune_waiting(now_us)
            self._opening_chunks.append((play_time_us, payload, fmt))
        elif state == "unavailable":
            pass  # a failed open is backing off: nothing can play this
        else:
            self._player.start(fmt)
            self._player.submit(play_time_us, payload)
        frame_bytes = fmt.frame_bytes()
        duration_us = (len(payload) // frame_bytes) * 1_000_000 // fmt.sample_rate if frame_bytes else 0
        self._next_play_time_us = play_time_us + duration_us

    @staticmethod
    def _roles_include_player(roles: object) -> bool:
        """Does a stream/end or stream/clear role list address the player role (None = all)?"""
        if roles is None:
            return True
        if isinstance(roles, (list, tuple, set, frozenset)):
            return any(str(getattr(role, "value", role)).split("@")[0] == "player" for role in roles)
        return True

    def _on_stream_clear(self, message: object = None) -> None:
        """``stream/clear``: drop all buffered audio, or only what plays from ``from_timestamp``.

        A partial clear (MA seek/skip and Live DSP re-render) keeps the audio before the cut so
        playback continues without a gap; the audio received after it is trimmed where it overlaps.
        """
        payload = getattr(message, "payload", message)
        roles = getattr(payload, "roles", payload if isinstance(payload, (list, tuple, set, frozenset)) else None)
        if not self._roles_include_player(roles):
            return
        from_ts = getattr(payload, "from_timestamp", None)
        from_play_us: int | None = None
        if isinstance(from_ts, int) and not isinstance(from_ts, bool):
            client = self._client
            if client is not None and hasattr(client, "compute_play_time"):
                from_play_us = int(client.compute_play_time(from_ts)) + self._queued_delay_correction_us()
            else:
                from_play_us = from_ts + self._queued_delay_correction_us()
        self._decoder = None
        self._decoder_format = None
        self._pending_play_time_us = None
        if from_play_us is None:
            self._cancel_end_drain()
            self._next_play_time_us = None
            self._opening_chunks.clear()
        else:
            kept = [item for item in self._opening_chunks if item[0] < from_play_us]
            self._opening_chunks.clear()
            self._opening_chunks.extend(kept)
            if self._next_play_time_us is not None and self._next_play_time_us > from_play_us:
                self._next_play_time_us = from_play_us
        if self._player is not None:
            self._player.clear(from_play_us)

    # -- warm hold ------------------------------------------------------------------------

    def _effective_warm_hold_s(self) -> float:
        """Seconds the output stays open after stream/end.

        A measurement (MA calibration / room correction) holds it for at least 120 s unless the
        speaker is meant to disconnect; a power-save speaker must be able to idle out, so the
        hold stays 5 s below its idle delay.
        """
        hold = float(max(0, self._warm_hold_seconds))
        idle_mode = getattr(self._args, "idle_mode", "default")
        if self._measurement_mode and idle_mode != "auto_disconnect":
            hold = max(hold, 120.0)
        if idle_mode == "power_save":
            hold = min(hold, max(0.0, int(self._args.power_save_delay_minutes) * 60.0 - 5.0))
        return hold

    def set_warm_hold_seconds(self, value: int) -> None:
        self._warm_hold_seconds = max(0, min(300, int(value)))
        if self._warm_hold_handle is not None:
            self._cancel_warm_hold()
            self._arm_warm_hold()

    def set_measurement_mode(self, enabled: bool) -> None:
        """Freeze the loop's rate/jump actuation while an external measurement runs."""
        self._measurement_mode = bool(enabled)
        player = self._player
        setter = getattr(player, "set_measurement_mode", None)
        if callable(setter):
            setter(self._measurement_mode)
        self._notify()

    @property
    def measurement_mode(self) -> bool:
        return self._measurement_mode

    @property
    def warm_hold_active(self) -> bool:
        return self._warm_hold_active

    def _arm_warm_hold(self) -> None:
        player = self._player
        self._cancel_warm_hold()
        if not isinstance(player, PlayoutPlayer) or player.needs_output() is True:
            return
        hold = self._effective_warm_hold_s()
        if hold <= 0:
            player.stop("end of stream")
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._warm_hold_active = True
        self._warm_hold_handle = loop.call_later(hold, self._expire_warm_hold)

    def _cancel_warm_hold(self) -> None:
        if self._warm_hold_handle is not None:
            self._warm_hold_handle.cancel()
            self._warm_hold_handle = None
        self._warm_hold_active = False

    def _expire_warm_hold(self) -> None:
        """The hold ran out with no new stream: close the output so the speaker can idle."""
        self._warm_hold_handle = None
        self._warm_hold_active = False
        player = self._player
        if not isinstance(player, PlayoutPlayer) or self._bridge_status.get("playing"):
            return
        if player.needs_output() is True:
            return
        logger.info("playout output closed after the warm hold: no stream arrived")
        player.stop("warm hold expired")

    def _cancel_end_drain(self) -> None:
        if self._end_drain_handle is not None:
            self._end_drain_handle.cancel()
            self._end_drain_handle = None

    def _finish_stream_end_drain(self) -> None:
        self._end_drain_handle = None
        player = self._player
        if player is None or self._bridge_status.get("playing"):
            return
        if isinstance(player, PlayoutPlayer):
            player.stop("end of stream")
        else:
            player.stop()

    def _natural_end_drain_seconds(self, player: object, next_play_time_us: int | None) -> float | None:
        if next_play_time_us is None or not callable(getattr(player, "close_stream", None)):
            return None
        now_fn = getattr(player, "now_us", None)
        if not callable(now_fn):
            return None
        now_us = now_fn()
        if type(now_us) is not int:
            return None
        remaining_us = next_play_time_us - now_us
        if not (_NATURAL_END_MIN_REMAINING_US <= remaining_us <= _NATURAL_END_MAX_REMAINING_US):
            return None
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return None
        remaining_s = max(0.0, remaining_us / 1_000_000.0)
        buffer_s = max(0, int(getattr(self._args, "pulse_latency_msec", 0) or 0)) / 1000.0
        delay_ms = self._player_delay_ms if self._player_delay_ms is not None else self._args.static_delay_ms
        delay_s = max(0.0, float(delay_ms or 0.0)) / 1000.0
        return min(_MAX_END_DRAIN_S, remaining_s + buffer_s + delay_s + _END_DRAIN_MARGIN_S)

    def _on_stream_end(self, roles: object = None) -> None:
        # The player role defines no completion behaviour, so stream/end normally
        # means stop output and clear buffers (#464: mid-track Pause/Stop drops
        # 5-30 s of send-ahead immediately). When a short clip (such as TTS) reaches
        # stream/end right at the end of its audio, flush trailing decoder frames
        # and give the active output a bounded drain window (#616) so the final
        # word is not cut off.
        if not self._roles_include_player(roles):
            return
        self._cancel_end_drain()
        decoder = self._decoder
        trailing_play_time = self._next_play_time_us or self._pending_play_time_us
        next_play_time_us = self._next_play_time_us
        self._decoder = None
        self._decoder_format = None
        self._next_play_time_us = None
        self._pending_play_time_us = None
        was_opening = self._opening is not None
        if was_opening:
            self._opening_discard = True
            self._opening_chunks.clear()
        player = self._player
        drain_s = (
            self._natural_end_drain_seconds(player, next_play_time_us)
            if player is not None and not was_opening
            else None
        )
        if drain_s is not None and player is not None:
            if decoder is not None and trailing_play_time is not None:
                try:
                    trailing = decoder.flush()
                except Exception:
                    logger.exception("audio decoder flush failed")
                else:
                    if trailing:
                        player.submit(trailing_play_time, trailing)
            if isinstance(player, PlayoutPlayer):
                player.close_stream()
                self._on_stream_event("stop")
                if self._effective_warm_hold_s() > 0:
                    self._arm_warm_hold()
                else:
                    self._end_drain_handle = asyncio.get_running_loop().call_later(
                        drain_s, self._finish_stream_end_drain
                    )
                return
            player.close_stream()
            self._end_drain_handle = asyncio.get_running_loop().call_later(drain_s, self._finish_stream_end_drain)
            self._on_stream_event("stop")
            return
        if isinstance(player, PlayoutPlayer):
            player.end_stream()
            self._on_stream_event("stop")
            self._arm_warm_hold()
            return
        if player is not None:
            player.stop()
        self._on_stream_event("stop")

    def metrics(self) -> dict[str, object]:
        if self._player is None:
            return {}
        return self._player.metrics()

    # ── Timing diagnostics ───────────────────────────────────────────────────

    def _schedule_start_timing_line(self) -> None:
        player = self._player
        if player is None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if self._start_timing_task is not None:
            self._start_timing_task.cancel()
        generation = player.stream_generation
        self._start_timing_task = loop.create_task(self._log_stream_start_timing(generation, _START_TIMING_DELAY_S))

    async def _log_stream_start_timing(self, generation: int, delay_s: float = 0.0) -> None:
        """One INFO line per stream start with every timing term the bridge knows."""
        import os

        from sendspin_bridge.services.audio import pulse
        from sendspin_bridge.services.audio.player.start_diag import format_stream_start_line, time_sync_summary

        if delay_s:
            await asyncio.sleep(delay_s)
        player = self._player
        if player is None or player.stream_generation != generation:
            return
        report = player.start_report()
        if report is None:
            return
        if self._first_arrival_lead_us is not None:
            # The first chunk's lead when it arrived, not when the opened output took it.
            report = {**report, "first_lead_ms": round(self._first_arrival_lead_us / 1000.0, 3)}
        try:
            pa_latency = await pulse.apid_sink_input_latency(os.getpid())
        except Exception as exc:
            logger.debug("PA sink-input latency unavailable: %s", exc)
            pa_latency = None
        logger.info(
            "%s",
            format_stream_start_line(
                report,
                pa_latency=pa_latency,
                time_sync=time_sync_summary(self._client),
                output_delay_ms=self._player_delay_ms,
                start_cost=self._start_cost,
            ),
        )
        self._check_min_latency(report)
        self._check_zero_sink_latency(pa_latency)
        if pa_latency is not None and self._args.compensate_output_latency:
            self._note_sink_lookahead(float(pa_latency["sink_ms"]))
        self._redeclare_lead()

    def _check_zero_sink_latency(self, pa_latency: dict[str, float] | None) -> None:
        if pa_latency is None or not is_bluez_sink_name(self._sink_name):
            return
        buffer_ms = float(pa_latency.get("buffer_ms", 0.0))
        sink_ms = float(pa_latency.get("sink_ms", 0.0))
        if sink_ms > 0.0:
            self._warned_zero_sink_latency = False
            return
        if self._warned_zero_sink_latency or buffer_ms <= 0.0:
            return
        self._warned_zero_sink_latency = True
        logger.warning(
            "Bluetooth sink %s reports 0.0 ms sink latency (buffer %.1f ms) — the A2DP transport "
            "or Bluetooth adapter may be stalled with no audible output; reconnect the speaker "
            "or restart the Bluetooth adapter if audio is silent.",
            self._sink_name,
            buffer_ms,
        )

    def _check_min_latency(self, report: dict[str, Any]) -> None:
        compensated = report.get("compensated_latency_ms")
        min_latency = report.get("min_latency_ms")
        if self._warned_min_latency or not compensated or min_latency is None or min_latency <= compensated:
            return
        self._warned_min_latency = True
        logger.warning(
            "The sink reports a min latency of %.1f ms, more than the %.1f ms compensated "
            "(PULSE_LATENCY_MSEC); audio may play up to %.1f ms late. Raise PULSE_LATENCY_MSEC.",
            min_latency,
            compensated,
            min_latency - compensated,
        )

    def _redeclare_lead(self) -> None:
        """Send Music Assistant a new lead when what it must cover has changed."""
        client = self._client
        if client is None or not hasattr(client, "set_required_lead_time_ms"):
            return
        lead = self.declared_lead_time_ms(self._required_lead_time_ms)
        if lead == float(getattr(client, "required_lead_time_ms", lead)):
            return
        client.set_required_lead_time_ms(lead)
        self._bridge_status["declared_lead_time_ms"] = round(lead)
        self._check_lead_budget(lead)
        self._notify()
        self._report_player_state()
        logger.info(
            "Declared lead time raised to %.0f ms to cover the sink's %.1f ms lookahead",
            lead,
            self._sink_lookahead_ms or 0.0,
        )

    async def _clock_diag_loop(self) -> None:
        """While playing: clock rates, DEBUG every 10 s and INFO once a minute."""
        import time

        from sendspin_bridge.services.audio.player.clock_diag import ClockDiagnostics

        diag = ClockDiagnostics(audio_clock_enabled=self._args.playout_diag)
        raw_id = getattr(time, "CLOCK_MONOTONIC_RAW", time.CLOCK_MONOTONIC)
        while True:
            await asyncio.sleep(_CLOCK_DIAG_INTERVAL_S)
            player = self._player
            if player is None or not self._bridge_status.get("audio_streaming"):
                continue
            try:
                raw_a = time.clock_gettime_ns(raw_id)
                mono = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
                audio_ns = player.audio_clock_ns()
                raw_b = time.clock_gettime_ns(raw_id)
                raw_us = (raw_a + raw_b) // 2000
                diag.sample(
                    raw_us=raw_us,
                    mono_us=mono // 1000,
                    audio_ns=audio_ns,
                    generation=player.stream_generation,
                )
                due = diag.due(raw_us=raw_us)
            except Exception as exc:
                logger.debug("Clock diag sample failed: %s", exc)
                continue
            if due is not None:
                level, line = due
                logger.log(level, "%s", line)


def _declared_formats():
    from aiosendspin.models.player import SupportedAudioFormat
    from aiosendspin.models.types import AudioCodec

    # The server prefers the first declared format, so speakers stay on 16-bit
    # unless their Music Assistant player is set to a hi-res one (#543).
    formats = []
    for bit_depth, sample_rates in ((16, (48000, 44100)), (24, (48000, 44100, 96000))):
        for sample_rate in sample_rates:
            for codec in (AudioCodec.FLAC, AudioCodec.PCM):
                formats.append(
                    SupportedAudioFormat(codec=codec, channels=2, sample_rate=sample_rate, bit_depth=bit_depth)
                )
    return formats
