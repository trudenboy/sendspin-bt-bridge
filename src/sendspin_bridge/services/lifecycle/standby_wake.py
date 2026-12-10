"""Explicit auto-wake helpers for standby speakers in active Music Assistant groups."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sendspin_bridge.services.bluetooth.device_registry import get_active_clients_snapshot
from sendspin_bridge.services.lifecycle.bridge_runtime_state import get_main_loop

logger = logging.getLogger(__name__)


def check_group_auto_wake(now_playing: dict[str, dict[str, Any]]) -> None:
    """Wake standby devices whose sync group (or solo queue) has started playing.

    Iterates over all active clients; if a client is in standby and its
    ``group_id`` (or ``player_id`` for solo players) appears in *now_playing*
    with ``state == "playing"``, schedule ``wake_from_standby()`` on the main loop.
    """
    playing_groups: set[str] = {gid for gid, np in now_playing.items() if np.get("state") == "playing"}
    if not playing_groups:
        return

    loop = get_main_loop()
    if not loop or not loop.is_running():
        return

    for client in get_active_clients_snapshot():
        if not getattr(client, "status", None):
            continue
        if not client.status.get("bt_standby"):
            continue
        lookup_id: str | None = client.status.get("group_id") or getattr(client, "player_id", None)
        if lookup_id and lookup_id in playing_groups:
            logger.info(
                "[%s] Sync group/solo queue %s is playing — auto-waking from standby",
                getattr(client, "player_name", "?"),
                lookup_id,
            )
            asyncio.run_coroutine_threadsafe(client.wake_from_standby(), loop)
