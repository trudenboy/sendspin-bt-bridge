"""Volume, mute, play/pause and per-device latency — for one speaker or a group.

Volume and mute go straight to the speaker's PulseAudio sink; the daemon's
volume controller sees the sink change and tells Music Assistant, so MA's UI
follows without a round trip through MA.  A player with ``volume_controller:
sendspin`` never has its sink changed: the daemon scales its own stream and
tells Music Assistant itself.
"""

from __future__ import annotations

import logging
import threading
import urllib.parse as _up
import urllib.request as _ur
from typing import Any, Literal, TypeGuard

from sendspin_bridge.application.errors import UseCaseError
from sendspin_bridge.application.runtime import bridge_loop, run_on_loop, submit_on_loop
from sendspin_bridge.application.status import find_client
from sendspin_bridge.config import (
    load_config,
    save_device_volume,
)
from sendspin_bridge.services.audio.pulse import get_sink_mute, set_sink_mute, set_sink_volume
from sendspin_bridge.services.bluetooth.device_registry import get_device_registry_snapshot
from sendspin_bridge.services.infrastructure.url_safety import safe_build_opener
from sendspin_bridge.services.ipc.artwork_cache import default_artwork_cache_dir, read_artwork
from sendspin_bridge.services.ipc.commands import OpenPairingWindow, Pause, Play, SetMute, SetVolume
from sendspin_bridge.services.lifecycle.status_snapshot import build_device_snapshot_pairs
from sendspin_bridge.services.music_assistant.ma_artwork import unwrap_artwork_proxy_url

logger = logging.getLogger(__name__)

PlaybackAction = Literal["pause", "play"]
LatencyField = Literal["static_delay_ms", "required_lead_time_ms", "min_buffer_ms"]

# ---------------------------------------------------------------------------
# Volume persistence: the sink changes at once, config.json one second after
# the last change (a slider drag is dozens of changes).
# ---------------------------------------------------------------------------

_volume_timers: dict[str, threading.Timer] = {}
_volume_timers_lock = threading.Lock()


def _persist_volume(mac: str, volume: int) -> None:
    with _volume_timers_lock:
        _volume_timers.pop(mac, None)
    save_device_volume(mac, volume)


def schedule_volume_persist(mac: str, volume: int) -> None:
    with _volume_timers_lock:
        old = _volume_timers.pop(mac, None)
        if old:
            old.cancel()
        for key in [k for k, t in _volume_timers.items() if not t.is_alive()]:
            del _volume_timers[key]
        timer = threading.Timer(1.0, _persist_volume, args=(mac, volume))
        timer.daemon = True
        _volume_timers[mac] = timer
        timer.start()


def _mac_of(client) -> str | None:
    return getattr(getattr(client, "bt_manager", None), "mac_address", None)


def _require_sink(client) -> str:
    sink = getattr(client, "bluetooth_sink_name", None)
    if not sink:
        raise UseCaseError(409, "no_sink", "The speaker has no audio sink yet")
    return sink


def _scales_stream(client) -> bool:
    """The player's volume is its stream's, not the sink's (``volume_controller: sendspin``)."""
    return getattr(client, "volume_controller", "pa") == "sendspin"


def _apply_volume(client, volume: int) -> bool:
    sink = getattr(client, "bluetooth_sink_name", None)
    if not sink:
        return False
    if not _scales_stream(client) and not set_sink_volume(sink, volume):
        return False
    client._update_status({"volume": volume})
    submit_on_loop(client.send_command(SetVolume(value=volume)), description=f"set_volume for {client.player_name}")
    mac = _mac_of(client)
    if mac:
        schedule_volume_persist(mac, volume)
    return True


def set_device_volume(device_id: str, volume: int) -> dict[str, Any]:
    client = find_client(device_id)
    _require_sink(client)
    volume = max(0, min(100, int(volume)))
    if not _apply_volume(client, volume):
        raise UseCaseError(502, "sink_update_failed", "The audio server rejected the volume change")
    return {"volume": volume}


def _group_members(group_id: str) -> list[tuple[Any, Any]]:
    pairs = build_device_snapshot_pairs(get_device_registry_snapshot().active_clients)
    # A group is addressed by its Sendspin group id or, when Sendspin does not
    # report one, by the Music Assistant sync group /api/v1/groups names it by.
    members = [
        (client, device)
        for client, device in pairs
        if group_id in (device.extra.get("group_id"), device.extra.get("ma_syncgroup_id"))
    ]
    if not members:
        raise UseCaseError(404, "unknown_group", f"Unknown group or no members on this bridge: {group_id}")
    return members


def set_group_volume(group_id: str, volume: int) -> dict[str, Any]:
    """Set volume on a Sendspin group via native controller when available, else per-member sinks."""
    volume = max(0, min(100, int(volume)))
    members = _group_members(group_id)
    for client, _ in members:
        supported = client.status.get("supported_commands") or []
        if client.is_running() and "volume" in supported and client.status.get("group_id"):
            if run_on_loop(
                client.send_transport_command("volume", value=volume),
                timeout=5.0,
                description=f"group volume for {group_id}",
            ):
                return {"volume": volume}
    results = [{"device_id": str(client.player_id), "ok": _apply_volume(client, volume)} for client, _ in members]
    if not any(r["ok"] for r in results):
        raise UseCaseError(409, "no_sink", "No member of the group has an audio sink")
    return {"volume": volume, "results": results}


def set_device_mute(device_id: str, muted: bool | None) -> dict[str, Any]:
    """Set mute, or toggle when *muted* is ``None``."""
    client = find_client(device_id)
    sink = _require_sink(client)
    reported: bool | None = None
    if not _scales_stream(client):
        if not set_sink_mute(sink, muted):
            raise UseCaseError(502, "sink_update_failed", "The audio server rejected the mute change")
        reported = get_sink_mute(sink)
    actual = (
        reported if reported is not None else (bool(muted) if muted is not None else not client.status.get("muted"))
    )
    client._update_status({"muted": actual})
    submit_on_loop(client.send_command(SetMute(muted=actual)), description=f"set_mute for {client.player_name}")
    return {"muted": actual}


def unmute_sink(device_id: str) -> dict[str, Any]:
    """Recovery: unmute the PulseAudio sink itself (muted at system level after a crash)."""
    client = find_client(device_id)
    sink = _require_sink(client)
    if not set_sink_mute(sink, False):
        raise UseCaseError(502, "sink_update_failed", "Failed to unmute sink")
    muted = get_sink_mute(sink)
    client._update_status({"sink_muted": bool(muted) if muted is not None else False})
    submit_on_loop(client.send_command(SetMute(muted=False)), description=f"unmute_sink for {client.player_name}")
    logger.info("Sink unmuted via recovery action for %s", client.player_name)
    return {"sink_muted": False}


def _send_playback(client, action: PlaybackAction, description: str) -> None:
    command = Pause() if action == "pause" else Play()
    if not submit_on_loop(client.send_command(command), description=description):
        raise UseCaseError(503, "not_ready", "Could not schedule command")


def device_playback(device_id: str, action: PlaybackAction) -> dict[str, Any]:
    """Pause or play through the speaker's Sendspin connection (MA initiates, group sync is kept)."""
    client = find_client(device_id)
    if not client.is_running():
        raise UseCaseError(409, "not_running", "The speaker's player is not running")
    bridge_loop()
    _send_playback(client, action, f"{action} for {client.player_name}")
    return {"action": action}


def group_playback(group_id: str, action: PlaybackAction) -> dict[str, Any]:
    """Pause or resume a Sendspin group natively without calling the MA API."""
    members = [(c, d) for c, d in _group_members(group_id) if c.is_running()]
    if not members:
        raise UseCaseError(404, "unknown_group", "Group not found or no running members")
    client, device = members[0]
    _send_playback(client, action, f"{action} for group {group_id}")
    return {"action": action, "group_id": group_id, "group_name": device.extra.get("group_name")}


def all_playback(action: PlaybackAction) -> dict[str, Any]:
    """Pause or resume everything natively: one command per Sendspin group, solo players directly."""
    bridge_loop()
    count = 0
    pairs = build_device_snapshot_pairs(get_device_registry_snapshot().active_clients)
    seen_groups: set = set()
    for client, device in pairs:
        if not client.is_running():
            continue
        gid = device.extra.get("group_id") or device.extra.get("ma_syncgroup_id")
        if gid:
            if gid in seen_groups:
                continue
            seen_groups.add(gid)
        command = Pause() if action == "pause" else Play()
        if submit_on_loop(client.send_command(command), description=f"{action} for {client.player_name}"):
            count += 1
    return {"action": action, "count": count}


def set_latency(
    device_id: str,
    field: LatencyField,
    value: float,
    *,
    source: str = "manual",
    recommendation_revision: str | None = None,
    preview: bool = False,
) -> dict[str, Any]:
    """Hot-apply and persist one per-device latency setting."""
    max_value = 5000 if field == "static_delay_ms" else 30000
    if not 0 <= value <= max_value:
        raise UseCaseError(400, "out_of_range", f"{field} must be between 0 and {max_value}")
    client = find_client(device_id)
    if (
        not preview
        and recommendation_revision is not None
        and recommendation_revision != client.status.get("latency_suggestion_revision")
    ):
        raise UseCaseError(409, "stale_recommendation", "Latency recommendation changed; refresh and retry")
    from sendspin_bridge.bridge.exceptions import IPCError
    from sendspin_bridge.services.audio.speaker_timing import timing_for

    codec = client.status.get("bt_codec_name")
    try:
        result = run_on_loop(
            timing_for(client).change(field, value, source=source, codec=codec, preview=preview),
            timeout=2.0,
            description="Latency hot-apply",
        )
    except IPCError as exc:
        raise UseCaseError(503, "not_applied", "Latency value was not applied") from exc
    return {"field": field, "value": result}


def open_pairing_window(device_id: str) -> None:
    """Let Music Assistant pair with the speaker's Sendspin player (when pairing is required)."""
    if not load_config().get("SENDSPIN_PAIRING", False):
        raise UseCaseError(409, "pairing_disabled", "Sendspin pairing is disabled")
    client = find_client(device_id)
    if not client.is_running():
        raise UseCaseError(409, "not_running", "Player daemon is not running")
    run_on_loop(client.send_command(OpenPairingWindow()), timeout=2.0, description="pairing command")


def close_pairing_window(device_id: str) -> None:
    """Close or cancel any open Sendspin pairing window for the speaker."""
    client = find_client(device_id)
    if not client.is_running():
        raise UseCaseError(409, "not_running", "Player daemon is not running")
    if not run_on_loop(client.close_pairing_window(), timeout=2.0, description="close pairing window"):
        raise UseCaseError(409, "not_running", "Player daemon is not running")


TransportAction = Literal[
    "play",
    "pause",
    "stop",
    "next",
    "previous",
    "volume",
    "mute",
    "repeat_off",
    "repeat_one",
    "repeat_all",
    "shuffle",
    "unshuffle",
    "switch",
    "leave_group",
    "seek",
    "seek_relative",
]


def _positive(value: Any) -> TypeGuard[int | float]:
    return isinstance(value, int | float) and not isinstance(value, bool) and value > 0


def _max_seek_ms(client) -> int | None:
    """Upper bound for seeking from native Sendspin state (`seek_max_ms` and `track_duration_ms`)."""
    seek_max = client.status.get("seek_max_ms")
    native = client.status.get("track_duration_ms")
    if _positive(seek_max) and _positive(native):
        return min(int(seek_max), int(native))
    if _positive(seek_max):
        return int(seek_max)
    if _positive(native):
        return int(native)
    return None


def _seek_position(client, value: Any) -> int:
    """A seek target in ms, checked against native Sendspin bounds."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise UseCaseError(400, "invalid_position", "Seek needs a whole number of milliseconds")
    limit = _max_seek_ms(client)
    if limit is None:
        raise UseCaseError(409, "unknown_duration", "The track's length is not known; cannot seek")
    if not 0 <= value <= limit:
        raise UseCaseError(400, "out_of_range", f"Seek position must be between 0 and {limit} ms")
    return value


def _seek_relative_offset(value: Any) -> int:
    """A relative seek offset in ms (-1h..+1h)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise UseCaseError(400, "invalid_position", "Relative seek needs a whole number of milliseconds")
    if not -3_600_000 <= value <= 3_600_000:
        raise UseCaseError(400, "out_of_range", "Relative seek offset out of range")
    return value


def transport(device_id: str, action: TransportAction, value: Any = None) -> None:
    """A native Sendspin controller command.

    ``seek`` takes an absolute position in ms; ``seek_relative`` takes a signed ms offset.
    ``leave_group`` dispatches client-level ``client/leave`` to leave the active group.
    """
    client = find_client(device_id)
    if action == "leave_group":
        if not run_on_loop(client.send_leave_group(), timeout=5.0, description="leave_group"):
            raise UseCaseError(409, "not_running", "Daemon subprocess not running")
        return
    supported = client.status.get("supported_commands")
    if supported is not None and action not in supported:
        raise UseCaseError(409, "unsupported_command", f"Command {action!r} not supported by device")
    if action == "seek":
        value = _seek_position(client, value)
    elif action == "seek_relative":
        value = _seek_relative_offset(value)
    if not run_on_loop(
        client.send_transport_command(action, value=value), timeout=5.0, description=f"transport {action}"
    ):
        raise UseCaseError(409, "not_running", "Daemon subprocess not running")


_ARTWORK_MAX_BYTES = 10 * 1024 * 1024
_SAFE_ARTWORK_MIME_TYPES = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/gif",
        "image/webp",
        "image/avif",
        "image/bmp",
        "image/x-icon",
        "image/vnd.microsoft.icon",
    }
)


def _resolve_sendspin_artwork_url(client, raw_url: str) -> str:
    parsed = _up.urlsplit(raw_url)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return raw_url
    if raw_url.startswith("/"):
        server_url = str(client.status.get("connected_server_url") or "").strip()
        if server_url:
            sp = _up.urlsplit(server_url)
            scheme = "https" if sp.scheme == "wss" else "http"
            if sp.netloc:
                return _up.urlunsplit((scheme, sp.netloc, parsed.path, parsed.query, ""))
    raise UseCaseError(400, "invalid_url", "Unsupported Sendspin artwork URL")


def get_device_artwork(device_id: str) -> tuple[bytes, str]:
    """Return artwork bytes + MIME type from native ``artwork@v1`` cache or ``metadata.artwork_url``."""
    client = find_client(device_id)
    cache_dir = getattr(client, "artwork_cache_dir", None) or default_artwork_cache_dir()
    cached = read_artwork(cache_dir, client.player_id)
    if cached is not None:
        return cached
    # The client status holds the signed same-origin proxy path, not the server's URL.
    raw_url = unwrap_artwork_proxy_url(str(client.status.get("artwork_url") or "").strip())
    if not raw_url:
        raise UseCaseError(404, "artwork_not_found", "No artwork available for this player")
    artwork_url = _resolve_sendspin_artwork_url(client, raw_url)
    req = _ur.Request(artwork_url, headers={"Accept": "image/*", "User-Agent": "sendspin-bt-bridge"})
    opener = safe_build_opener()
    try:
        with opener.open(req, timeout=10) as resp:
            declared = resp.headers.get("Content-Length")
            if declared and int(declared) > _ARTWORK_MAX_BYTES:
                raise UseCaseError(413, "too_large", "Artwork too large")
            body = resp.read(_ARTWORK_MAX_BYTES + 1)
            if len(body) > _ARTWORK_MAX_BYTES:
                raise UseCaseError(413, "too_large", "Artwork too large")
            raw_ct = resp.headers.get("Content-Type", "application/octet-stream")
            base_ct = raw_ct.split(";", 1)[0].strip().lower()
            content_type = base_ct if base_ct in _SAFE_ARTWORK_MIME_TYPES else "application/octet-stream"
            return body, content_type
    except UseCaseError:
        raise
    except Exception as exc:
        logger.debug("Sendspin artwork URL fetch failed for %s: %s", artwork_url, exc)
        raise UseCaseError(502, "artwork_unavailable", "Artwork unavailable") from exc
