"""Tests for native Sendspin → MprisPlayer AVRCP state synchronization."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from sendspin_bridge.bridge.client import SendspinClient
from sendspin_bridge.services.audio.mpris_player import (
    MprisPlayer,
    MprisRegistry,
    get_registry,
    sync_status_to_mpris,
)


def _player_for(mac: str, player_id: str) -> MprisPlayer:
    return MprisPlayer(
        mac=mac,
        player_id=player_id,
        transport_callback=AsyncMock(return_value=True),
        volume_callback=AsyncMock(return_value=True),
    )


@pytest.mark.asyncio
async def test_native_sendspin_status_pushed_to_mpris_player():
    reg = MprisRegistry()
    player = _player_for("AA:BB:CC:DD:EE:FF", "sendspin-1")
    reg.register(player.mac, player)

    emitted: list[dict] = []
    player._emit_properties_changed = lambda c: emitted.append(dict(c))

    status = {
        "playing": True,
        "current_track": "Hey Jude",
        "current_artist": "The Beatles",
        "current_album": "1",
        "artwork_url": "http://x/cover.jpg",
        "track_duration_ms": 210_000,
        "volume": 65,
    }

    await sync_status_to_mpris(player.mac, status, reg, sync_volume=True)

    assert any(c.get("PlaybackStatus") == "Playing" for c in emitted), emitted
    md_emit = next((c["Metadata"] for c in emitted if "Metadata" in c), None)
    assert md_emit is not None, emitted
    assert md_emit.get("xesam:title") == "Hey Jude"
    assert md_emit.get("xesam:artist") == ["The Beatles"]
    assert md_emit.get("xesam:album") == "1"
    assert md_emit.get("mpris:artUrl") == "http://x/cover.jpg"
    assert md_emit.get("mpris:length") == 210_000_000
    assert any(c.get("Volume") == pytest.approx(0.65) for c in emitted), emitted


@pytest.mark.asyncio
async def test_paused_and_stopped_states_derive_from_playing_and_title():
    reg = MprisRegistry()
    player = _player_for("AA:BB:CC:DD:EE:01", "sendspin-2")
    reg.register(player.mac, player)

    emitted: list[dict] = []
    player._emit_properties_changed = lambda c: emitted.append(dict(c))

    await sync_status_to_mpris(player.mac, {"playing": False, "current_track": "Paused Track"}, reg)
    await sync_status_to_mpris(player.mac, {"playing": False, "current_track": None}, reg)

    statuses = [c["PlaybackStatus"] for c in emitted if "PlaybackStatus" in c]
    assert statuses == ["Paused", "Stopped"]


@pytest.mark.asyncio
async def test_no_op_when_mac_has_no_registered_mpris_player():
    reg = MprisRegistry()
    await sync_status_to_mpris("AA:BB:CC:DD:EE:99", {"playing": True, "current_track": "X"}, reg)


@pytest.mark.asyncio
async def test_sendspin_client_update_status_schedules_mpris_sync():
    reg = get_registry()
    mac = "AA:BB:CC:DD:EE:77"
    player = _player_for(mac, "sendspin-kitchen")
    emitted: list[dict] = []
    player._emit_properties_changed = lambda c: emitted.append(dict(c))
    reg.register(mac, player)
    try:
        client = SendspinClient(
            player_name="Kitchen",
            server_host="ma.local",
            server_port=9000,
            bt_manager=SimpleNamespace(
                mac_address=mac,
                adapter="hci0",
                check_bluetooth_available=lambda: True,
            ),
        )
        client._update_status({"playing": True, "current_track": "Song", "current_artist": "Band"})
        await asyncio.sleep(0)
        assert any(c.get("PlaybackStatus") == "Playing" for c in emitted), emitted
        assert any(c.get("Metadata", {}).get("xesam:title") == "Song" for c in emitted), emitted
    finally:
        reg.unregister(mac)
