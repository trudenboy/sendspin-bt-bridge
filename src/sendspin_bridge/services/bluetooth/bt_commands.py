"""High-level Bluetooth / device command helpers used by command surfaces.

Both ``services/ha_command_dispatcher.py`` (HA integration entry) and
``routes/api_bt.py`` (web UI) call into this module so the rules for
threading, asyncio scheduling, and config persistence live in one place.

These wrappers do not duplicate the low-level work — they just locate the
client, schedule the operation appropriately (thread or asyncio loop), and
return a structured ``CommandResult`` that callers map to JSON / MQTT
ack payloads.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from dataclasses import dataclass, field
from typing import Any

from sendspin_bridge.config import CONFIG_FILE, config_lock, load_config, write_config_file
from sendspin_bridge.config.migration import migrate_v5_to_v6
from sendspin_bridge.config.players import find_player_by_id, find_player_by_mac
from sendspin_bridge.services.bluetooth.device_registry import get_device_registry_snapshot
from sendspin_bridge.services.infrastructure.config_diff import diff_configs
from sendspin_bridge.services.lifecycle import bridge_runtime_state

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass
class CommandResult:
    """Outcome of a command dispatch.

    ``code`` mirrors HTTP status semantics so REST routes can return it
    directly: 200 = OK, 400 = bad request, 404 = not found, 409 = conflict,
    503 = bridge-not-ready, 500 = internal failure.
    """

    success: bool
    message: str = ""
    error: str | None = None
    code: int = 200
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"success": self.success}
        if self.message:
            out["message"] = self.message
        if self.error:
            out["error"] = self.error
        if self.details:
            out["details"] = dict(self.details)
        return out


def _ok(message: str = "", **details: Any) -> CommandResult:
    return CommandResult(success=True, message=message, details=details)


def _err(error: str, *, code: int = 400, **details: Any) -> CommandResult:
    return CommandResult(success=False, error=error, code=code, details=details)


# ---------------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------------


def find_client_by_player_id(player_id: str) -> Any | None:
    """Return the running ``SendspinClient`` whose ``player_id`` matches.

    Returns ``None`` if no match.  Both sides are stripped and compared
    case-insensitively: ``_player_id_from_mac`` produces canonical
    lowercase UUID5 strings, but HA discovery payloads round-trip
    ``player_id`` through JSON / templates and we don't want a stray
    uppercase normalization upstream to silently misroute commands.
    """
    target = str(player_id or "").strip().casefold()
    if not target:
        return None
    snapshot = get_device_registry_snapshot().active_clients
    for client in snapshot:
        candidate = str(getattr(client, "player_id", "") or "").strip().casefold()
        if candidate == target:
            return client
    return None


# ---------------------------------------------------------------------------
# Asyncio bridging
# ---------------------------------------------------------------------------


def _schedule_coroutine(coro, *, timeout: float = 5.0) -> CommandResult:
    """Schedule a coroutine on the bridge's main loop and wait briefly.

    Mirrors the pattern used across ``routes/api_bt.py``: coroutines run on
    the parent process's asyncio loop; the calling thread (Flask worker or
    MQTT subscriber) waits up to ``timeout`` seconds for completion.  On
    timeout the work continues in the background — typical for BT IPC that
    can stall on flaky links — and we return a "scheduled" result so the
    caller doesn't claim instant success it cannot guarantee.
    """
    loop = bridge_runtime_state.get_main_loop()
    if loop is None or not loop.is_running():
        coro.close()
        return _err("Bridge asyncio loop is not running", code=503)
    fut = asyncio.run_coroutine_threadsafe(coro, loop)
    try:
        fut.result(timeout=timeout)
        return _ok()
    except TimeoutError:
        return _ok("Scheduled (still running)", scheduled=True)
    except Exception as exc:  # pragma: no cover — bubbles through to error path
        logger.warning("Coroutine scheduling failed: %s", exc)
        return _err(str(exc), code=500)


def _spawn_thread(target, *args) -> None:
    threading.Thread(target=target, args=args, daemon=True).start()


# ---------------------------------------------------------------------------
# BT-level commands
# ---------------------------------------------------------------------------


def _acquire_bt_lease(client, reason: str):
    """Take the exclusive adapter lease for *client*'s controller, or ``None``.

    The lease serialises all blocking ``bluetoothctl`` work (scan / RSSI /
    pair / reconnect) so two operations can't drive the adapter at once, and
    names its holder so a refused operation can say who is running.
    """
    from sendspin_bridge.bluetooth.adapter_session import AdapterHandle

    bt = getattr(client, "bt_manager", None)
    handle = getattr(bt, "adapter_handle", None) or AdapterHandle()
    return handle.try_lease(f"{reason} {getattr(client, 'player_name', '')}".strip())


def command_reconnect(client) -> CommandResult:
    """Force BT reconnect (disconnect → wait → connect)."""
    bt = getattr(client, "bt_manager", None)
    if bt is None:
        return _err("No BT manager for this player", code=503)

    # Serialise against scan / RSSI / pair — driving the adapter concurrently
    # corrupts bluetoothctl state.  409 on conflict, matching ``command_pair``.
    lease = _acquire_bt_lease(client, "reconnect")
    if lease is None:
        return _err("Bluetooth operation already in progress", code=409)

    def _do_reconnect():
        try:
            bt.disconnect_device()
            threading.Event().wait(1.0)
            bt.connect_device()
        except Exception as exc:
            logger.error("[%s] Force reconnect failed: %s", getattr(client, "player_name", ""), exc)
        finally:
            lease.release()

    try:
        _spawn_thread(_do_reconnect)
    except Exception:
        # Thread start failed — release the lock now or every later BT
        # operation 409s until the process restarts.
        lease.release()
        logger.exception("[%s] Could not start reconnect worker", getattr(client, "player_name", ""))
        return _err("Could not start reconnect", code=500)
    return _ok("Reconnect started")


def command_disconnect(client) -> CommandResult:
    bt = getattr(client, "bt_manager", None)
    if bt is None:
        return _err("No BT manager for this player", code=503)

    # Disconnect drives the adapter too — serialise against scan/RSSI/pair,
    # 409 on conflict, matching ``command_reconnect``.
    lease = _acquire_bt_lease(client, "disconnect")
    if lease is None:
        return _err("Bluetooth operation already in progress", code=409)

    def _do_disconnect():
        try:
            bt.disconnect_device()
        except Exception as exc:
            logger.error("[%s] Disconnect failed: %s", getattr(client, "player_name", ""), exc)
        finally:
            lease.release()

    try:
        _spawn_thread(_do_disconnect)
    except Exception:
        # Thread start failed — release the lock now or every later BT
        # operation 409s until the process restarts.
        lease.release()
        logger.exception("[%s] Could not start disconnect worker", getattr(client, "player_name", ""))
        return _err("Could not start disconnect", code=500)
    return _ok("Disconnect requested")


def command_pair(client) -> CommandResult:
    bt = getattr(client, "bt_manager", None)
    if bt is None:
        return _err("No BT manager for this player", code=503)

    # Reuse the existing bt-operation lock used by routes/api_bt.py so we
    # don't pair while a scan / RSSI poll holds it.
    lease = _acquire_bt_lease(client, "pair")
    if lease is None:
        return _err("Bluetooth operation already in progress", code=409)

    def _do_pair():
        try:
            bt.pair_device()
            bt.connect_device()
        except Exception as exc:
            logger.error("[%s] Force pair failed: %s", getattr(client, "player_name", ""), exc)
        finally:
            lease.release()

    try:
        _spawn_thread(_do_pair)
    except Exception:
        # Thread start failed — release the lock now or every later BT
        # operation 409s until the process restarts.
        lease.release()
        logger.exception("[%s] Could not start pair worker", getattr(client, "player_name", ""))
        return _err("Could not start pairing", code=500)
    return _ok("Pairing started (~25s)")


def command_wake(client) -> CommandResult:
    if not client.status.get("bt_standby"):
        return _err("Device is not in standby", code=409)
    return _schedule_coroutine(client.wake_from_standby(), timeout=5.0)


def command_standby(client) -> CommandResult:
    if client.status.get("bt_standby"):
        return _err("Device is already in standby", code=409)
    return _schedule_coroutine(client._enter_standby(), timeout=10.0)


def command_power_save_toggle(client, *, enter: bool | None = None) -> CommandResult:
    """Enter or exit power-save mode.

    When ``enter`` is None we flip the current state.  Already-in-state
    requests collapse to a no-op success rather than an error so HA
    automations that fan out across devices don't trip on idempotent calls.
    """
    already = bool(client.status.get("bt_power_save"))
    target = (not already) if enter is None else bool(enter)
    if target == already:
        return _ok("Power save unchanged", state="entered" if already else "exited")
    coro = client._enter_power_save() if target else client._exit_power_save()
    result = _schedule_coroutine(coro, timeout=5.0)
    if result.success:
        result.message = "Entered power save" if target else "Exited power save"
    return result


def command_set_bt_management(client, enabled: bool) -> CommandResult:
    enabled = bool(enabled)
    _spawn_thread(client.set_bt_management_enabled, enabled)
    return _ok("Reclaimed" if enabled else "Released")


def command_reclaim(client) -> CommandResult:
    """Reclaim a device released by auto-release / auto-disable (#357).

    One-press equivalent of the web-UI Reclaim button — re-enables BT
    management so the reconnect monitor takes the device back over.
    """
    return command_set_bt_management(client, True)


def command_claim_audio(client) -> CommandResult:
    """Assert the bridge as the active AVRCP source on a multipoint speaker.

    Mirrors ``POST /api/bt/claim/<mac>``: pushes ``PlaybackStatus = "Playing"``
    through the per-device MprisPlayer so BlueZ propagates it over AVRCP.
    Most multipoint speakers treat that as an active-source claim and
    switch their output to us — without disturbing the existing BT link
    or the running daemon.
    """
    from sendspin_bridge.services.audio.mpris_player import get_registry

    bt = getattr(client, "bt_manager", None)
    mac = getattr(bt, "mac_address", "") if bt is not None else ""
    if not mac:
        return _err("No BT manager for this player", code=503)

    player = get_registry().get(mac)
    if player is None:
        return _err("Speaker is not connected — nothing to claim", code=409)

    return _schedule_coroutine(player.set_playback_status("Playing"), timeout=2.0)


def command_reset_reconnect(client) -> CommandResult:
    """Full reset: remove the device + power-cycle the daemon + re-pair.

    Implementation deferred to the existing route at
    ``/api/bt/reset_reconnect`` because it owns a long-running async job
    pipeline (see ``routes/api_bt.py``).  HA dispatchers should ack
    "scheduled" and let the user follow progress in the UI.
    """
    bt = getattr(client, "bt_manager", None)
    if bt is None:
        return _err("No BT manager for this player", code=503)

    # Serialise against scan / RSSI / pair (409 on conflict).
    lease = _acquire_bt_lease(client, "reset-and-reconnect")
    if lease is None:
        return _err("Bluetooth operation already in progress", code=409)

    # Best-effort kick: disconnect → spawn a thread that pairs again.
    # Mirrors the simpler reset path from rc.4; the full ladder behind
    # /api/bt/reset_reconnect remains user-visible via the web UI.
    def _do_reset():
        try:
            bt.disconnect_device()
            threading.Event().wait(2.0)
            bt.pair_device()
            bt.connect_device()
        except Exception as exc:
            logger.error("[%s] reset_reconnect failed: %s", getattr(client, "player_name", ""), exc)
        finally:
            lease.release()

    try:
        _spawn_thread(_do_reset)
    except Exception:
        # Thread start failed — release the lock now or every later BT
        # operation 409s until the process restarts.
        lease.release()
        logger.exception("[%s] Could not start reset worker", getattr(client, "player_name", ""))
        return _err("Could not start reset", code=500)
    return _ok("BT reset started")


# ---------------------------------------------------------------------------
# Config-changing commands (idle_mode, static_delay_ms, ...)
# ---------------------------------------------------------------------------


_PER_DEVICE_HOT_CONFIG_KEYS = {
    "idle_mode",
    "static_delay_ms",
    "power_save_delay_minutes",
    "keep_alive_method",
}


def _read_migrated_config() -> tuple[dict, CommandResult | None]:
    """Read the current config (migrated to v6); caller holds ``config_lock``."""
    try:
        with open(CONFIG_FILE) as fh:
            config = json.load(fh)
    except FileNotFoundError:
        config = load_config()
    try:
        migrate_v5_to_v6(config)
    except Exception as exc:
        logger.exception("Config migration failed for HA dispatch")
        return config, _err(f"Config migration failed: {exc}", code=500)
    return config, None


def _resolve_config_player(config: dict, player_id: str) -> dict | None:
    """The ``players[]`` entry for *player_id* (a runtime or a config id).

    A running speaker's runtime id differs from its config id (it is derived
    from the name), so go through the client's Bluetooth MAC.  Disabled or
    stopped speakers have no client; their ids are config ids.
    """
    client = find_client_by_player_id(player_id)
    if client is not None:
        mac = getattr(getattr(client, "bt_manager", None), "mac_address", "")
        if mac:
            return find_player_by_mac(config, mac)
    return find_player_by_id(config, player_id)


def apply_device_config_change(player_id: str, key: str, value: Any) -> CommandResult:
    """Persist a per-device config change and dispatch HOT_APPLY.

    Updates ``players[<id>].{key} = value`` in ``config.json``
    and runs ``diff_configs`` + ``ReconfigOrchestrator.apply`` so the
    change reaches the running daemon subprocess via IPC without a restart.

    Restricted to the hot-config subset because anything else (rename,
    adapter change, listen_port change) requires a warm restart that
    HA writers should not trigger via a select / number entity flick.
    """
    if key not in _PER_DEVICE_HOT_CONFIG_KEYS:
        return _err(f"Field {key!r} is not hot-tunable from HA", code=400)

    client = find_client_by_player_id(player_id)
    if client is None:
        return _err(f"Unknown player_id: {player_id}", code=404)

    from sendspin_bridge.services.audio.speaker_timing import FIELDS, timing_for

    if key in FIELDS:
        from sendspin_bridge.application.errors import UseCaseError
        from sendspin_bridge.application.runtime import run_on_loop

        # Keep the existing HA contract: malformed/unmigratable configuration is reported
        # before scheduling a runtime command, rather than being masked by loop availability.
        with config_lock:
            current, error = _read_migrated_config()
            if error is not None:
                return error
            if _resolve_config_player(current, player_id) is None:
                return _err(f"Device {player_id} missing from config", code=404)
        try:
            applied = run_on_loop(
                timing_for(client).change(key, value, source="manual"), timeout=2.0, description="HA timing change"
            )
        except UseCaseError as exc:
            return _err(exc.detail or exc.code, code=exc.status)
        except Exception as exc:
            logger.exception("HA timing change failed")
            return _err(str(exc), code=503)
        return _ok(f"Applied {key}={applied}")

    with config_lock:
        old_config, err = _read_migrated_config()
        if err is not None:
            return err
        new_config = json.loads(json.dumps(old_config))  # deep copy
        target = _resolve_config_player(new_config, player_id)
        if target is None:
            return _err(f"Device {player_id} missing from config", code=404)

        target[key] = value

        try:
            write_config_file(new_config)
        except OSError as exc:  # pragma: no cover — surfaced via UI normally
            logger.exception("Config write failed for HA dispatch")
            return _err(f"Config write failed: {exc}", code=500)

    actions = diff_configs(old_config, new_config)
    if not actions:
        return _ok("No-op (value unchanged)")

    try:
        from sendspin_bridge.services.lifecycle.reconfig_orchestrator import ReconfigOrchestrator

        loop = bridge_runtime_state.get_main_loop()
        snapshot = get_device_registry_snapshot()
        orch = ReconfigOrchestrator(loop, snapshot)
        summary = orch.apply(actions)
    except Exception as exc:
        logger.exception("Reconfig dispatch failed for HA")
        return _err(f"Reconfig dispatch failed: {exc}", code=500)

    return CommandResult(
        success=not summary.errors,
        message=f"Applied {key}={value!r}",
        details={
            "actions": [a.to_summary() for a in actions],
            "errors": list(summary.errors),
        },
    )


def apply_device_enabled(player_id: str, enabled: bool) -> CommandResult:
    """Toggle device enabled flag — STOP_CLIENT or START_CLIENT under the hood.

    HA exposes a ``switch.<device>_enabled`` for this; flipping it produces
    a START / STOP action in the reconfig diff which the orchestrator runs
    out of band.  The route equivalent is ``/api/device/enabled``.
    """
    # Disabled clients aren't in the active registry, so look the player up
    # by id in the config directly (lets users re-enable from HA).
    with config_lock:
        old_config, err = _read_migrated_config()
        if err is not None:
            return err
        new_config = json.loads(json.dumps(old_config))
        target = _resolve_config_player(new_config, player_id)
        if target is None:
            return _err("Unknown device", code=404)

        target["enabled"] = bool(enabled)

        try:
            write_config_file(new_config)
        except OSError as exc:  # pragma: no cover
            return _err(f"Config write failed: {exc}", code=500)

    actions = diff_configs(old_config, new_config)
    try:
        from sendspin_bridge.services.lifecycle.bridge_runtime_state import get_activation_context
        from sendspin_bridge.services.lifecycle.reconfig_orchestrator import ReconfigOrchestrator

        loop = bridge_runtime_state.get_main_loop()
        snapshot = get_device_registry_snapshot()
        ctx = None
        try:
            ctx = get_activation_context()
        except Exception:
            ctx = None
        orch = ReconfigOrchestrator(loop, snapshot, activation_context=ctx)
        summary = orch.apply(actions)
    except Exception as exc:
        logger.exception("Reconfig dispatch failed for enabled toggle")
        return _err(f"Reconfig dispatch failed: {exc}", code=500)

    return CommandResult(
        success=not summary.errors,
        message=f"Device {'enabled' if enabled else 'disabled'}",
        details={"errors": list(summary.errors)},
    )


__all__ = [
    "CommandResult",
    "apply_device_config_change",
    "apply_device_enabled",
    "command_claim_audio",
    "command_disconnect",
    "command_pair",
    "command_power_save_toggle",
    "command_reconnect",
    "command_reset_reconnect",
    "command_set_bt_management",
    "command_standby",
    "command_wake",
    "find_client_by_player_id",
]
