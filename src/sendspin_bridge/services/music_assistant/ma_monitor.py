"""
Music Assistant WebSocket monitor.

Maintains a persistent WS connection to the MA server, subscribes to
player_queue_updated and player_updated events, and updates the now-playing
cache in state.py in real time.

Falls back to polling every POLL_INTERVAL seconds if event subscription fails.
Auto-reconnects with exponential backoff on connection loss.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import logging
import re
import time
import urllib.parse as _up
from typing import TYPE_CHECKING

import sendspin_bridge.bridge.state as _state
from sendspin_bridge.services.bluetooth.device_registry import get_device_registry_snapshot
from sendspin_bridge.services.diagnostics.internal_events import DeviceEventType
from sendspin_bridge.services.music_assistant.ma_artwork import build_artwork_proxy_url
from sendspin_bridge.services.music_assistant.ma_dispatch import MessageDispatcher
from sendspin_bridge.services.music_assistant.ma_player_map import learn_ma_player_ids

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

_POLL_INTERVAL = 15  # seconds between queue polls alongside events
#: How long a single request may wait for its answer before we call it lost.
_REQUEST_TIMEOUT_S = 15.0
_GROUPS_REFRESH_INTERVAL = 60  # seconds between syncgroup cache refreshes
_RECONNECT_BASE = 2  # seconds — first reconnect delay
_RECONNECT_MAX = 60  # seconds — max reconnect delay
_STALE_RECONNECT_READY_TIMEOUT = 120.0
_STALE_RECONNECT_READY_POLL_INTERVAL = 0.5
_STALE_RECONNECT_STARTUP_GRACE = 20.0

# The bridge version a player's MA record was registered under. Current
# bridges carry it in the hello's software_version; bridges before the
# per-speaker identity carried it in the product name, which MA files as
# ``model``.
_SOFTWARE_VERSION_RE = re.compile(r"^sendspin-bt-bridge (\S+)")
_LEGACY_PRODUCT_RE = re.compile(r"^Sendspin BT Bridge v(\S+)$")


def _registered_bridge_version(device_info: dict) -> str | None:
    """The bridge version an MA player record names, or None when it names none."""
    match = _SOFTWARE_VERSION_RE.match(str(device_info.get("software_version") or ""))
    if match:
        return match.group(1)
    for key in ("product_name", "model"):
        match = _LEGACY_PRODUCT_RE.match(str(device_info.get(key) or ""))
        if match:
            return match.group(1)
    return None


_STALE_RETRIGGER_POLL_INTERVAL = 10.0
_MEASUREMENT_MODE_TTL_S = 600.0
_TERMINAL_SESSION_STATES = frozenset(
    {"idle", "completed", "cancelled", "canceled", "failed", "error", "stopped", "ended", "finished"}
)


def _active_bridge_clients() -> list:
    """Return the current active bridge clients from the registry snapshot."""
    return get_device_registry_snapshot().active_clients


def _client_ma_identities(client) -> set[str]:
    ids: set[str] = set()
    for attr in ("player_id", "ma_player_id", "sendspin_client_id", "config_id"):
        val = str(getattr(client, attr, "") or "").strip()
        if val:
            ids.add(val)
    player_id = str(getattr(client, "player_id", "") or "").strip()
    if player_id:
        mapped = _state.get_ma_player_id(player_id)
        if mapped:
            ids.add(str(mapped).strip())
    return ids


def _matching_clients_for_ma_ids(target_ids: set[str]) -> list:
    if not target_ids:
        return []
    return [client for client in _active_bridge_clients() if _client_ma_identities(client) & target_ids]


def _extract_session_player_ids(payload: dict) -> set[str]:
    ids: set[str] = set()
    obj_id = payload.get("object_id")
    if isinstance(obj_id, str) and obj_id.strip():
        ids.add(obj_id.strip())
    data = payload.get("data")
    if not isinstance(data, dict):
        return ids
    for key in ("player_id", "syncgroup_id", "group_id"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            ids.add(val.strip())
    for key in ("player_ids", "members", "players"):
        items = data.get(key)
        if isinstance(items, (list, tuple, set)):
            for item in items:
                if isinstance(item, str) and item.strip():
                    ids.add(item.strip())
                elif isinstance(item, dict):
                    for subkey in ("player_id", "id"):
                        subval = item.get(subkey)
                        if isinstance(subval, str) and subval.strip():
                            ids.add(subval.strip())
    return ids


def _session_is_active(data: object) -> bool:
    if not isinstance(data, dict) or not data:
        return False
    active_flag = data.get("active")
    if isinstance(active_flag, bool) and not active_flag:
        return False
    for key in ("state", "status", "phase"):
        val = data.get(key)
        if isinstance(val, str) and val.strip().lower() in _TERMINAL_SESSION_STATES:
            return False
    return True


# MA queue ``state`` strings → MPRIS PlaybackStatus.  Speakers (Bose,
# Sony WH-1000XM, Yandex mini) only render one of {Playing, Paused,
# Stopped}; any other string from MA collapses to Stopped so the display
# doesn't render a blank state on transitions like "buffering".
_MA_STATE_TO_MPRIS = {
    "playing": "Playing",
    "paused": "Paused",
}


def _ma_state_to_mpris_status(state: str | None) -> str:
    return _MA_STATE_TO_MPRIS.get(str(state or "").strip().lower(), "Stopped")


def _build_mpris_metadata(np: dict) -> dict:
    """Translate flat now-playing dict to MPRIS Metadata dict.

    Speakers expect the ``xesam:`` / ``mpris:`` namespaces; without these
    keys the speaker display stays blank even when PlaybackStatus updates.
    """
    md: dict = {}
    track = str(np.get("track") or "").strip()
    if track:
        md["xesam:title"] = track
    artist = str(np.get("artist") or "").strip()
    if artist:
        md["xesam:artist"] = [artist]
    album = str(np.get("album") or "").strip()
    if album:
        md["xesam:album"] = album
    art_url = str(np.get("image_url") or "").strip()
    if art_url:
        md["mpris:artUrl"] = art_url
    duration = np.get("duration") or 0
    try:
        duration_us = int(float(duration) * 1_000_000)
    except (TypeError, ValueError):
        duration_us = 0
    if duration_us > 0:
        md["mpris:length"] = duration_us
    return md


async def push_now_playing_to_mpris(fresh: dict, clients: list, registry) -> None:
    """Forward MA now-playing snapshots to per-device MprisPlayer instances.

    For each entry in *fresh*:
      * If the key matches an MprisPlayer's ``player_id`` (solo case), push
        directly to that player.
      * Otherwise treat the key as a syncgroup_id and push to every
        MprisPlayer attached to a client whose ``status.group_id`` matches.

    Errors per-player are logged at debug and do not stop the overall
    fan-out — one speaker dropping off the bus must not stall updates to
    the rest.
    """
    if not fresh:
        return
    # Pre-compute the syncgroup → [MAC] mapping so we don't walk clients per entry.
    syncgroup_macs: dict[str, list[str]] = {}
    for client in clients:
        bt = getattr(client, "bt_manager", None)
        mac = getattr(bt, "mac_address", None) if bt is not None else None
        if not mac:
            continue
        status = getattr(client, "status", {}) or {}
        gid = status.get("group_id") if isinstance(status, dict) else None
        if gid:
            syncgroup_macs.setdefault(str(gid), []).append(str(mac))

    for key, np in fresh.items():
        if not isinstance(np, dict):
            continue
        status = _ma_state_to_mpris_status(np.get("state"))
        metadata = _build_mpris_metadata(np)

        targets: list = []
        solo = registry.get_by_player_id(str(key)) if hasattr(registry, "get_by_player_id") else None
        if solo is not None:
            targets.append(solo)
        else:
            for mac in syncgroup_macs.get(str(key), []):
                player = registry.get(mac)
                if player is not None:
                    targets.append(player)

        for player in targets:
            try:
                await player.set_playback_status(status)
            except Exception as exc:
                logger.debug("MPRIS set_playback_status for %s failed: %s", player.mac, exc)
            if metadata:
                try:
                    await player.set_metadata(metadata)
                except Exception as exc:
                    logger.debug("MPRIS set_metadata for %s failed: %s", player.mac, exc)


def solo_queue_candidates(player_id: str | None) -> list[str]:
    """Return ordered MA solo queue IDs, the learned one first.

    Music Assistant numbers its own players, so the id a queue command has to
    carry is the one MA published for us — looked up in the cache the monitor
    fills from ``players/all``.  The derived forms below are what older
    servers used and stay as a fallback for them; on a current server they
    address a queue that does not exist.
    """
    raw_player_id = str(player_id or "").strip()
    if not raw_player_id:
        return []

    if raw_player_id.startswith(("media_player.", "ma_", "syncgroup_")):
        return [raw_player_id]

    candidates: list[str] = []
    learned = _state.get_ma_player_id(raw_player_id)
    if learned:
        candidates.append(learned)

    legacy_queue_id = "up" + raw_player_id.replace("-", "")
    derived = (
        [raw_player_id, legacy_queue_id] if raw_player_id.startswith("sendspin-") else [legacy_queue_id, raw_player_id]
    )
    for candidate in derived:
        if candidate not in candidates:
            candidates.append(candidate)
    return candidates


class _AuthFailed(Exception):
    """Raised when MA WebSocket authentication fails."""


def _build_queue_item_summary(item: dict) -> dict[str, str]:
    """Return compact track metadata for a queue item."""
    if not isinstance(item, dict):
        return {}
    media_item = item.get("media_item") or {}
    artists = media_item.get("artists") or []
    artist = artists[0].get("name", "") if artists else ""
    album_obj = media_item.get("album") or {}
    album = album_obj.get("name", "") if isinstance(album_obj, dict) else ""
    track = media_item.get("name") or item.get("name", "")
    if not track:
        return {}
    return {
        "track": track,
        "artist": artist,
        "album": album,
    }


def _build_queue_neighbors(queue: dict) -> tuple[dict[str, str], dict[str, str]]:
    """Return previous/next queue item summaries when available."""
    previous_item = queue.get("previous_item") or {}
    next_item = queue.get("next_item") or {}
    items = queue.get("items")
    if isinstance(items, list):
        current_index = queue.get("current_index", 0)
        if not previous_item and isinstance(current_index, int) and current_index > 0:
            previous_item = items[current_index - 1] if current_index - 1 < len(items) else {}
        if not next_item and isinstance(current_index, int) and current_index + 1 < len(items):
            next_item = items[current_index + 1]
    return _build_queue_item_summary(previous_item), _build_queue_item_summary(next_item)


def _set_queue_neighbor(result: dict, prefix: str, item: dict[str, str]) -> None:
    """Store queue-neighbor summary on the now-playing payload."""
    if not item:
        return
    result[f"{prefix}_track"] = item["track"]
    result[f"{prefix}_artist"] = item["artist"]
    result[f"{prefix}_album"] = item["album"]


async def _hydrate_missing_queue_neighbors(
    fetch_items: Callable[[str, int, int], Awaitable[list[dict]]],
    queue: dict,
    result: dict,
) -> None:
    """Fetch missing previous/next queue items when player_queues/all omits them."""
    queue_id = queue.get("queue_id", "")
    current_index = queue.get("current_index")
    queue_total = result.get("queue_total")
    if not queue_id or not isinstance(current_index, int):
        return

    if not result.get("prev_track") and current_index > 0:
        prev_items = await fetch_items(queue_id, 1, current_index - 1)
        if prev_items:
            _set_queue_neighbor(result, "prev", _build_queue_item_summary(prev_items[0]))

    if (
        not result.get("next_track")
        and isinstance(queue_total, int)
        and queue_total > 0
        and current_index + 1 < queue_total
    ):
        next_items = await fetch_items(queue_id, 1, current_index + 1)
        if next_items:
            _set_queue_neighbor(result, "next", _build_queue_item_summary(next_items[0]))


def _build_imageproxy_url(path: str, provider: str) -> str:
    """Build an MA ``/imageproxy`` URL from a raw media path and provider ID."""
    ma_url, _ = _state.get_ma_api_credentials()
    if not ma_url:
        return path  # fall back to raw path; proxy will try urljoin
    params = _up.urlencode(
        {"path": path, "provider": provider, "size": "256"},
        quote_via=_up.quote,
    )
    return f"{ma_url.rstrip('/')}/imageproxy?{params}"


def _build_now_playing(queue: dict) -> dict:
    """Extract now-playing metadata from a player_queues/all queue entry."""
    ci = queue.get("current_item") or {}
    mi = ci.get("media_item") or {}
    artists = mi.get("artists") or []
    artist = artists[0].get("name", "") if artists else ""
    album_obj = mi.get("album") or {}
    album = album_obj.get("name", "") if isinstance(album_obj, dict) else ""

    # Album art: try metadata → provider_mappings thumbnail
    image_url = ""
    metadata = mi.get("metadata") or {}
    images = metadata.get("images") or []
    if images:
        img = images[0]
        img_path = img.get("path", "")
        if img_path:
            if img_path.startswith(("http://", "https://")):
                image_url = img_path
            else:
                image_url = _build_imageproxy_url(img_path, img.get("provider", ""))
    if not image_url:
        for pm in mi.get("provider_mappings") or []:
            if pm.get("thumbnail_url"):
                image_url = pm["thumbnail_url"]
                break

    previous_item, next_item = _build_queue_neighbors(queue)
    queue_items = queue.get("items")
    queue_total = len(queue_items) if isinstance(queue_items, list) else queue.get("items", 0)

    result = {
        "connected": True,
        "state": queue.get("state", "idle"),
        "track": mi.get("name") or ci.get("name", ""),
        "artist": artist,
        "album": album,
        "image_url": build_artwork_proxy_url(image_url),
        "elapsed": queue.get("elapsed_time", 0),
        "elapsed_updated_at": queue.get("elapsed_time_last_updated", time.time()),
        "duration": mi.get("duration") or 0,
        "shuffle": queue.get("shuffle_enabled", False),
        "repeat": queue.get("repeat_mode", "off"),
        "queue_index": queue.get("current_index", 0),
        "queue_total": queue_total,
        "syncgroup_id": queue.get("queue_id", ""),
    }
    _set_queue_neighbor(result, "prev", previous_item)
    _set_queue_neighbor(result, "next", next_item)
    # Enrich with syncgroup name from state
    syncgroup_id = result["syncgroup_id"]
    if syncgroup_id:
        for g in _state.get_ma_groups():
            if g["id"] == syncgroup_id:
                result["syncgroup_name"] = g.get("name", "")
                break
    return result


async def _find_syncgroup_queues(queues: list[dict]) -> list[dict]:
    """Return all queue entries for known MA syncgroups.

    Includes groups discovered via API *and* group_ids reported live by Sendspin devices.
    """
    groups = _state.get_ma_groups()
    group_ids = {g["id"] for g in groups}
    # Also include any group_id reported by Sendspin-connected bridge devices
    for client in _active_bridge_clients():
        gid = client.status.get("group_id") if hasattr(client, "status") else None
        if gid:
            group_ids.add(gid)
    result = [q for q in queues if q.get("queue_id") in group_ids and q.get("active")]
    if not result:
        result = [q for q in queues if q.get("queue_id") in group_ids]
    return result


def _find_solo_player_queues(queues: list[dict]) -> list[tuple[str, dict]]:
    """Return (player_id, queue) pairs for ungrouped bridge clients with their own MA queue."""
    groups = _state.get_ma_groups()
    group_ids = {g["id"] for g in groups}
    result = []
    for client in _active_bridge_clients():
        pid = getattr(client, "player_id", "")
        if not pid or pid in group_ids:
            continue  # already handled as syncgroup member
        queue_candidates = set(solo_queue_candidates(pid))
        for q in queues:
            qid = q.get("queue_id", "")
            if qid in queue_candidates:
                result.append((pid, q))
                break
    return result


async def _send(ws, msg_id: int, command: str, args: dict) -> None:
    await ws.send(json.dumps({"command": command, "args": args, "message_id": msg_id}))


async def _recv(ws, timeout: float = 10.0) -> dict:
    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
    return json.loads(raw)


class MaMonitor:
    """Persistent MA WebSocket monitor task."""

    def __init__(self, ma_url: str, ma_token: str) -> None:
        self._url = ""
        self._token = ""
        self._ws_url = "/ws"
        self._apply_credentials(ma_url, ma_token)
        self._running = False
        self._msg_id = itertools.count(1)
        self._cmd_queue: asyncio.Queue[tuple[str, dict, asyncio.Future]] = asyncio.Queue()
        self._ws = None  # current websocket, set while connected
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pending_queue_refresh = False
        self._pending_groups_refresh = False
        self._pending_room_correction_events: list[dict] = []
        self._wake_event = asyncio.Event()
        # Set when new credentials arrive: cuts the reconnect backoff short.
        self._credentials_changed = asyncio.Event()
        self._consecutive_auth_failures = 0
        self._background_tasks: set[asyncio.Task] = set()
        self._pending_stale_reconnects: set[str] = set()

    def _next_id(self) -> int:
        return next(self._msg_id)

    def _apply_credentials(self, ma_url: str, ma_token: str) -> None:
        normalized_url = str(ma_url or "").strip()
        if normalized_url and "://" not in normalized_url:
            normalized_url = f"http://{normalized_url}"
        self._url = normalized_url
        self._token = str(ma_token or "").strip()
        self._ws_url = normalized_url.replace("http://", "ws://").replace("https://", "wss://") + "/ws"

    def _track_background_task(self, task: asyncio.Task) -> None:
        """Keep a strong reference to a background task and log its failures."""
        self._background_tasks.add(task)

        def _on_done(done: asyncio.Task) -> None:
            self._background_tasks.discard(done)
            if done.cancelled():
                return
            try:
                exc = done.exception()
            except Exception as task_exc:  # pragma: no cover - ultra-defensive
                logger.debug("MA monitor background task inspection failed: %s", task_exc)
                return
            if exc:
                logger.debug("MA monitor background task failed: %s", exc)

        task.add_done_callback(_on_done)

    def _schedule_stale_player_reconnect(
        self,
        matched_client,
        *,
        display_name: str,
        product_name: str,
        manufacturer: str,
        expected_product: str,
        expected_host: str,
    ) -> None:
        """Defer reconnect until the player subprocess is actually ready."""
        player_key = str(
            getattr(matched_client, "player_id", "")
            or getattr(matched_client, "player_name", "")
            or display_name
            or "unknown"
        )
        if player_key in self._pending_stale_reconnects:
            logger.debug("MA: stale metadata reconnect for '%s' already pending", display_name)
            return

        self._pending_stale_reconnects.add(player_key)

        async def _wait_and_reconnect() -> None:
            try:
                deadline = time.monotonic() + _STALE_RECONNECT_READY_TIMEOUT
                ready_since: float | None = None
                while self._running and time.monotonic() < deadline:
                    if matched_client.status.get("playing"):
                        logger.info(
                            "MA: player '%s' stale metadata reconnect skipped after startup because playback began",
                            display_name,
                        )
                        return
                    if matched_client.is_running() and matched_client.status.get("server_connected"):
                        if ready_since is None:
                            ready_since = time.monotonic()
                        if time.monotonic() - ready_since >= _STALE_RECONNECT_STARTUP_GRACE:
                            logger.info(
                                "MA: player '%s' still has stale device_info (product='%s' expected='%s', "
                                "host='%s' expected='%s') — reconnecting after startup grace",
                                display_name,
                                product_name,
                                expected_product,
                                manufacturer,
                                expected_host,
                            )
                            await matched_client.send_reconnect()
                            return
                    else:
                        ready_since = None
                    await asyncio.sleep(_STALE_RECONNECT_READY_POLL_INTERVAL)

                logger.info(
                    "MA: player '%s' stale metadata reconnect timed out — spawning retrigger task",
                    display_name,
                )
                self._track_background_task(asyncio.create_task(_retrigger_on_connect()))
            finally:
                self._pending_stale_reconnects.discard(player_key)

        async def _retrigger_on_connect() -> None:
            """Poll until the player becomes ready, then fire the stale reconnect."""
            while self._running:
                if matched_client.status.get("playing"):
                    logger.info(
                        "MA: player '%s' stale retrigger skipped — playback began",
                        display_name,
                    )
                    return
                if matched_client.is_running() and matched_client.status.get("server_connected"):
                    logger.info(
                        "MA: player '%s' became ready after initial timeout — reconnecting for stale metadata",
                        display_name,
                    )
                    await matched_client.send_reconnect()
                    return
                await asyncio.sleep(_STALE_RETRIGGER_POLL_INTERVAL)

        self._track_background_task(asyncio.create_task(_wait_and_reconnect()))

    def is_connected(self) -> bool:
        """Return True when the persistent MA monitor WS is available."""
        return self._running and self._ws is not None

    async def reload_credentials(self, ma_url: str, ma_token: str) -> None:
        """Reconnect the active monitor with new MA credentials without restarting the bridge."""
        self._apply_credentials(ma_url, ma_token)
        self._pending_queue_refresh = True
        self._pending_groups_refresh = True
        self._credentials_changed.set()
        self._wake_event.set()
        ws = self._ws
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.close()

    def _defer_incoming_event(self, event: str) -> None:
        """Remember interleaved MA events so they can be processed after command ack."""
        if event == "player_queue_updated":
            self._pending_queue_refresh = True
        elif event == "player_updated":
            self._pending_groups_refresh = True

    def _defer_incoming_event_message(self, message: dict) -> None:
        """Queue interleaved event payloads that carry session state."""
        if message.get("event") == "room_correction_session_updated":
            self._pending_room_correction_events.append(message)

    async def _handle_room_correction_event(self, msg: dict) -> None:
        """Freeze or thaw playout loops while an MA Room Correction session runs."""
        active = _session_is_active(msg.get("data"))
        target_ids = _extract_session_player_ids(msg)
        if target_ids:
            clients = _matching_clients_for_ma_ids(target_ids)
        elif not active:
            clients = [c for c in _active_bridge_clients() if getattr(c, "measurement_mode", False)]
        else:
            clients = []
        for client in clients:
            setter = getattr(client, "set_measurement_mode", None)
            if not callable(setter):
                continue
            with contextlib.suppress(Exception):
                if active:
                    await setter(True, ttl_s=_MEASUREMENT_MODE_TTL_S)
                else:
                    await setter(False)

    async def _clear_measurement_modes(self) -> None:
        """Exit measurement mode on any active bridge clients after MA disconnect."""
        for client in _active_bridge_clients():
            if not getattr(client, "measurement_mode", False):
                continue
            setter = getattr(client, "set_measurement_mode", None)
            if callable(setter):
                with contextlib.suppress(Exception):
                    await setter(False)

    async def _flush_deferred_updates(self, ws) -> None:
        """Process interleaved events after the current command round-trip finishes."""
        pending_rc = getattr(self, "_pending_room_correction_events", None)
        if pending_rc:
            events = list(pending_rc)
            pending_rc.clear()
            for evt in events:
                await self._handle_room_correction_event(evt)
        if self._pending_queue_refresh:
            self._pending_queue_refresh = False
            logger.debug("MA monitor: flushing deferred queue refresh")
            await self._poll_queues(ws)
        if self._pending_groups_refresh:
            self._pending_groups_refresh = False
            logger.debug("MA monitor: flushing deferred groups refresh")
            await self._refresh_groups_via_ws(ws)

    @staticmethod
    def _detect_ha_addon(server_info: dict) -> None:
        """Auto-set MA_AUTH_PROVIDER=ha when MA reports homeassistant_addon."""
        try:
            is_addon = server_info.get("server_info", server_info).get("homeassistant_addon")
            if not is_addon:
                return
            from sendspin_bridge.config import load_config, update_config

            cfg = load_config()
            if cfg.get("MA_AUTH_PROVIDER") == "ha":
                return
            logger.info("MA is running as HA addon — setting MA_AUTH_PROVIDER=ha")
            update_config(lambda c: c.__setitem__("MA_AUTH_PROVIDER", "ha"))
        except Exception:
            logger.debug("Failed to detect HA addon from server_info", exc_info=True)

    async def execute_cmd(self, command: str, args: dict) -> dict:
        """Send a command through the persistent WS. Returns response or raises."""
        if not self._running or self._ws is None:
            raise RuntimeError("Monitor not connected")
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        await self._cmd_queue.put((command, args, fut))
        self._wake_event.set()
        return await asyncio.wait_for(fut, timeout=3.0)

    async def request_queue_refresh(self, syncgroup_id: str | None = None) -> bool:
        """Wake the monitor and refresh queue state as soon as possible."""
        if not self._running or self._ws is None:
            return False
        if syncgroup_id:
            logger.debug("MA monitor: fast queue refresh requested for %s", syncgroup_id)
        self._pending_queue_refresh = True
        self._wake_event.set()
        return True

    async def _drain_cmd_queue(self, ws) -> None:
        """Process any pending commands from the command queue."""
        while not self._cmd_queue.empty():
            try:
                command, args, fut = self._cmd_queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            try:
                # The same routed round-trip every other caller uses: the wait
                # ends on the answer or the timeout, not after ten messages.
                resp = await self._request_command(ws, command, args, flush=False)
                if not fut.done():
                    if resp:
                        fut.set_result(resp)
                    else:
                        fut.set_exception(TimeoutError(f"No answer to {command}"))
            except Exception as e:
                if not fut.done():
                    fut.set_exception(e)

    async def _process_local_work(self, ws) -> None:
        """Handle queued commands and deferred refreshes immediately."""
        await self._drain_cmd_queue(ws)
        await self._flush_deferred_updates(ws)

    async def _send_queue_cmd(self, ws, command: str, args: dict) -> dict:
        return await self._request_command(ws, command, args)

    async def _request_command(
        self,
        ws,
        command: str,
        args: dict,
        *,
        timeout: float = _REQUEST_TIMEOUT_S,
        flush: bool = True,
    ) -> dict:
        """Send a WS command and return its answer.

        The wait ends on the answer or on *timeout* — never on a number of
        intervening messages.  This used to read at most ten and give up,
        which a household with several speakers can exceed between a command
        and its acknowledgement: the bridge then reported a command as failed
        that the server had carried out.
        """
        dispatcher = MessageDispatcher(
            lambda: _recv(ws, timeout=timeout),
            on_event=self._defer_incoming_event,
            on_event_message=self._defer_incoming_event_message,
        )
        mid = self._next_id()
        try:
            response = await dispatcher.request(
                lambda _key: _send(ws, mid, command, args),
                message_id=mid,
                timeout=timeout,
                pump=True,
            )
        except TimeoutError:
            logger.warning("No answer to %s within %.0fs", command, timeout)
            response = {}
        if flush:
            # The refreshers below are themselves what a flush runs; asking
            # for one from inside them would call them again.
            await self._flush_deferred_updates(ws)
        return response

    async def _fetch_queue_items(self, ws, queue_id: str, limit: int = 1, offset: int = 0) -> list[dict]:
        """Fetch a slice of queue items for a queue via MA WebSocket API."""
        if not queue_id or limit < 1 or offset < 0:
            return []
        resp = await self._request_command(
            ws,
            "player_queues/items",
            {"queue_id": queue_id, "limit": limit, "offset": offset},
            flush=False,
        )
        result = resp.get("result")
        return result if isinstance(result, list) else []

    async def _refresh_stale_player_metadata(self, ws) -> None:
        """Reconnect players whose MA record was registered by another bridge version.

        If MA has stale metadata (e.g. after a version upgrade) and the player
        is not actively playing, trigger a sendspin reconnect so the subprocess
        sends a fresh client_hello. Only a record that names a different bridge
        version is stale: the hello advertises the speaker's own name and
        vendor, so those fields say nothing about the bridge, and a record that
        names no version cannot be shown to be out of date (#477).
        """
        from sendspin_bridge.config import VERSION

        expected_product = f"Sendspin BT Bridge v{VERSION}"

        # Fetch all players from MA
        mid = self._next_id()
        await _send(ws, mid, "players/all", {})
        players: list[dict] = []
        for _ in range(30):
            try:
                resp = await _recv(ws, timeout=10.0)
            except Exception:
                break
            if str(resp.get("message_id")) == str(mid):
                players = resp.get("result") or []
                break
            evt = resp.get("event")
            if evt:
                logger.debug("MA monitor: interleaved event '%s' during metadata refresh", evt)
                self._defer_incoming_event(evt)
            else:
                logger.debug("MA monitor: non-matching msg (id=%s) during metadata refresh", resp.get("message_id"))

        if not players:
            return

        # Build bridge player lookup by name (lowercase)
        bridge_clients = {getattr(c, "player_name", "").lower(): c for c in _active_bridge_clients()}

        for p in players:
            pname = (p.get("display_name") or p.get("name") or "").lower()
            display_name = p.get("display_name") or p.get("name") or ""
            matched_client = None
            for bname, c in bridge_clients.items():
                if bname and (bname in pname or pname in bname):
                    matched_client = c
                    break
            if matched_client is None:
                continue

            device_info = p.get("device_info") or {}
            registered_version = _registered_bridge_version(device_info)
            if registered_version is None or registered_version == VERSION:
                continue  # current, or nothing to compare against
            product_name = f"Sendspin BT Bridge v{registered_version}"
            manufacturer = str(device_info.get("manufacturer") or "")
            expected_host = manufacturer

            # Stale — only reconnect if player is not actively playing
            if matched_client.status.get("playing"):
                logger.info(
                    "MA: player '%s' has stale device_info (product='%s', host='%s') — skipping reconnect (playing)",
                    display_name,
                    product_name,
                    manufacturer,
                )
                continue

            if not matched_client.is_running() or not matched_client.status.get("server_connected"):
                logger.info(
                    "MA: player '%s' has stale device_info (product='%s' expected='%s', "
                    "host='%s' expected='%s') — deferring reconnect until player startup completes",
                    display_name,
                    product_name,
                    expected_product,
                    manufacturer,
                    expected_host,
                )
                self._schedule_stale_player_reconnect(
                    matched_client,
                    display_name=display_name,
                    product_name=product_name,
                    manufacturer=manufacturer,
                    expected_product=expected_product,
                    expected_host=expected_host,
                )
                continue

            logger.info(
                "MA: player '%s' has stale device_info (product='%s' expected='%s', "
                "host='%s' expected='%s') — triggering reconnect",
                display_name,
                product_name,
                expected_product,
                manufacturer,
                expected_host,
            )
            self._track_background_task(asyncio.create_task(matched_client.send_reconnect()))

    async def _refresh_groups_via_ws(self, ws) -> None:
        """Fetch players/all via WS and rebuild the syncgroup cache in state."""
        from sendspin_bridge.services.music_assistant.ma_client import sync_group_members

        try:
            resp = await self._request_command(ws, "players/all", {}, flush=False)
            players = resp.get("result") or []
            if not players:
                return

            id_to_name: dict[str, str] = {
                p["player_id"]: (p.get("display_name") or p.get("name") or "") for p in players
            }
            all_groups: list[dict] = []
            id_map: dict[str, dict] = {}

            clients = _active_bridge_clients()
            bridge_info = [
                {
                    "player_id": getattr(c, "player_id", ""),
                    "player_name": getattr(c, "player_name", ""),
                    "client_id": getattr(c, "sendspin_client_id", None) or "",
                }
                for c in clients
                if getattr(c, "player_id", "")
            ]

            # The same answer says which MA player fronts each of our
            # speakers.  Without it a queue command for an ungrouped speaker
            # is aimed at an id MA does not have.
            learned_ids = learn_ma_player_ids(players, bridge_info)
            _state.set_ma_player_ids(learned_ids)

            member_set_by_group: dict[str, set[str]] = {}

            for p in players:
                if p.get("type") != "group" or p.get("provider") != "sync_group":
                    continue
                sg_id = p["player_id"]
                sg_name = p.get("display_name") or p.get("name") or sg_id
                raw_members = p.get("group_members") or []
                member_ids = set(raw_members)
                member_set_by_group[sg_id] = member_ids
                members = sync_group_members(raw_members, players)
                all_groups.append({"id": sg_id, "name": sg_name, "members": members})
                sg_info = {"id": sg_id, "name": sg_name}
                for bp in bridge_info:
                    pid = bp["player_id"]
                    # Sync groups list MA's own player ids as members.
                    in_group = pid in member_ids or learned_ids.get(pid) in member_ids
                    if in_group and pid not in id_map:
                        id_map[pid] = sg_info

            # Fallback: fuzzy name matching for unmatched bridge players
            if bridge_info and all_groups:
                member_names_by_group: dict[str, set[str]] = {}
                for sg_id, mids in member_set_by_group.items():
                    member_names_by_group[sg_id] = {id_to_name.get(mid_m, "").lower() for mid_m in mids}
                for bp in bridge_info:
                    pid = bp["player_id"]
                    if pid in id_map:
                        continue
                    bname = bp["player_name"]
                    if not bname:
                        continue
                    b = bname.lower()
                    for g in all_groups:
                        mn_set = member_names_by_group.get(g["id"], set())
                        if any(b in mn or mn in b for mn in mn_set if mn):
                            id_map[pid] = {"id": g["id"], "name": g["name"]}
                            break

            _state.set_ma_groups(id_map, all_groups)
        except Exception as exc:
            logger.debug("MA monitor groups refresh error: %s", exc)

    async def _connect_and_run(self) -> None:
        """Single connection session: auth, subscribe events, poll loop."""
        # Re-read credentials from state — they may have been updated by
        # silent auth or manual login since the monitor was created.
        fresh_url, fresh_token = _state.get_ma_api_credentials()
        if fresh_url and fresh_token:
            self._token = fresh_token
            _url = fresh_url.strip()
            if _url and "://" not in _url:
                _url = f"http://{_url}"
            self._url = _url
            self._ws_url = _url.replace("http://", "ws://").replace("https://", "wss://") + "/ws"

        try:
            import websockets

            try:
                from websockets.asyncio.client import connect as _ws_connect
            except ImportError:
                _ws_connect = websockets.connect  # type: ignore[attr-defined,misc]
        except ImportError:
            logger.warning("websockets not installed — MA monitor disabled")
            return

        _ws_kw: dict = {"proxy": None} if int(websockets.__version__.split(".")[0]) >= 15 else {}
        async with _ws_connect(self._ws_url, **_ws_kw) as ws:
            # Server info
            server_info = await _recv(ws, timeout=10.0)
            # ``_detect_ha_addon`` may read + rewrite config.json — run its
            # blocking file I/O off the loop during the handshake.
            await asyncio.get_running_loop().run_in_executor(None, self._detect_ha_addon, server_info)
            # Cache MA server version + banner-line it into the runtime
            # log so operators can grep one line for "what MA build
            # are we talking to".  Mirrors the entrypoint banner's
            # format (which can't include the version because it runs
            # before the WS handshake).  Issue #190 was slowed by not
            # knowing which MA build the reporter ran.
            si = server_info.get("server_info", server_info)
            _ma_ver = si.get("server_version", "")
            _ma_schema = si.get("schema_version", "")
            if _ma_ver:
                _state.set_ma_server_version(_ma_ver)
                logger.info(
                    "MA server: version=%s schema=%s url=%s",
                    _ma_ver,
                    _ma_schema or "?",
                    self._ws_url,
                )

            # Auth
            mid = self._next_id()
            await _send(ws, mid, "auth", {"token": self._token})
            auth_resp = await _recv(ws, timeout=10.0)
            if not auth_resp.get("result", {}).get("authenticated"):
                logger.warning(
                    "MA monitor: authentication failed — token invalid or expired. "
                    "Reconfigure via web UI → Music Assistant section (login or paste new token)"
                )
                _state.set_ma_connected(False)
                raise _AuthFailed("check MA_API_TOKEN")

            logger.info("MA monitor: connected and authenticated")
            self._consecutive_auth_failures = 0
            _state.set_ma_connected(True)
            self._ws = ws  # type: ignore[assignment]

            try:
                await self._prime_session(ws)

                # Music Assistant sends its events to every authenticated
                # client; it has no subscribe command (asking for one only
                # logged "Invalid command: subscribe_events" on its side).
                await self._event_loop(ws)
            finally:
                self._cancel_pending_cmd_futures()
                self._ws = None

    async def _prime_session(self, ws) -> None:
        """Everything a fresh connection needs before it starts listening.

        The player map is learned here rather than waiting for the sixty-second
        refresh timer: until it exists, a queue command for a speaker in no
        sync group is aimed at an id no current server knows, and the first
        queue poll cannot recognise that speaker's queue either.  A server
        that will not answer costs us the map, not the session.
        """
        await self._refresh_stale_player_metadata(ws)
        try:
            await self._refresh_groups_via_ws(ws)
        except Exception as exc:
            logger.debug("MA monitor: could not learn players at connect: %s", exc)
        await self._poll_queues(ws)

    async def _poll_queues(self, ws) -> None:
        """Fetch player_queues/all and update now-playing cache per syncgroup and solo player."""
        try:
            resp = await self._request_command(ws, "player_queues/all", {}, flush=False)
            queues = resp.get("result") or []
            fresh: dict[str, dict] = {}

            async def fetch_items(queue_id: str, limit: int = 1, offset: int = 0) -> list[dict]:
                return await self._fetch_queue_items(ws, queue_id, limit=limit, offset=offset)

            # Syncgroup players
            syncgroup_queues = await _find_syncgroup_queues(queues)
            for q in syncgroup_queues:
                np = _build_now_playing(q)
                await _hydrate_missing_queue_neighbors(fetch_items, q, np)
                fresh[np["syncgroup_id"]] = np
            # Solo (ungrouped) players — keyed by their own player_id
            for player_id, q in _find_solo_player_queues(queues):
                np = _build_now_playing(q)
                await _hydrate_missing_queue_neighbors(fetch_items, q, np)
                np["syncgroup_id"] = player_id
                fresh[player_id] = np
            # Atomically replace to clear stale entries.  An answer with
            # no queues in it is an answer: a speaker whose queue was
            # removed used to keep reporting the queue it once had,
            # because the cache was only replaced when there was
            # something to put in it.
            _state.replace_ma_now_playing(fresh)
            if fresh:
                # Reverse-bridge: push playback state to per-device MprisPlayer
                # so AVRCP-capable speakers (Bose, Sony WH-1000XM, Yandex
                # mini) reflect MA's now-playing on their display/LEDs.
                # Best-effort — failures here must not stop polling.
                try:
                    from sendspin_bridge.services.audio.mpris_player import get_registry as _get_mpris_registry

                    await push_now_playing_to_mpris(
                        fresh,
                        _active_bridge_clients(),
                        _get_mpris_registry(),
                    )
                except Exception as exc:
                    logger.debug("MPRIS reverse-push failed: %s", exc)
            return
        except Exception as exc:
            logger.debug("MA monitor poll error: %s", exc)

    async def _event_loop(self, ws) -> None:
        """Process incoming MA events until connection drops."""
        _poll_deadline = time.monotonic() + _POLL_INTERVAL
        _groups_deadline = time.monotonic() + _GROUPS_REFRESH_INTERVAL
        while self._running:
            try:
                await self._process_local_work(ws)

                now = time.monotonic()
                next_deadline = min(_poll_deadline, _groups_deadline)
                timeout = max(0.5, next_deadline - now)

                recv_task = asyncio.create_task(ws.recv())
                wake_task = asyncio.create_task(self._wake_event.wait())
                timer_task = asyncio.create_task(asyncio.sleep(timeout))
                all_tasks = {recv_task, wake_task, timer_task}
                try:
                    done, pending = await asyncio.wait(
                        all_tasks,
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for task in pending:
                        task.cancel()
                    if pending:
                        await asyncio.gather(*pending, return_exceptions=True)
                except BaseException:
                    for t in all_tasks:
                        t.cancel()
                    await asyncio.gather(*all_tasks, return_exceptions=True)
                    raise

                # C1: Check recv_task first to avoid dropping messages
                # when both recv_task and wake_task complete simultaneously
                if recv_task in done:
                    msg = recv_task.result()
                    data = json.loads(msg)
                    event = data.get("event")
                    if event == "player_queue_updated":
                        self._defer_incoming_event(event)
                        await self._flush_deferred_updates(ws)
                        _poll_deadline = time.monotonic() + _POLL_INTERVAL
                    elif event == "player_updated":
                        self._defer_incoming_event(event)
                        await self._flush_deferred_updates(ws)
                        _groups_deadline = time.monotonic() + _GROUPS_REFRESH_INTERVAL
                    elif event == "room_correction_session_updated":
                        await self._handle_room_correction_event(data)

                if wake_task in done:
                    self._wake_event.clear()
                    await self._process_local_work(ws)

                if timer_task in done:
                    now = time.monotonic()
                    if now >= _poll_deadline:
                        await self._poll_queues(ws)
                        _poll_deadline = time.monotonic() + _POLL_INTERVAL
                    if now >= _groups_deadline:
                        await self._refresh_groups_via_ws(ws)
                        _groups_deadline = time.monotonic() + _GROUPS_REFRESH_INTERVAL
            except Exception as exc:
                logger.debug("MA monitor event error: %s", exc)
                raise  # bubble up to reconnect loop

    def _cancel_pending_cmd_futures(self) -> None:
        """Fail any pending command futures still in the queue."""
        while not self._cmd_queue.empty():
            try:
                _, _, fut = self._cmd_queue.get_nowait()
                if not fut.done():
                    fut.set_exception(RuntimeError("MA monitor disconnected"))
            except asyncio.QueueEmpty:
                break

    async def run(self) -> None:
        """Main entry point — reconnect loop with exponential backoff."""
        self._running = True
        self._loop = asyncio.get_running_loop()
        delay = _RECONNECT_BASE
        _prev_token = self._token
        while self._running:
            disconnect_error = "connection lost"
            # This attempt uses whatever credentials are current; only a
            # reload that lands after it should cut the next backoff short.
            self._credentials_changed.clear()
            try:
                await self._connect_and_run()
                delay = _RECONNECT_BASE  # reset on successful connection
            except _AuthFailed:
                self._consecutive_auth_failures += 1
                disconnect_error = "auth failed"
                if self._consecutive_auth_failures >= 5:
                    logger.error(
                        "MA monitor: %d consecutive auth failures — please reconfigure MA token via web UI",
                        self._consecutive_auth_failures,
                    )
                else:
                    logger.warning(
                        "MA monitor: auth failed (%d consecutive) — reconnecting in %ds",
                        self._consecutive_auth_failures,
                        delay,
                    )
            except Exception as exc:
                disconnect_error = str(exc)
                logger.warning("MA monitor disconnected: %s — reconnecting in %ds", exc, delay)
            self._ws = None
            self._cancel_pending_cmd_futures()
            _state.set_ma_connected(False)
            _state.mark_ma_now_playing_stale(disconnect_error)
            await self._clear_measurement_modes()
            for client in _active_bridge_clients():
                player_id = str(getattr(client, "player_id", "") or "").strip()
                if player_id:
                    _state.publish_device_event(
                        player_id,
                        DeviceEventType.MA_MONITOR_STALE,
                        level="warning",
                        message=f"MA monitor disconnected: {disconnect_error}",
                        details={"error": disconnect_error},
                    )
            if not self._running:
                break
            # Sit out the backoff, unless new credentials arrive: an operator
            # who just signed in again should not wait out a minute that was
            # earned by the old token.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._credentials_changed.wait(), timeout=delay)
            if self._credentials_changed.is_set():
                self._credentials_changed.clear()
                self._consecutive_auth_failures = 0
                delay = _RECONNECT_BASE
                _prev_token = self._token
                continue
            # Reset backoff if credentials changed (e.g. silent auth obtained new token)
            _, fresh_token = _state.get_ma_api_credentials()
            if fresh_token and fresh_token != _prev_token:
                delay = _RECONNECT_BASE
                _prev_token = fresh_token
            else:
                delay = min(delay * 2, _RECONNECT_MAX)

    def stop(self) -> None:
        self._running = False
        ws = self._ws
        if ws:
            loop = self._loop
            if loop:
                try:
                    asyncio.run_coroutine_threadsafe(ws.close(), loop)
                except (RuntimeError, OSError) as exc:
                    logger.debug("MA monitor ws.close() failed: %s", exc)


# ---------------------------------------------------------------------------
# Module-level singleton access for send_queue_cmd from Flask routes
# ---------------------------------------------------------------------------
_monitor_instance: MaMonitor | None = None
# The task of a monitor started *after* boot (credentials pasted or signed in
# later). The boot-time task belongs to the orchestrator's runtime set.
_monitor_task: asyncio.Task[None] | None = None


def get_monitor() -> MaMonitor | None:
    return _monitor_instance


def start_monitor(ma_url: str, ma_token: str) -> MaMonitor:
    """Create and return a MaMonitor instance (caller must schedule .run() as asyncio task)."""
    global _monitor_instance
    _monitor_instance = MaMonitor(ma_url, ma_token)
    return _monitor_instance


def ensure_monitor_started(loop: asyncio.AbstractEventLoop | None, ma_url: str, ma_token: str) -> bool:
    """Reload the monitor's credentials, starting it when the bridge booted without them.

    The websocket monitor is created during startup only, so a token saved
    later left the header saying "not connected" until a restart: the reload
    path found no monitor and did nothing. Returns ``True`` when a monitor is
    running or was just started.
    """
    global _monitor_task
    if _monitor_instance is not None:
        return reload_monitor_credentials(loop, ma_url, ma_token)
    if loop is None:
        logger.debug("Cannot start the MA monitor: no running loop")
        return False

    def _start() -> None:
        global _monitor_task
        _monitor_task = asyncio.ensure_future(start_monitor(ma_url, ma_token).run())
        logger.info("MA monitor started after credentials were saved")

    try:
        loop.call_soon_threadsafe(_start)
    except Exception:
        logger.debug("Could not start the MA monitor", exc_info=True)
        return False
    return True


def stop_monitor() -> None:
    """Cancel a monitor this module started after boot (shutdown)."""
    global _monitor_task
    task = _monitor_task
    _monitor_task = None
    if task is not None and not task.done():
        task.cancel()


def reload_monitor_credentials(loop: asyncio.AbstractEventLoop | None, ma_url: str, ma_token: str) -> bool:
    """Schedule a credential reload on the active MA monitor, if one exists."""
    monitor = get_monitor()
    if monitor is None:
        return False
    target_loop = loop or monitor._loop
    if target_loop is None:
        return False
    try:
        asyncio.run_coroutine_threadsafe(monitor.reload_credentials(ma_url, ma_token), target_loop)
    except Exception:
        logger.debug("Could not schedule MA monitor credential reload", exc_info=True)
        return False
    return True


async def send_queue_cmd(
    action: str, value=None, syncgroup_id: str | None = None, player_id: str | None = None
) -> dict:
    """Send a queue command through the persistent MA monitor only.

    Supported actions: next, previous, shuffle, repeat, seek.
    syncgroup_id: target specific group; falls back to first known group.
    Returns metadata describing MA acknowledgement on success.
    """
    if syncgroup_id:
        queue_id = syncgroup_id
    else:
        groups = _state.get_ma_groups()
        if not groups:
            return {"accepted": False, "queue_id": "", "error": "no queue available"}
        queue_id = groups[0]["id"]  # fallback: first syncgroup

    command: str
    args: dict[str, object]
    resolved_player_id = str(player_id or "").strip()
    if not resolved_player_id and queue_id and not queue_id.startswith("up"):
        resolved_player_id = queue_id

    def _response_error(resp: dict) -> str | None:
        error = resp.get("error")
        if error is not None:
            return str(error)
        error_code = resp.get("error_code")
        if error_code is not None:
            details = str(resp.get("details") or "").strip()
            return details or f"error_code={error_code}"
        return None

    def _queue_targets() -> list[str]:
        targets = [queue_id]
        if resolved_player_id and not queue_id.startswith("syncgroup_"):
            for candidate in solo_queue_candidates(resolved_player_id):
                if candidate and candidate not in targets:
                    targets.append(candidate)
        return targets

    if action == "next":
        if resolved_player_id:
            command, args = "players/cmd/next", {"player_id": resolved_player_id}
        else:
            command, args = "player_queues/next", {"queue_id": queue_id}
    elif action == "previous":
        if resolved_player_id:
            command, args = "players/cmd/previous", {"player_id": resolved_player_id}
        else:
            command, args = "player_queues/previous", {"queue_id": queue_id}
    elif action in ("play", "pause"):
        # The queue, not a member: a group whose speakers are on another
        # bridge has no member here to send it through.
        command, args = f"player_queues/{action}", {"queue_id": queue_id}
    elif action == "shuffle":
        command, args = "player_queues/shuffle", {"queue_id": queue_id, "shuffle_enabled": bool(value)}
    elif action == "repeat":
        command, args = "player_queues/repeat", {"queue_id": queue_id, "repeat_mode": str(value)}
    elif action == "seek":
        command, args = "player_queues/seek", {"queue_id": queue_id, "position": int(value) if value is not None else 0}
    else:
        logger.warning("Unknown MA queue action: %s", action)
        return {"accepted": False, "queue_id": queue_id, "error": "unknown action"}

    mon = _monitor_instance
    if mon is None or not mon.is_connected():
        logger.info("MA queue cmd skipped: monitor unavailable for %s → %s", action, queue_id)
        return {"accepted": False, "queue_id": queue_id, "error": "monitor unavailable"}

    try:
        last_error = "command rejected"
        queue_targets = _queue_targets() if action in {"shuffle", "repeat", "seek"} else [queue_id]
        for target_queue_id in queue_targets:
            attempt_args = dict(args)
            if "queue_id" in attempt_args:
                attempt_args["queue_id"] = target_queue_id
            started = time.monotonic()
            resp = await mon.execute_cmd(command, attempt_args)
            accepted_at = time.time()
            latency_ms = int((time.monotonic() - started) * 1000)
            error = _response_error(resp)
            if error is None:
                logger.info(
                    "MA queue cmd (monitor): %s value=%s → %s ack=%dms",
                    action,
                    value,
                    target_queue_id,
                    latency_ms,
                )
                return {
                    "accepted": True,
                    "queue_id": target_queue_id,
                    "ack_latency_ms": latency_ms,
                    "accepted_at": accepted_at,
                }
            last_error = error
            logger.warning(
                "MA queue cmd rejected: %s value=%s → %s resp=%s",
                action,
                value,
                target_queue_id,
                resp,
            )
    except Exception as exc:
        logger.warning("MA queue cmd %s failed via monitor: %s", action, exc)
        return {"accepted": False, "queue_id": queue_id, "error": str(exc)}
    return {"accepted": False, "queue_id": queue_id, "error": last_error}


async def is_sendspin_calibration_active(player_id: str | None = None, *, timeout_s: float = 2.0) -> bool:
    """Return True when Music Assistant reports an active Sendspin calibration session."""
    mon = _monitor_instance
    if mon is None or not mon.is_connected():
        return False
    try:
        resp = await asyncio.wait_for(mon.execute_cmd("sendspin/calibration/session", {}), timeout=timeout_s)
    except Exception:
        return False
    if not isinstance(resp, dict) or resp.get("error") is not None or resp.get("error_code") is not None:
        return False
    result = resp.get("result")
    if not _session_is_active(result):
        return False
    if player_id is None:
        return True
    session_ids = _extract_session_player_ids({"data": result})
    if not session_ids:
        return True
    candidates = {player_id}
    ma_id = _state.get_ma_player_id(player_id)
    if ma_id:
        candidates.add(ma_id)
    group = _state.get_ma_group_for_player_id(ma_id or player_id)
    if group is None and ma_id and ma_id != player_id:
        group = _state.get_ma_group_for_player_id(player_id)
    if isinstance(group, dict) and group.get("id"):
        candidates.add(str(group["id"]))
    return bool(session_ids & candidates)


async def request_queue_refresh(syncgroup_id: str | None = None) -> bool:
    """Ask the persistent MA monitor to refresh queue state immediately."""
    mon = _monitor_instance
    if mon is None or not mon.is_connected():
        return False
    return await mon.request_queue_refresh(syncgroup_id)


async def send_player_cmd(command: str, args: dict) -> bool:
    """Send a player command to MA, preferring the monitor's persistent WS.

    Useful commands:
      players/cmd/volume_set      {player_id, volume_level}
      players/cmd/group_volume    {player_id, volume_level}  (delta approach)
      players/cmd/volume_mute     {player_id, muted}
      players/cmd/group_volume_mute {player_id, muted}

    Returns True on success.
    """
    # Try the persistent monitor connection first (lower latency)
    mon = _monitor_instance
    if mon and mon._ws is not None:
        try:
            resp = await mon.execute_cmd(command, args)
            if resp.get("error") is None:
                logger.info("MA player cmd (monitor): %s args=%s", command, args)
                return True
        except Exception as exc:
            logger.debug("MA player cmd via monitor failed, falling back: %s", exc)

    # Fallback: fresh WS connection
    from sendspin_bridge.services.music_assistant.ma_client import _normalize_ma_url

    ma_url, ma_token = _state.get_ma_api_credentials()
    if not ma_url or not ma_token:
        return False

    try:
        import websockets

        try:
            from websockets.asyncio.client import connect as _ws_connect
        except ImportError:
            _ws_connect = websockets.connect  # type: ignore[attr-defined,misc]

        _ws_kw: dict = {"proxy": None} if int(websockets.__version__.split(".")[0]) >= 15 else {}
        normalized = await _normalize_ma_url(ma_url)
        ws_url = normalized.replace("http://", "ws://").replace("https://", "wss://") + "/ws"
        async with _ws_connect(ws_url, **_ws_kw) as ws:
            await _recv(ws, timeout=5.0)  # server info
            await _send(ws, 1, "auth", {"token": ma_token})
            auth_resp = await _recv(ws, timeout=5.0)
            if not auth_resp.get("result", {}).get("authenticated"):
                logger.warning("MA player cmd: fallback WS auth failed")
                return False
            await _send(ws, 2, command, args)
            await _recv(ws, timeout=5.0)  # ack
        logger.info("MA player cmd: %s args=%s", command, args)
        return True
    except Exception as exc:
        logger.warning("MA player cmd %s failed: %s", command, exc)
        return False
