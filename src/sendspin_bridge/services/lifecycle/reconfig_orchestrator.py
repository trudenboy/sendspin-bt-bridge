"""Dispatch :class:`~services.config_diff.ReconfigAction` lists to running clients.

The orchestrator is invoked from a Flask request thread (``POST /api/config``)
and needs to schedule per-client work on the asyncio event loop that owns each
daemon subprocess.  Hot-apply actions are awaited synchronously (they are
near-instant IPC writes), while warm restarts are dispatched as fire-and-forget
background coroutines so the HTTP response returns quickly.
"""

from __future__ import annotations

import asyncio
import logging
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from sendspin_bridge.config.players import BLUETOOTH, PULSE_SINK
from sendspin_bridge.services.infrastructure.config_diff import ActionKind, ReconfigAction
from sendspin_bridge.services.ipc.commands import SetLogLevel

if TYPE_CHECKING:
    from collections.abc import Callable
    from concurrent.futures import Future

    from sendspin_bridge.services.audio.sink_inventory import LocalSink
    from sendspin_bridge.services.bluetooth.device_activation import DeviceActivationContext
    from sendspin_bridge.services.bluetooth.device_registry import DeviceRegistrySnapshot

logger = logging.getLogger(__name__)

# How long to wait for hot-apply IPC to flush before bucketing the action as
# pending instead of synchronously applied.  IPC writes finish in <50 ms in
# practice, but the asyncio loop on HAOS-VM (``pulse_latency_msec=800``) can
# stall for several hundred ms during BlueZ/PA churn — 1.5 s leaves headroom
# without pushing past the HA Supervisor ingress 60 s ceiling for a save that
# touches multiple devices.
_HOT_APPLY_TIMEOUT_S = 1.5

# Time between starts of consecutive ``warm_restart`` calls when a global
# field changes (``GLOBAL_RESTART``).  300 ms is enough for BlueZ/PulseAudio
# to absorb each daemon stop+respawn without piling up reconnect storms,
# without serializing all clients and stretching the cascade to N x T(restart).
_GLOBAL_RESTART_STAGGER_S = 0.3

# How long a config save waits for the local sink inventory when it starts a
# pulse_sink player.  An unreadable inventory starts the player without its
# sink (reported missing) rather than holding the request.
_SINK_READ_TIMEOUT_S = 3.0


def _read_local_sinks(loop: asyncio.AbstractEventLoop | None) -> list[LocalSink]:
    """The local sink inventory, read on the bridge loop from a request thread."""
    from sendspin_bridge.services.audio.sink_inventory import list_local_sinks

    if loop is None:
        return []
    try:
        if asyncio.get_running_loop() is loop:
            # Waiting here would block the loop that has to do the read.
            logger.warning("Local sink inventory requested on the bridge loop; starting without it")
            return []
    except RuntimeError:
        pass  # a request thread: no running loop, as expected
    coro = list_local_sinks()
    try:
        future = asyncio.run_coroutine_threadsafe(coro, loop)
    except RuntimeError as exc:
        coro.close()
        logger.warning("Could not read the local sinks: %s", exc)
        return []
    try:
        return list(future.result(timeout=_SINK_READ_TIMEOUT_S))
    except Exception as exc:
        future.cancel()
        logger.warning("Could not read the local sinks: %s", exc)
        return []


def _retire_air_subscription(client: Any, action: ReconfigAction) -> None:
    retire = getattr(client, "retire_air_subscription", None)
    if not callable(retire):
        return
    try:
        retire()
    except Exception as exc:
        logger.debug("air sensor unsubscribe failed for %s: %s", action.label or action.mac, exc)


def _is_pulse_sink_client(client: Any) -> bool:
    return getattr(client, "backend_type", None) == PULSE_SINK


def _is_pulse_sink_payload(action: ReconfigAction) -> bool:
    device = action.payload.get("device")
    backend = device.get("backend") if isinstance(device, dict) else None
    return isinstance(backend, dict) and backend.get("type") == PULSE_SINK


# ---------------------------------------------------------------------------
# Summary models
# ---------------------------------------------------------------------------


@dataclass
class ReconfigSummary:
    hot_applied: list[dict[str, Any]] = field(default_factory=list)
    hot_pending: list[dict[str, Any]] = field(default_factory=list)
    warm_restarting: list[dict[str, Any]] = field(default_factory=list)
    global_broadcast: list[dict[str, Any]] = field(default_factory=list)
    global_restart: list[dict[str, Any]] = field(default_factory=list)
    restart_required: list[dict[str, Any]] = field(default_factory=list)
    bt_removed: list[dict[str, Any]] = field(default_factory=list)
    started: list[dict[str, Any]] = field(default_factory=list)
    stopped: list[dict[str, Any]] = field(default_factory=list)
    ha_integration_reloaded: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "hot": self.hot_applied,
            "hot_pending": self.hot_pending,
            "warm_restarting": self.warm_restarting,
            "global_broadcast": self.global_broadcast,
            "global_restart": self.global_restart,
            "restart_required": self.restart_required,
            "bt_removed": self.bt_removed,
            "started": self.started,
            "stopped": self.stopped,
            "ha_integration_reloaded": self.ha_integration_reloaded,
            "errors": self.errors,
        }

    @property
    def has_any_change(self) -> bool:
        return any(
            (
                self.hot_applied,
                self.hot_pending,
                self.warm_restarting,
                self.global_broadcast,
                self.global_restart,
                self.restart_required,
                self.bt_removed,
                self.started,
                self.stopped,
                self.ha_integration_reloaded,
            )
        )


# ---------------------------------------------------------------------------
# Client lookup
# ---------------------------------------------------------------------------


def _config_id_of(client: Any) -> str | None:
    config_id = getattr(client, "config_id", None)
    return config_id if isinstance(config_id, str) and config_id else None


def _mac_of(client: Any) -> str:
    return (getattr(getattr(client, "bt_manager", None), "mac_address", "") or "").upper()


def _is_client_of(client: Any, player_id: str | None, mac: str | None) -> bool:
    """Whether *client* runs the player with *player_id* / Bluetooth *mac*.

    The config id decides; the MAC is the fallback for a client that has no
    config id (or an action that carries none).
    """
    config_id = _config_id_of(client)
    if player_id and config_id == player_id:
        return True
    if not mac or _mac_of(client) != mac.upper():
        return False
    return player_id is None or config_id is None


class _ClientIndex:
    """Running clients by config id, with the Bluetooth MAC as fallback."""

    def __init__(self, snapshot: DeviceRegistrySnapshot) -> None:
        self._by_id: dict[str, Any] = dict(snapshot.client_map_by_config_id())
        # MAC strings arrive uppercase from config validation but the BT
        # manager may cache them in whatever case the adapter reported,
        # so index case-insensitively.
        self._by_mac: dict[str, Any] = {(mac or "").upper(): c for mac, c in snapshot.client_map_by_mac().items()}

    def find(self, player_id: str | None, mac: str | None) -> Any | None:
        if player_id and (client := self._by_id.get(player_id)) is not None:
            return client
        client = self._by_mac.get(mac.upper()) if mac else None
        # The MAC only finds a client that has no config id of its own.
        if client is not None and (player_id is None or _config_id_of(client) is None):
            return client
        return None

    def add(self, client: Any, player_id: str | None, mac: str | None) -> None:
        if player_id:
            self._by_id[player_id] = client
        if mac:
            self._by_mac[mac.upper()] = client

    def discard(self, client: Any) -> None:
        """Forget *client*, so a later action in the same apply() cannot reach it."""
        self._by_id = {key: c for key, c in self._by_id.items() if c is not client}
        self._by_mac = {key: c for key, c in self._by_mac.items() if c is not client}

    def clients(self) -> list[Any]:
        """Every indexed client once."""
        unique: dict[int, Any] = {}
        for client in (*self._by_id.values(), *self._by_mac.values()):
            unique.setdefault(id(client), client)
        return list(unique.values())


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


class ReconfigOrchestrator:
    """Apply a list of :class:`ReconfigAction` against the running bridge.

    Parameters
    ----------
    loop
        The asyncio event loop that owns the per-client daemon subprocesses.
        Used to schedule coroutines from the calling (Flask) thread.
    snapshot
        Thread-safe snapshot of the device registry captured immediately
        before dispatch.  The orchestrator only touches clients present in
        the snapshot; newly-added devices (``START_CLIENT``) are deferred
        to a bridge restart because wiring up fresh listeners is out of
        scope for the v1 hot-apply path.

    Notes
    -----
    ``BT_REMOVE`` actions are recorded in the summary only.  Actually
    disconnecting / unpairing the BT device is already handled inline by
    the ``/api/config`` handler via :func:`services.bluetooth.bt_remove_device`
    because the handler has the live adapter MAC (from
    ``bt_manager._adapter_select``) that ``bt_remove_device`` needs.
    """

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop | None,
        snapshot: DeviceRegistrySnapshot,
        *,
        activation_context: DeviceActivationContext | None = None,
    ) -> None:
        self._loop = loop
        self._snapshot = snapshot
        # Optional so unit tests that don't exercise START_CLIENT can
        # continue to instantiate the orchestrator with just (loop, snapshot).
        self._activation_context = activation_context

    # -- public API ------------------------------------------------------

    def apply(self, actions: list[ReconfigAction]) -> ReconfigSummary:
        """Execute every action in ``actions`` and return a summary."""
        summary = ReconfigSummary()
        if not actions:
            return summary

        clients = _ClientIndex(self._snapshot)

        for action in actions:
            try:
                self._dispatch(action, clients, summary)
            except Exception as exc:
                logger.exception("Reconfig action %s for %s failed", action.kind.value, action.label or action.mac)
                summary.errors.append(
                    {
                        "kind": action.kind.value,
                        "mac": action.mac,
                        "label": action.label,
                        "fields": list(action.fields),
                        "error": str(exc),
                    }
                )

        return summary

    # -- dispatch --------------------------------------------------------

    def _dispatch(
        self,
        action: ReconfigAction,
        clients: _ClientIndex,
        summary: ReconfigSummary,
    ) -> None:
        kind = action.kind
        if kind is ActionKind.HOT_APPLY:
            self._apply_hot(action, clients, summary)
        elif kind is ActionKind.WARM_RESTART:
            self._apply_warm(action, clients, summary)
        elif kind is ActionKind.BT_REMOVE:
            self._apply_bt_remove(action, summary)
        elif kind is ActionKind.STOP_CLIENT:
            self._apply_stop(action, clients, summary)
        elif kind is ActionKind.START_CLIENT:
            self._apply_start_client(action, clients, summary)
        elif kind is ActionKind.GLOBAL_BROADCAST:
            self._apply_global_broadcast(action, clients, summary)
        elif kind is ActionKind.GLOBAL_RESTART:
            self._apply_global_restart(action, clients, summary)
        elif kind is ActionKind.RESTART_REQUIRED:
            summary.restart_required.append(action.to_summary())
        elif kind is ActionKind.HA_INTEGRATION_LIFECYCLE:
            self._apply_ha_integration_lifecycle(action, summary)

    # -- individual kinds ------------------------------------------------

    def _apply_hot(
        self,
        action: ReconfigAction,
        clients: _ClientIndex,
        summary: ReconfigSummary,
    ) -> None:
        client = clients.find(action.player_id, action.mac)
        if client is None or self._loop is None:
            # Device isn't running — values already persisted; nothing to do.
            summary.hot_applied.append(action.to_summary())
            return
        # Build the coroutine up-front so we can close it if scheduling fails
        # (e.g., the asyncio loop is shutting down), preventing the
        # "coroutine was never awaited" RuntimeWarning and the associated leak.
        coro = client.apply_hot_config(dict(action.payload))
        try:
            future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        except RuntimeError as exc:
            coro.close()
            logger.warning(
                "Could not schedule hot-apply for %s: %s",
                action.label or action.mac,
                exc,
            )
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": action.mac,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"hot-apply schedule failed ({type(exc).__name__})",
                }
            )
            return
        try:
            applied_keys = future.result(timeout=_HOT_APPLY_TIMEOUT_S)
        except FutureTimeoutError as exc:
            # IPC didn't flush within the HTTP-response window.  Bucket as
            # "pending live" rather than an error so the UI shows a neutral
            # "still applying" hint instead of a red failure: the coroutine
            # keeps running in the background and the change may still land.
            # A completion callback logs late exceptions so they aren't lost.
            logger.info(
                "Hot-apply for %s did not complete within %.1fs: %s — continuing in background",
                action.label or action.mac,
                _HOT_APPLY_TIMEOUT_S,
                exc,
            )
            late_label = action.label or action.mac

            def _log_late_failure(done_future: Future, _lbl: str | None = late_label) -> None:
                late_exc = done_future.exception()
                if late_exc is not None:
                    logger.warning("Late hot-apply failure for %s: %s", _lbl, late_exc)

            future.add_done_callback(_log_late_failure)
            summary.hot_pending.append(action.to_summary())
            return
        except Exception as exc:
            # ``apply_hot_config`` itself raised — validation bug, internal
            # state error, etc.  Surface as an explicit error so the UI shows
            # a red failure instead of misleading "Pending live": this is a
            # genuine problem, not a slow IPC.
            logger.warning(
                "Hot-apply for %s failed: %s",
                action.label or action.mac,
                exc,
            )
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": action.mac,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"hot-apply failed ({type(exc).__name__}: {exc})",
                }
            )
            return

        applied_set = set(applied_keys or [])
        applied_fields = [f for f in action.fields if f in applied_set]
        not_applied_fields = [f for f in action.fields if f not in applied_set]

        if applied_fields:
            applied_summary = action.to_summary()
            applied_summary["fields"] = applied_fields
            summary.hot_applied.append(applied_summary)
        if not_applied_fields:
            # Per-key transactional ``apply_hot_config`` skips a field when its
            # IPC fails (parent-state stays consistent with daemon).  Surface
            # those as errors so the UI doesn't falsely claim "Applied live".
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": action.mac,
                    "label": action.label,
                    "fields": not_applied_fields,
                    "error": "hot-apply not_applied (IPC failed or value rejected)",
                }
            )

    def _apply_warm(
        self,
        action: ReconfigAction,
        clients: _ClientIndex,
        summary: ReconfigSummary,
    ) -> None:
        client = clients.find(action.player_id, action.mac)
        if client is None or self._loop is None:
            summary.warm_restarting.append(action.to_summary())
            return
        if _is_pulse_sink_client(client) and _is_pulse_sink_payload(action):
            # Name, sink and volume controller are all fixed at activation:
            # replace the client, keeping its id (its Music Assistant identity).
            self._retire_pulse_sink_client(client, action, clients)
            self._start_pulse_sink(action, clients, summary, after=client, record=summary.warm_restarting)
            return
        device_payload = action.payload.get("device") or {}
        self._schedule_background(
            client.warm_restart(dict(device_payload)),
            description=f"warm_restart:{action.label or action.mac}",
        )
        summary.warm_restarting.append(action.to_summary())

    def _apply_bt_remove(self, action: ReconfigAction, summary: ReconfigSummary) -> None:
        # The BT stack cleanup is performed inline by the /api/config handler
        # because it has the live adapter MAC.  Here we only record the action
        # so the UI summary can mention it.
        summary.bt_removed.append(action.to_summary())

    def _apply_stop(
        self,
        action: ReconfigAction,
        clients: _ClientIndex,
        summary: ReconfigSummary,
    ) -> None:
        client = clients.find(action.player_id, action.mac)
        if client is None:
            summary.stopped.append(action.to_summary())
            return
        if "removed" in action.fields:
            # Gone for good: no air sensor subscription, even from a late status of its daemon.
            # (A disabled player unsubscribes through its own status edges.)
            _retire_air_subscription(client, action)
        if _is_pulse_sink_client(client):
            # No Bluetooth to release: stop the daemon and let the client go.
            # Enabling the player again activates a fresh client.
            self._retire_pulse_sink_client(client, action, clients)
            if self._loop is not None:
                self._schedule_background(
                    client.stop_sendspin(),
                    description=f"stop_sendspin:{action.label or action.player_id}",
                )
            summary.stopped.append(action.to_summary())
            return
        # Release BT management so the bt_monitor won't reclaim the adapter
        # and re-spawn the daemon on the next reconnect.  This is synchronous
        # and internally schedules ``stop_sendspin`` on the asyncio loop when
        # one is running, mirroring what the /api/bt/release endpoint does.
        try:
            client.set_bt_management_enabled(False)
        except Exception as exc:
            logger.warning(
                "set_bt_management_enabled(False) failed for %s: %s",
                action.label or action.mac,
                exc,
            )
            # Fall back to stop_sendspin so we at least kill the daemon now;
            # bt_monitor may still re-spawn but that's better than leaving it.
            if self._loop is not None:
                self._schedule_background(
                    client.stop_sendspin(),
                    description=f"stop_sendspin:{action.label or action.mac}",
                )
        if "removed" in action.fields:
            # A disabled speaker keeps its client so it can be enabled again;
            # a removed one is gone: stop its Bluetooth monitor and drop it.
            bt_manager = getattr(client, "bt_manager", None)
            if bt_manager is not None:
                try:
                    bt_manager.shutdown()
                except Exception as exc:
                    logger.debug("bt_manager.shutdown failed for %s: %s", action.label or action.mac, exc)
            self._drop_from_registry(action.player_id, action.mac)
            # Gone for the rest of this apply() too: a START_CLIENT for the
            # same id (the player moved to another MAC) must build a new
            # client, not re-enable this shut-down one.
            clients.discard(client)
        summary.stopped.append(action.to_summary())

    def _apply_start_client(
        self,
        action: ReconfigAction,
        clients: _ClientIndex,
        summary: ReconfigSummary,
    ) -> None:
        """Materialize a brand-new SendspinClient for a just-added device.

        Falls back to ``summary.restart_required`` (the legacy behaviour)
        when the activation context or main loop isn't available — typically
        in unit tests that instantiate the orchestrator directly without
        going through :mod:`bridge_orchestrator`.
        """
        device_payload = action.payload.get("device")
        backend = device_payload.get("backend") if isinstance(device_payload, dict) else None
        backend_type = backend.get("type") if isinstance(backend, dict) else BLUETOOTH
        if backend_type == PULSE_SINK:
            self._start_pulse_sink(action, clients, summary, record=summary.started)
            return
        if backend_type != BLUETOOTH:
            logger.info(
                "START_CLIENT for %s: %s players cannot run on this bridge",
                action.label or action.player_id,
                backend_type,
            )
            summary.restart_required.append(action.to_summary())
            return

        context = self._activation_context
        if context is None or self._loop is None:
            summary.restart_required.append(action.to_summary())
            return

        mac_key = (action.mac or "").upper()
        existing_client = clients.find(action.player_id, action.mac)
        if existing_client is not None:
            # Re-enable path: a client whose BT management was released at
            # runtime (``enabled: false`` flipped via UI → STOP_CLIENT) keeps
            # its entry in the registry with ``bt_management_enabled=False``.
            # Flipping ``enabled`` back to ``true`` at save time emits a fresh
            # START_CLIENT — don't build a new client, just reclaim management
            # on the existing one. ``set_bt_management_enabled(True)`` is the
            # same call the ``/api/bt/management`` route uses and it's safe
            # from the Flask request thread.
            bt_management = bool(getattr(existing_client, "bt_management_enabled", True))
            if not bt_management:
                try:
                    # The device may come back changed — most often on another
                    # controller after a remove and a fresh scan. Take the new
                    # config before management resumes, or the monitor
                    # reconnects on the old adapter.
                    device_payload = action.payload.get("device")
                    adopt = getattr(existing_client, "adopt_device_config", None)
                    if isinstance(device_payload, dict) and callable(adopt):
                        adopt(dict(device_payload))
                    existing_client.set_bt_management_enabled(True)
                except Exception as exc:
                    logger.exception("re-enable via START_CLIENT failed for %s", action.label or action.mac)
                    summary.errors.append(
                        {
                            "kind": action.kind.value,
                            "mac": action.mac,
                            "label": action.label,
                            "fields": list(action.fields),
                            "error": f"re-enable failed: {exc}",
                        }
                    )
                    return
                summary.started.append(action.to_summary())
                return
            # Race guard: two POST /api/config calls with the same new MAC.
            # The first one won; second one no-ops loudly instead of
            # duplicating the client and confusing the registry.
            logger.warning(
                "START_CLIENT for %s ignored — a client for this MAC is already active",
                action.label or action.mac,
            )
            return

        device_payload = action.payload.get("device") or {}
        if not isinstance(device_payload, dict):
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": action.mac,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": "START_CLIENT payload missing 'device' dict",
                }
            )
            return

        # Read the live registry to compute the device_index fallback.  The
        # actual append happens inside ``mutate_active_clients`` below, which
        # re-reads the list under the registry lock to avoid the
        # read-modify-write race against concurrent ``POST /api/config``
        # request threads (Waitress runs requests in parallel).
        from sendspin_bridge.services.bluetooth.device_registry import (
            get_active_clients_snapshot,
            mutate_active_clients,
        )

        try:
            existing_clients = list(get_active_clients_snapshot())
        except Exception as exc:
            logger.exception("START_CLIENT registry read failed for %s", action.label or action.mac)
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": action.mac,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"registry read failed: {exc}",
                }
            )
            return

        # Prefer the explicit ``device_index`` the diff computed over
        # ``len(existing_clients)``.  Position in the players list is what
        # the startup path uses for the ``base_listen_port + index`` fallback
        # when a device didn't pin its own ``listen_port``; falling back to
        # the live-clients length would assign a different port (and risk
        # collision with a disabled device's implicit port).
        payload_index = action.payload.get("device_index")
        device_index = (
            int(payload_index) if isinstance(payload_index, int) and payload_index >= 0 else len(existing_clients)
        )

        try:
            from sendspin_bridge.services.bluetooth.device_activation import activate_device

            # Fall through to the context's default player name (the
            # startup path captured ``Sendspin-<hostname>`` / ``$SENDSPIN_NAME``
            # / ``client_factory`` override there) — not a hardcoded
            # "Sendspin" — so online-activation names match what a bridge
            # restart would produce, keeping MA/UI identity stable across
            # restarts when ``player_name`` is absent from the config entry.
            resolved_default_name = str(device_payload.get("player_name") or context.default_player_name)
            result = activate_device(
                device_payload,
                index=device_index,
                context=context,
                default_player_name=resolved_default_name,
            )
        except Exception as exc:
            logger.exception("START_CLIENT activation failed for %s", action.label or action.mac)
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": action.mac,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"activation failed: {exc}",
                }
            )
            return

        # Atomic append under the registry lock — re-reads the live list
        # inside ``mutate_active_clients`` so a peer ``POST /api/config``
        # request that appended its own client between our snapshot read
        # and our write doesn't get clobbered.
        def _append_new_client(current: list[Any]) -> list[Any]:
            # Race guard: a parallel request may have already added a client
            # for the same player or the same MAC. If so, drop our just-built
            # duplicate to avoid two clients fighting for the same adapter.
            for existing in current:
                same_player = bool(action.player_id) and _config_id_of(existing) == action.player_id
                if same_player or (mac_key and _mac_of(existing) == mac_key):
                    logger.warning(
                        "START_CLIENT for %s lost the append race — peer request already created a client; dropping duplicate",
                        action.label or action.mac,
                    )
                    return current
            return [*current, result.client]

        try:
            updated_snapshot = mutate_active_clients(_append_new_client)
        except Exception as exc:
            logger.exception("START_CLIENT registry update failed for %s", action.label or action.mac)
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": action.mac,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"registry update failed: {exc}",
                }
            )
            return

        # If the race-guard inside the mutator dropped our client, abort
        # before scheduling its run() — there's another active client for
        # this MAC already, and double-running ``client.run()`` against
        # the same BT adapter would race the daemon spawn.
        if not any(c is result.client for c in updated_snapshot.active_clients):
            return

        # Kick the main-loop coroutine that spawns the daemon subprocess and
        # starts the BT monitor.  Fire-and-forget with a rollback callback
        # so a startup exception doesn't leave a zombie registry entry.
        coro = result.client.run()
        try:
            future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        except RuntimeError as exc:
            coro.close()
            # Loop stopped mid-request — roll our just-appended client back
            # out of the registry.  Atomic remove-by-identity so we don't
            # clobber peer appends made by other concurrent request threads.
            try:

                def _rollback_pop(current: list[Any]) -> list[Any]:
                    return [c for c in current if c is not result.client]

                mutate_active_clients(_rollback_pop)
            except Exception as revert_exc:  # pragma: no cover — best effort
                logger.debug("registry rollback after schedule failure: %s", revert_exc)
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": action.mac,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"run schedule failed ({type(exc).__name__})",
                }
            )
            return

        label = action.label or action.mac or "new client"

        def _on_run_done(
            done_future: Future,
            _player_id: str | None = action.player_id,
            _mac: str | None = action.mac,
            _label: str = label,
        ) -> None:
            try:
                done_future.result()
            except Exception as run_exc:
                logger.warning("client.run() for %s exited with error: %s", _label, run_exc)
                self._rollback_started_client(_player_id, _mac)

        future.add_done_callback(_on_run_done)
        # Keep the dispatch-time index consistent with the live registry so
        # a subsequent action for the same player within this apply() call
        # (e.g. a second duplicate START_CLIENT, or an immediate HOT_APPLY
        # added alongside the START_CLIENT) sees the fresh client instead of
        # re-running activate_device.
        clients.add(result.client, action.player_id, action.mac)
        summary.started.append(action.to_summary())

    # -- pulse_sink players ---------------------------------------------

    def _retire_pulse_sink_client(self, client: Any, action: ReconfigAction, clients: _ClientIndex) -> None:
        """Take a pulse_sink client out of service: its run loop ends, the registry forgets it."""
        client.running = False
        self._drop_from_registry(action.player_id, None)
        clients.discard(client)

    def _start_pulse_sink(
        self,
        action: ReconfigAction,
        clients: _ClientIndex,
        summary: ReconfigSummary,
        *,
        record: list[dict[str, Any]],
        after: Any | None = None,
    ) -> None:
        """Activate a pulse_sink player and run it; *after* is a client whose daemon must stop first."""
        context = self._activation_context
        player = action.payload.get("device")
        if context is None or self._loop is None or not isinstance(player, dict):
            summary.restart_required.append(action.to_summary())
            return
        if clients.find(action.player_id, None) is not None:
            logger.warning("START_CLIENT for %s ignored — the player is already running", action.label)
            return

        from sendspin_bridge.services.audio.sink_inventory import match_players
        from sendspin_bridge.services.bluetooth.device_activation import activate_player, pulse_sink_identity
        from sendspin_bridge.services.bluetooth.device_registry import (
            get_active_clients_snapshot,
            mutate_active_clients,
        )

        running = [c for c in get_active_clients_snapshot() if _is_pulse_sink_client(c) and c is not after]
        # Sinks other running players play to are taken, whatever their list position.
        claimed = {str(c.bluetooth_sink_name) for c in running if getattr(c, "bluetooth_sink_name", None)}
        # Running players still without their output match alongside the new
        # one: their identifiers own their devices before its stored name is tried.
        waiting = {
            f"running:{id(c)}": (dict(getattr(c, "sink_match", None) or {}), getattr(c, "configured_sink", None))
            for c in running
            if not getattr(c, "bluetooth_sink_name", None)
        }
        payload_index = action.payload.get("device_index")
        try:
            found = match_players(
                {"new": pulse_sink_identity(player), **waiting}, _read_local_sinks(self._loop), claimed=claimed
            )["new"]
            result = activate_player(
                player,
                index=payload_index if isinstance(payload_index, int) and payload_index >= 0 else 0,
                context=context,
                default_player_name=context.default_player_name,
                found=found,
            )
        except Exception as exc:
            logger.exception("START_CLIENT activation failed for %s", action.label or action.player_id)
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": None,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"activation failed: {exc}",
                }
            )
            return

        def _append(current: list[Any]) -> list[Any]:
            if any(_config_id_of(existing) == action.player_id for existing in current):
                logger.warning("START_CLIENT for %s lost the append race; dropping duplicate", action.label)
                return current
            return [*current, result.client]

        updated = mutate_active_clients(_append)
        if not any(c is result.client for c in updated.active_clients):
            return

        async def _run() -> None:
            if after is not None:
                # Its daemon holds the sink and the port until it is gone.
                await after.stop_sendspin()
            await result.client.run()

        coro = _run()
        try:
            future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        except RuntimeError as exc:
            coro.close()
            self._drop_from_registry(action.player_id, None)
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "mac": None,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"run schedule failed ({type(exc).__name__})",
                }
            )
            return

        def _on_run_done(done: Future, _player_id: str | None = action.player_id) -> None:
            try:
                done.result()
            except Exception as run_exc:
                logger.warning("client.run() for %s exited with error: %s", action.label, run_exc)
                self._rollback_started_client(_player_id, None)

        future.add_done_callback(_on_run_done)
        clients.add(result.client, action.player_id, None)
        record.append(action.to_summary())

    def _rollback_started_client(self, player_id: str | None, mac: str | None) -> None:
        """Remove a client that failed its ``run()`` bootstrap from the registry."""
        self._drop_from_registry(player_id, mac)

    def _drop_from_registry(self, player_id: str | None, mac: str | None) -> None:
        """Remove the client of the player from the registry and tell listeners."""
        try:
            from sendspin_bridge.services.bluetooth.device_registry import mutate_active_clients
            from sendspin_bridge.services.lifecycle.bridge_runtime_state import notify_status_changed
        except Exception:  # pragma: no cover — imports must succeed in practice
            return

        removed: list[bool] = [False]

        def _drop_player(current: list[Any]) -> list[Any]:
            surviving = [c for c in current if not _is_client_of(c, player_id, mac)]
            if len(surviving) != len(current):
                removed[0] = True
            return surviving

        try:
            mutate_active_clients(_drop_player)
        except Exception as exc:  # pragma: no cover
            logger.debug("mutate_active_clients failed: %s", exc)
            return
        if removed[0]:
            try:
                notify_status_changed()
            except Exception as exc:  # pragma: no cover
                logger.debug("notify_status_changed failed: %s", exc)

    def _apply_global_broadcast(
        self,
        action: ReconfigAction,
        clients: _ClientIndex,
        summary: ReconfigSummary,
    ) -> None:
        payload = dict(action.payload)
        log_level = payload.get("LOG_LEVEL")
        if isinstance(log_level, str):
            # Update the bridge's own root logger so log-level changes saved
            # via the main settings form take effect immediately, matching
            # the behaviour of the dedicated ``/api/settings/log_level`` route.
            from sendspin_bridge.config.logging_setup import apply_log_level

            level_upper = apply_log_level(log_level)
            if self._loop is not None:
                cmd = SetLogLevel(level=level_upper)
                for client in clients.clients():
                    if not getattr(client, "is_running", None):
                        continue
                    if not client.is_running():
                        continue
                    self._schedule_background(
                        client.send_command(cmd),
                        description=f"set_log_level:{getattr(client, 'player_name', '?')}",
                    )
        summary.global_broadcast.append(action.to_summary())

    def _apply_global_restart(
        self,
        action: ReconfigAction,
        clients: _ClientIndex,
        summary: ReconfigSummary,
    ) -> None:
        if self._loop is None:
            summary.global_restart.append(action.to_summary())
            return
        running = [
            client
            for client in clients.clients()
            if callable(getattr(client, "is_running", None)) and client.is_running()
        ]
        if running:
            self._schedule_background(
                self._global_restart_sequence(running),
                description="global_restart_sequence",
            )
        summary.global_restart.append(action.to_summary())

    async def _global_restart_sequence(self, clients: list[Any]) -> None:
        """Trigger ``warm_restart`` on each client with a fixed-delay stagger.

        Starts are spaced ``_GLOBAL_RESTART_STAGGER_S`` apart so BlueZ /
        PulseAudio absorb the reconnect cascade smoothly; restarts run in
        parallel after their staggered launch, so total wall time is roughly
        ``max(warm_restart) + (N-1) * stagger`` rather than ``N × T``.
        """
        for idx, client in enumerate(clients):
            if idx:
                await asyncio.sleep(_GLOBAL_RESTART_STAGGER_S)
            device = self._build_device_snapshot_from_client(client)
            label = getattr(client, "player_name", "?")
            task = asyncio.create_task(
                client.warm_restart(device),
                name=f"global_restart:{label}",
            )
            task.add_done_callback(self._make_warm_restart_done_callback(label))

    @staticmethod
    def _make_warm_restart_done_callback(label: str) -> Callable[[Any], None]:
        def _on_done(done_task: Any) -> None:
            ReconfigOrchestrator._log_warm_restart_done(done_task, label)

        return _on_done

    @staticmethod
    def _log_warm_restart_done(task: Any, label: str) -> None:
        try:
            task.result()
        except Exception as exc:
            logger.warning("global_restart warm_restart for %s failed: %s", label, exc)

    def _apply_ha_integration_lifecycle(self, action: ReconfigAction, summary: ReconfigSummary) -> None:
        """Reload the HA integration subsystem (MQTT publisher / mDNS).

        Routes through the dedicated lifecycle holder.  No client touched.
        """
        try:
            from sendspin_bridge.services.ha.ha_integration_lifecycle import get_default_lifecycle
        except Exception as exc:  # pragma: no cover
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"lifecycle import failed ({type(exc).__name__})",
                }
            )
            return
        lifecycle = get_default_lifecycle()
        if lifecycle is None or self._loop is None:
            # Not yet wired (early boot or non-runtime context) — record as
            # a pending reload so the orchestrator caller can re-trigger
            # once startup completes.
            summary.ha_integration_reloaded.append(action.to_summary())
            return
        try:
            asyncio.run_coroutine_threadsafe(lifecycle.reload(), self._loop)
        except RuntimeError as exc:
            summary.errors.append(
                {
                    "kind": action.kind.value,
                    "label": action.label,
                    "fields": list(action.fields),
                    "error": f"lifecycle reload schedule failed ({type(exc).__name__})",
                }
            )
            return
        summary.ha_integration_reloaded.append(action.to_summary())

    # -- helpers ---------------------------------------------------------

    def _schedule_background(self, coro, *, description: str) -> Future | None:
        if self._loop is None:
            coro.close()
            return None
        try:
            future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        except RuntimeError as exc:
            coro.close()
            logger.warning("Could not schedule %s: %s", description, exc)
            return None

        def _log_completion(done_future: Future) -> None:
            try:
                done_future.result()
            except Exception as exc:
                logger.warning("%s failed: %s", description, exc)

        future.add_done_callback(_log_completion)
        return future

    @staticmethod
    def _build_device_snapshot_from_client(client: Any) -> dict[str, Any]:
        """Reconstruct a minimal device dict from the client's current state.

        Used by ``GLOBAL_RESTART`` where the changed field is something
        global (PULSE_LATENCY_MSEC, SENDSPIN_SERVER, ...) and we just want
        the subprocess to respawn with its *existing* per-device params.
        """
        return {
            "player_name": getattr(client, "player_name", None),
            "listen_port": getattr(client, "listen_port", None),
            "listen_host": getattr(client, "listen_host", None),
            "preferred_format": getattr(client, "preferred_format", None),
            "static_delay_ms": getattr(client, "static_delay_ms", None),
            "idle_mode": getattr(client, "idle_mode", "default"),
            "start_in_standby": bool(getattr(client, "start_in_standby", False)),
            # Include the current keepalive flag so a GLOBAL_RESTART doesn't
            # accidentally flip it off: _apply_warm_restart_fields re-derives
            # keepalive_enabled from (idle_mode, explicit flag) whenever either
            # key is present, and this snapshot always carries idle_mode.
            "keepalive_enabled": getattr(client, "keepalive_enabled", False),
            "keepalive_interval": getattr(client, "keepalive_interval", 30),
            "idle_disconnect_minutes": getattr(client, "idle_disconnect_minutes", 0),
            "power_save_delay_minutes": getattr(client, "power_save_delay_minutes", 1),
        }


__all__ = ["ReconfigOrchestrator", "ReconfigSummary"]
