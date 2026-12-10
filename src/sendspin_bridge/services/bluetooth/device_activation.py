"""Factory for materializing a SendspinClient + BluetoothManager pair.

Used by the bridge startup path (``bridge_orchestrator.initialize_devices``)
and by online-reconfig (``reconfig_orchestrator._apply_start_client``) so
both entry points share the same client-wiring semantics.

The factory is intentionally stateless — all runtime dependencies are
captured in :class:`DeviceActivationContext`, which the startup path
publishes via :mod:`services.bridge_runtime_state` so the reconfig
orchestrator can pull it from a Flask request thread.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from sendspin_bridge.bluetooth.address import DeviceAddress
from sendspin_bridge.config.players import PULSE_SINK
from sendspin_bridge.services.audio.mpris_player import (
    MprisPlayer,
    get_registry,
    resolve_avrcp_source_client,
)
from sendspin_bridge.services.audio.sink_inventory import SinkMatch, match_sink
from sendspin_bridge.services.bluetooth.avrcp_source_tracker import get_tracker as _get_avrcp_source_tracker
from sendspin_bridge.services.bluetooth.mpris_export import MPRIS_PATH_PREFIX, MprisExport, mpris_dbus_path
from sendspin_bridge.services.diagnostics.internal_events import DeviceEventType
from sendspin_bridge.services.infrastructure.call_kwargs import filter_supported_call_kwargs
from sendspin_bridge.services.ipc.commands import SetVolume

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Sequence

    from sendspin_bridge.services.audio.sink_inventory import LocalSink

logger = logging.getLogger(__name__)


# BlueZ delivers the inbound AVRCP D-Bus dispatch to our process before
# the kernel's HCI_CHANNEL_MONITOR copy reaches us — observed empirically
# at ~2-10ms on VM 105 in steady state, with the first post-restart event
# at ~115ms (cold ``asyncio.to_thread`` worker thread spin-up).  Without
# synchronisation the resolver runs against an empty AvrcpSourceTracker
# and falls back to ``default_client``, mis-routing the press.
#
# We synchronise via ``AvrcpSourceTracker.wait_for_next_activity`` —
# the resolver awaits the *next* note_activity (from HCI monitor or
# D-Bus PropertiesChanged) and resolves immediately on its arrival,
# instead of guessing a fixed sleep.  Common-case latency drops to
# ~5ms; cold-start no longer mis-routes.
#
# This timeout is the *safety cap* for degraded modes — HCI monitor
# unavailable (no CAP_NET_RAW) AND speaker has no MediaPlayer1 either.
# In normal operation users never see it.
_INBOUND_AVRCP_HCI_WAIT_S = 1.0


def _is_single_speaker_adapter(default_client: Any) -> bool:
    """True iff *default_client* is the ONLY MprisPlayer-bound client on
    its adapter.

    BlueZ on adapter X dispatches every speaker's AVRCP to its single
    addressed player on X.  When only one MprisPlayer is registered for
    X, that's the unambiguous source — no need to wait for HCI source
    correlation; dispatch directly via ``default_client``.

    Tolerant of missing ``bt_manager`` / ``adapter_hci_name`` (returns
    False so the caller takes the safe slow path) so test fixtures that
    skip wiring the bt_manager get the existing source-correlation
    behaviour.
    """
    my_adapter = getattr(getattr(default_client, "bt_manager", None), "adapter_hci_name", None)
    if not my_adapter:
        return False
    same_adapter = 0
    for player in get_registry().all_players():
        client = getattr(player, "client", None)
        if client is None:
            continue
        adapter = getattr(getattr(client, "bt_manager", None), "adapter_hci_name", None)
        if adapter == my_adapter:
            same_adapter += 1
            if same_adapter > 1:
                return False
    return same_adapter == 1


def _resolve_adapter_device_class(device_adapter: str, adapters: list[dict[str, Any]]) -> str:
    """Look up the configured ``device_class`` for a device's adapter.

    *device_adapter* is the value of the player's ``adapter`` —
    either an ``hciN`` label or a MAC address. *adapters* is the
    ``BLUETOOTH_ADAPTERS`` config list. Returns the matching adapter's
    ``device_class`` hex string (e.g. ``"0x00010c"``) or empty string
    when no match / no override is configured.

    Empty input fields are tolerated; we just return ``""`` so the
    caller passes a no-op into BluetoothManager and the pre-pair hook
    short-circuits.
    """
    if not device_adapter or not adapters:
        return ""
    target = device_adapter.strip()
    target_address = DeviceAddress.parse(target)
    for entry in adapters:
        if not isinstance(entry, dict):
            continue
        hex_value = str(entry.get("device_class") or "").strip()
        if not hex_value:
            continue
        hci_label = str(entry.get("hci") or "").strip()
        entry_address = DeviceAddress.parse(entry.get("mac"))
        if hci_label and hci_label == target:
            return hex_value
        if entry_address is not None and entry_address == target_address:
            return hex_value
    return ""


# BlueZ AVRCP forwarding architecture (v2.63.0-rc.6+):
#
# When a BR/EDR speaker presses Play/Pause, BlueZ on the bridge side
# receives the AVRCP passthrough command and forwards it to a player
# REGISTERED via ``org.bluez.Media1.RegisterPlayer(path, properties)``
# on the corresponding adapter (``/org/bluez/<hciN>``).  The registered
# player object implements ``org.mpris.MediaPlayer2.Player`` — BlueZ
# calls our ``Play`` / ``Pause`` / ``Next`` / etc methods directly.
#
# Earlier rcs only ``bus.export``-ed the player path and tried to claim
# a well-known ``org.mpris.MediaPlayer2.sendspin_*`` bus name.  Neither
# step is what BlueZ uses for AVRCP forwarding — system-bus name
# requests are blocked by default ACL anyway, and BlueZ doesn't scan
# bus names; it only routes to paths handed to it via Media1.
_MPRIS_PATH_PREFIX = MPRIS_PATH_PREFIX

#: One export per MAC, so connect and disconnect act on the same resource
#: instead of two hooks racing over attributes hung off the player object.
_EXPORTS: dict[str, MprisExport] = {}


def _mpris_dbus_path(mac: str) -> str:
    """Per-device MPRIS object path on the system bus.

    BlueZ's ``Media1.RegisterPlayer`` expects a unique path per registration
    on a given adapter — multiple speakers on the same adapter must each get a
    distinct player object.  Built by the export module rather than here: a
    player registered under one spelling and looked up under another is a
    player that cannot be found.
    """
    return mpris_dbus_path(mac)


def _bluez_adapter_path(bt_manager: Any) -> str | None:
    """Return ``/org/bluez/<hciN>`` for the adapter this device is on.

    ``BluetoothManager.adapter_hci_name`` is resolved at startup from
    sysfs (``/sys/class/bluetooth/<hciN>``); when empty we can't tell
    which adapter to register against and the caller skips the
    Media1.RegisterPlayer step.
    """
    hci = getattr(bt_manager, "adapter_hci_name", "") or ""
    if not hci.startswith("hci"):
        return None
    return f"/org/bluez/{hci}"


def _build_mpris_transport_callback(default_client: Any) -> Callable[[str, str], Any]:
    """AVRCP method → SendspinClient transport command.

    Speaker buttons (Play/Pause/Stop/Next/Previous) reach the bridge via
    BlueZ MPRIS forwarding.  BlueZ picks ONE registered MPRIS player as
    the addressed player on the adapter and forwards every speaker's
    AVRCP commands to that one player — the source CT identity is stripped
    by the BlueZ AVRCP TG layer.  See ``services/avrcp_source_tracker``.

    To recover the source we await ``tracker.wait_for_next_activity``
    (fed by ``services/hci_avrcp_monitor`` from raw HCI traffic) and
    then call ``resolve_avrcp_source_client`` to look up the source
    MAC's MprisPlayer in the registry.  When the tracker has nothing
    recent (HCI-degraded mode, packet lost), the resolver returns
    ``default_client`` as a best-guess fallback — for single-speaker-
    per-adapter setups this is by construction correct, and that case
    short-circuits the wait+resolve via ``_is_single_speaker_adapter``
    for sub-millisecond latency.
    """

    async def _cb(_player_id: str, command: str) -> bool:
        if _is_single_speaker_adapter(default_client):
            client: Any = default_client
        else:
            await _get_avrcp_source_tracker().wait_for_next_activity(timeout=_INBOUND_AVRCP_HCI_WAIT_S)
            client = resolve_avrcp_source_client(default_client=default_client)
        if client is None:
            logger.info(
                "MPRIS transport %s: no source client identifiable, dropping (default=%r)",
                command,
                getattr(default_client, "player_name", "?"),
            )
            return False
        routed = getattr(client, "player_name", "?")
        default = getattr(default_client, "player_name", "?")
        if routed == default:
            logger.info("MPRIS transport %s → %s", command, routed)
        else:
            logger.info(
                "MPRIS transport %s → %s (BlueZ default=%s, corrected via HCI source)",
                command,
                routed,
                default,
            )
        try:
            ok = await client.send_transport_command(command)
        except Exception as exc:
            logger.warning(
                "MPRIS transport %s for %s failed: %s",
                command,
                routed,
                exc,
            )
            return False
        return bool(ok)

    return _cb


def _build_mpris_volume_callback(default_client: Any) -> Callable[[str, int], Any]:
    """AVRCP absolute volume → bridge volume.

    Note: speaker physical volume knob → AVRCP Set Absolute Volume PDU
    is NOT a passthrough op_id, and BlueZ does NOT forward it to our
    exported MPRIS Volume property — that path is covered by
    ``PulseVolumeController.set_external_change_tap`` in the daemon.
    This callback only fires for explicit MPRIS Volume property writes
    from BlueZ (rare in practice — most speakers route through the
    AVRCP Set Absolute Volume PDU).

    Same source-correlation logic as the transport path applies when
    it does fire: HCI tracker via wait_for_next_activity, resolver
    falls back to ``default_client`` for HCI-degraded mode, single-
    speaker-per-adapter short-circuits to ``default_client`` directly.
    """

    async def _cb(_player_id: str, volume_pct: int) -> bool:
        if _is_single_speaker_adapter(default_client):
            client: Any = default_client
        else:
            await _get_avrcp_source_tracker().wait_for_next_activity(timeout=_INBOUND_AVRCP_HCI_WAIT_S)
            client = resolve_avrcp_source_client(default_client=default_client)
        if client is None:
            logger.info(
                "MPRIS volume->%d: no source client identifiable, dropping (default=%r)",
                volume_pct,
                getattr(default_client, "player_name", "?"),
            )
            return False
        routed = getattr(client, "player_name", "?")
        default = getattr(default_client, "player_name", "?")
        if routed == default:
            logger.info("MPRIS volume %d%% → %s", volume_pct, routed)
        else:
            logger.info(
                "MPRIS volume %d%% → %s (BlueZ default=%s, corrected via HCI source)",
                volume_pct,
                routed,
                default,
            )
        try:
            await client.send_command(SetVolume(value=int(volume_pct)))
        except Exception as exc:
            logger.warning(
                "MPRIS volume->%d for %s failed: %s",
                volume_pct,
                routed,
                exc,
            )
            return False
        try:
            client._update_status({"volume": int(volume_pct)})
        except Exception as exc:
            logger.warning(
                "MPRIS volume->%d for %s: _update_status raised: %s",
                volume_pct,
                routed,
                exc,
            )
        return True

    return _cb


def _make_mpris_connected_hook(
    client: Any,
    mac: str,
) -> Callable[[], None]:
    """Build the on_connected closure passed to BluetoothManager.

    Fires once per false→true connect transition.  Constructs the per-device
    MprisPlayer, registers it in the process-wide registry (so the MA
    monitor reverse hook and the Claim Audio endpoint can find it), and
    schedules a best-effort D-Bus export onto the main asyncio loop.

    All failure modes are non-fatal: if dbus_fast is unavailable on the
    host, or the system bus rejects the export, the registry entry still
    serves the in-process surfaces and BluetoothManager state stays
    coherent.
    """

    def _hook() -> None:
        from sendspin_bridge.services.lifecycle.bridge_runtime_state import get_main_loop

        registry = get_registry()
        player = MprisPlayer(
            mac=mac,
            player_id=str(client.player_id),
            transport_callback=_build_mpris_transport_callback(client),
            volume_callback=_build_mpris_volume_callback(client),
            client=client,
        )
        registry.register(mac, player)

        loop = get_main_loop()
        if loop is None:
            logger.debug("MprisPlayer for %s registered without D-Bus export (no main loop)", mac)
            return

        stale = _EXPORTS.pop(mac, None)
        if stale is not None:
            # A connect without an intervening disconnect (BlueZ can repeat the
            # transition on a flapping link): tear the old export down rather
            # than orphaning its connection and its BlueZ registration.
            try:
                asyncio.run_coroutine_threadsafe(stale.ensure_unexported(), loop)
            except Exception as exc:
                logger.debug("Failed to retire the previous MPRIS export for %s: %s", mac, exc)

        export = MprisExport(
            mac=mac,
            player=player,
            adapter_path_provider=lambda: _bluez_adapter_path(client.bt_manager) if client.bt_manager else None,
        )
        _EXPORTS[mac] = export

        try:
            asyncio.run_coroutine_threadsafe(export.ensure_exported(), loop)
        except Exception as exc:
            logger.debug("Failed to schedule MPRIS export for %s: %s", mac, exc)

    return _hook


def _make_mpris_disconnected_hook(mac: str) -> Callable[[], None]:
    """Build the on_disconnected closure for BluetoothManager.

    Removes the per-device MprisPlayer from the registry and tears down its
    D-Bus export on the main loop.  Safe to fire repeatedly — extras are
    silent no-ops.
    """

    def _hook() -> None:
        from sendspin_bridge.services.lifecycle.bridge_runtime_state import get_main_loop

        # Forget any tracker activity for this MAC so a stale recent-
        # activity record doesn't mis-route a subsequent button press
        # from another speaker after this device is gone.
        _get_avrcp_source_tracker().clear(mac)

        registry = get_registry()
        registry.unregister(mac)
        export = _EXPORTS.pop(mac, None)
        if export is None:
            return
        loop = get_main_loop()
        if loop is None:
            return

        try:
            asyncio.run_coroutine_threadsafe(export.ensure_unexported(), loop)
        except Exception as exc:
            logger.debug("Failed to schedule MPRIS unexport for %s: %s", mac, exc)

    return _hook


@dataclass(frozen=True)
class DeviceActivationContext:
    """Runtime dependencies needed to build a client + BT manager pair.

    Captured once at startup and stored on the main runtime-state module so
    Flask-thread code (``POST /api/config``) can reach it without walking
    the bridge orchestrator.
    """

    server_host: str
    server_port: int
    effective_bridge: str
    prefer_sbc: bool
    bt_check_interval: int
    bt_max_reconnect_fails: int
    bt_churn_threshold: int
    bt_churn_window: float
    enable_a2dp_sink_recovery_dance: bool
    enable_pa_module_reload: bool
    enable_adapter_auto_recovery: bool
    base_listen_port: int
    client_factory: Callable[..., Any]
    bt_manager_factory: Callable[..., Any]
    # ``Sendspin-<hostname>`` by default, with ``SENDSPIN_NAME`` / caller
    # override applied at startup.  Captured here so online-activation
    # reuses the exact same default when a new device omits ``player_name``
    # — otherwise the restart-vs-live-add paths diverge on naming and
    # downstream identity mapping (MA, UI) breaks across a restart.
    default_player_name: str = "Sendspin"
    load_saved_volume_fn: Callable[[str], int | None] | None = None
    # A pulse_sink player's saved volume, by player id (``PLAYER_STATE``).
    load_player_volume_fn: Callable[[str], int | None] | None = None
    # ``PULSE_SINK_RESET_ON_START``: each pulse_sink output is suspended and
    # resumed once before its player first starts.
    pulse_sink_reset_on_start: bool = False
    persist_enabled_fn: Callable[[str, bool], None] | None = None
    # Gate for the periodic mgmt-socket RSSI refresh.  When False the
    # ``on_rssi_update`` callback is left None so ``_rssi_refresh_tick``
    # short-circuits before acquiring the BT operation lock — the mgmt
    # round-trip is never issued.  Default False so existing tests and
    # any other callers that don't pass the flag stay quiet on RSSI.
    enable_rssi_badge: bool = False
    # ``BLUETOOTH_ADAPTERS`` config — used to look up per-adapter
    # ``device_class`` for the BluetoothManager pre-pair hook. The hook
    # fires a raw HCI Write_Class_Of_Device just before each outbound
    # pair attempt as a Samsung Q-series workaround (bluez/bluez#1025).
    # Default empty list = no override applied.
    bluetooth_adapters: list[dict[str, Any]] = field(default_factory=list)


def _client_kwargs(
    entry: dict[str, Any],
    *,
    listen_port: int,
    context: DeviceActivationContext,
    keep_alive_default: str,
) -> dict[str, Any]:
    """The ``client_factory`` keyword arguments for one player's settings."""
    static_delay_ms = entry.get("static_delay_ms")
    if static_delay_ms is not None:
        static_delay_ms = float(static_delay_ms)
    preferred_format = entry.get("preferred_format", "flac:44100:16:2")
    keepalive_interval = int(entry.get("keepalive_interval") or 0)
    keepalive_enabled = keepalive_interval > 0
    keepalive_interval = max(30, keepalive_interval) if keepalive_enabled else 30
    raw_warm_hold = entry.get("warm_hold_seconds", 30)
    warm_hold_seconds = 30 if raw_warm_hold is None else max(0, min(300, int(raw_warm_hold)))
    return filter_supported_call_kwargs(
        context.client_factory,
        {
            "listen_port": listen_port,
            "static_delay_ms": static_delay_ms,
            "listen_host": entry.get("listen_host"),
            "effective_bridge": context.effective_bridge,
            "preferred_format": preferred_format or None,
            "keepalive_enabled": keepalive_enabled,
            "keepalive_interval": keepalive_interval,
            "idle_disconnect_minutes": int(entry.get("idle_disconnect_minutes") or 0),
            "idle_mode": str(entry.get("idle_mode") or "default"),
            "warm_hold_seconds": warm_hold_seconds,
            "start_in_standby": bool(entry.get("start_in_standby") or False),
            "power_save_delay_minutes": int(entry.get("power_save_delay_minutes") or 1),
            "keep_alive_method": str(entry.get("keep_alive_method") or keep_alive_default),
            "required_lead_time_ms": int(entry.get("required_lead_time_ms", 250)),
            "min_buffer_ms": int(entry.get("min_buffer_ms", 250)),
            "static_delay_source": str(entry.get("static_delay_source") or "default"),
            "static_delay_calibrated_at": entry.get("static_delay_calibrated_at"),
            "static_delay_codec": entry.get("static_delay_codec"),
        },
    )


@dataclass
class ActivationResult:
    """Outcome of :func:`activate_device`."""

    client: Any
    bt_manager: Any | None
    bt_available: bool
    listen_port: int


def activate_device(
    device: dict[str, Any],
    *,
    index: int,
    context: DeviceActivationContext,
    default_player_name: str,
) -> ActivationResult:
    """Build a fully-wired SendspinClient + BluetoothManager from a device dict.

    Mirrors the per-device body of
    ``BridgeOrchestrator.initialize_devices`` — port math, keepalive
    clamps, ``_on_sink_found`` closure with sink-monitor registration,
    BT-availability probe, persisted volume restore, and released-state
    restore — so both startup and live reconfig share the exact same
    client-wiring semantics.

    ``index`` is used only as the fallback component of
    ``base_listen_port + index`` when the device dict doesn't supply an
    explicit ``listen_port``.

    Raises the same exceptions the underlying factories raise; callers
    decide whether to surface them as ``summary.errors`` or propagate.
    """
    mac = str(device.get("mac") or "")
    adapter = str(device.get("adapter") or "")
    player_name = str(device.get("player_name") or default_player_name)
    if context.effective_bridge:
        player_name = f"{player_name} @ {context.effective_bridge}"

    listen_port = int(device.get("listen_port") or context.base_listen_port + index)
    client = context.client_factory(
        player_name,
        context.server_host,
        context.server_port,
        None,
        **_client_kwargs(device, listen_port=listen_port, context=context, keep_alive_default="infrasound"),
    )
    raw_config_id = device.get("id")
    client.config_id = str(raw_config_id) if raw_config_id else None

    bt_mgr: Any | None = None
    bt_available = False
    if mac:

        def _on_sink_found(
            sink_name: str,
            restored_volume: int | None = None,
            _client: Any = client,
            _mac: str = mac,
        ) -> None:
            _client.bluetooth_sink_name = sink_name
            logger.info("Stored Bluetooth sink for volume sync: %s", sink_name)
            if restored_volume is not None:
                _client._update_status({"volume": restored_volume})
            sm = getattr(_client, "_sink_monitor", None)
            if sm is not None and _mac:
                sm.register(_mac, sink_name, _client._on_sink_active, _client._on_sink_idle)

        def _on_rssi_update(rssi_dbm: int, _client: Any = client) -> None:
            """Forward a fresh RSSI reading from the BT manager's
            periodic refresh into the client's status pipeline.  The
            timestamp lets the UI grey out the chip when the value
            ages past 90 s (e.g. mgmt socket starts returning EBUSY)."""
            _client._update_status({"rssi_dbm": int(rssi_dbm), "rssi_at_ts": time.time()})

        # When the experimental flag is off, leave the callback
        # unwired so ``BluetoothManager._rssi_refresh_tick`` early-
        # returns before touching the BT operation lock or the mgmt
        # socket — zero overhead for the default-off path.
        rssi_callback = _on_rssi_update if context.enable_rssi_badge else None

        adapter_device_class_hex = _resolve_adapter_device_class(adapter, context.bluetooth_adapters)
        bt_mgr = context.bt_manager_factory(
            mac,
            adapter=adapter,
            device_name=player_name,
            host=client,
            prefer_sbc=context.prefer_sbc,
            check_interval=context.bt_check_interval,
            max_reconnect_fails=context.bt_max_reconnect_fails,
            on_sink_found=_on_sink_found,
            on_connected=_make_mpris_connected_hook(client, mac),
            on_disconnected=_make_mpris_disconnected_hook(mac),
            on_rssi_update=rssi_callback,
            churn_threshold=context.bt_churn_threshold,
            churn_window=context.bt_churn_window,
            enable_a2dp_dance=context.enable_a2dp_sink_recovery_dance,
            enable_pa_module_reload=context.enable_pa_module_reload,
            enable_adapter_auto_recovery=context.enable_adapter_auto_recovery,
            adapter_device_class_hex=adapter_device_class_hex,
        )
        bt_available = bool(bt_mgr.check_bluetooth_available())
        if not bt_available:
            logger.warning("BT adapter '%s' not available for %s", adapter or "default", player_name)
        client.bt_manager = bt_mgr
        client._update_status({"bluetooth_available": bt_available})
        if context.load_saved_volume_fn is not None:
            saved_volume = context.load_saved_volume_fn(mac)
            if saved_volume is not None and 0 <= saved_volume <= 100:
                client._update_status({"volume": saved_volume})

    if device.get("released", False):
        client.set_bt_management_enabled(False, restore_only=True)
        # set_bt_management_enabled stamps bt_released_by="user"; restore
        # the persisted originator so an auto-released device stays
        # eligible for auto-reclaim across restarts (#349/#350).
        released_by = device.get("released_by")
        if released_by == "auto":
            client._update_status({"bt_released_by": "auto"})
        logger.info("  Player '%s': restored released state (released_by=%s)", player_name, released_by or "user")

    return ActivationResult(
        client=client,
        bt_manager=bt_mgr,
        bt_available=bt_available,
        listen_port=listen_port,
    )


def activate_player(
    player: dict[str, Any],
    *,
    index: int,
    context: DeviceActivationContext,
    default_player_name: str,
    local_sinks: Sequence[LocalSink] = (),
    claimed: Collection[str] = frozenset(),
    found: SinkMatch | None = None,
) -> ActivationResult:
    """Build the client for one player, by its backend.

    A ``pulse_sink`` player (a ``backend`` of that type) gets a client without
    Bluetooth, matched to a sink from *local_sinks* — *claimed* holds the sinks
    earlier players already play to.  *found* is that match made already,
    together with the other players' (see :func:`match_players`); it wins.
    Anything else is a Bluetooth entry in the v5 shape and goes through
    :func:`activate_device` unchanged.
    """
    backend = player.get("backend")
    if isinstance(backend, dict) and backend.get("type") == PULSE_SINK:
        return _activate_pulse_sink(
            player,
            index=index,
            context=context,
            default_player_name=default_player_name,
            local_sinks=local_sinks,
            claimed=claimed,
            found=found,
        )
    return activate_device(player, index=index, context=context, default_player_name=default_player_name)


def _activate_pulse_sink(
    player: dict[str, Any],
    *,
    index: int,
    context: DeviceActivationContext,
    default_player_name: str,
    local_sinks: Sequence[LocalSink],
    claimed: Collection[str],
    found: SinkMatch | None = None,
) -> ActivationResult:
    player_id = str(player["id"])
    backend = player["backend"]
    stored_sink = str(backend.get("sink") or "") or None
    player_name = str(player.get("name") or default_player_name)
    if context.effective_bridge:
        player_name = f"{player_name} @ {context.effective_bridge}"

    listen_port = int(player.get("listen_port") or context.base_listen_port + index)
    client = context.client_factory(
        player_name,
        context.server_host,
        context.server_port,
        None,
        # Infrasound is a Bluetooth wake trick; an audio output stays awake on silence.
        **_client_kwargs(player, listen_port=listen_port, context=context, keep_alive_default="silence"),
    )
    # Music Assistant knows a pulse_sink player by its config id, stable from creation.
    client.player_id = client.config_id = player_id
    client.backend_type = PULSE_SINK
    client.volume_controller = str(player.get("volume_controller") or "sendspin")

    match, _stored = pulse_sink_identity(player)
    # Kept on the client so it can find its output again after an unplug.
    client.sink_match = dict(match)
    client.reset_output_on_start = context.pulse_sink_reset_on_start
    client.configured_sink = stored_sink
    if context.load_player_volume_fn is not None:
        saved_volume = context.load_player_volume_fn(player_id)
        # The daemon applies it to its stream (``sendspin``), or to the sink under ``pa``.
        if isinstance(saved_volume, int) and 0 <= saved_volume <= 100:
            client._update_status({"volume": saved_volume})
    if found is None:
        found = match_sink(match, stored_sink, list(local_sinks), claimed=claimed)
    sink_name = found.sink.name if found.status == "ok" and found.sink is not None else None
    client.bluetooth_sink_name = sink_name
    client._update_status(
        {
            "backend_type": PULSE_SINK,
            "audio_sink": sink_name or stored_sink,
            "sink_missing": sink_name is None,
            "sink_match_status": found.status,
        }
    )
    if sink_name is None:
        logger.warning("  Player '%s': audio output %s — %s", player_name, stored_sink, found.status)
    else:
        logger.info("  Player '%s': audio output %s (matched by %s)", player_name, sink_name, found.method)
        if sink_name != stored_sink:
            record_rematched_sink(player_id, stored_sink, sink_name, found.method)
            client.configured_sink = sink_name

    return ActivationResult(client=client, bt_manager=None, bt_available=False, listen_port=listen_port)


def pulse_sink_identity(player: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """A ``pulse_sink`` player's stored ``(match, sink name)``, as :func:`match_players` takes them."""
    backend = player.get("backend")
    if not isinstance(backend, dict):
        return {}, None
    match = backend.get("match")
    return (match if isinstance(match, dict) else {}), str(backend.get("sink") or "") or None


def record_rematched_sink(player_id: str, previous: str | None, sink_name: str, method: str | None) -> None:
    """The output came back under another name: keep it in the config and say so."""
    from sendspin_bridge.config import update_config
    from sendspin_bridge.config.players import find_player_by_id
    from sendspin_bridge.services.diagnostics import device_events

    def _set_sink(cfg: dict[str, Any]) -> None:
        entry = find_player_by_id(cfg, player_id)
        backend = entry.get("backend") if entry else None
        if isinstance(backend, dict) and backend.get("type") == PULSE_SINK:
            backend["sink"] = sink_name

    try:
        update_config(_set_sink)
    except (OSError, ValueError) as exc:
        logger.warning("Could not save the new sink name for player %s: %s", player_id, exc)
    device_events.publish_device_event(
        player_id,
        DeviceEventType.SINK_REMATCHED,
        message=f"Audio output found under a new name: {sink_name}",
        details={"sink": sink_name, "previous_sink": previous, "method": method},
    )
