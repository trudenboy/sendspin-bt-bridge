"""Tests for Sendspin v13 (aiosendspin 13.1.0) daemon & artwork cache support."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from aiosendspin.models.types import RepeatMode, Roles, SpeakerChannel

from sendspin_bridge.services.ipc.artwork_cache import clear_artwork, read_artwork
from sendspin_bridge.services.ipc.bridge_daemon import BridgeDaemon, DaemonArgs


def _daemon(tmp_path):
    status: dict = {}
    notified: list[int] = []
    args = DaemonArgs(
        client_id="dev-1",
        client_name="Living Room",
        artwork_cache_dir=str(tmp_path),
        artwork_cache_key="dev-1",
    )
    d = BridgeDaemon(args=args, status=status, bluetooth_sink_name=None, on_status_change=lambda: notified.append(1))
    return d, status, notified


def test_controller_state_reads_shuffle_repeat_and_seek_max_ms(tmp_path):
    d, status, notified = _daemon(tmp_path)
    controller = SimpleNamespace(
        supported_commands=[],
        volume=65,
        muted=False,
        shuffle=True,
        repeat=RepeatMode.ONE,
        seek_max_ms=120_000,
    )
    d._on_controller_state(SimpleNamespace(metadata=None, controller=controller))
    assert status["shuffle"] is True
    assert status["repeat_mode"] == "one"
    assert status["seek_max_ms"] == 120_000
    assert status["group_volume"] == 65
    assert notified

    # Controller state owns shuffle/repeat, so legacy metadata updates do not clobber it.
    meta = SimpleNamespace(
        title="Track A",
        artist="Artist A",
        shuffle=False,
        repeat=RepeatMode.OFF,
        progress=SimpleNamespace(track_progress=4000, track_duration=180_000, playback_speed=1500),
    )
    d._on_metadata_update(SimpleNamespace(metadata=meta))
    assert status["shuffle"] is True
    assert status["repeat_mode"] == "one"
    assert status["track_progress_ms"] == 4000
    assert status["playback_speed"] == 1500
    assert isinstance(status["track_progress_updated_at"], float)


def test_artwork_frame_writes_and_clears_cache(tmp_path):
    d, status, _notified = _daemon(tmp_path)
    jpeg = b"\xff\xd8\xff\xe0" + b"payload"
    d._on_artwork_frame(0, jpeg)
    rev = status["artwork_revision"]
    assert isinstance(rev, str) and len(rev) == 12
    assert status["artwork_mime"] == "image/jpeg"
    assert read_artwork(str(tmp_path), "dev-1") == (jpeg, "image/jpeg")

    # Non-zero channels or empty payload clearing
    d._on_artwork_frame(1, jpeg)
    assert status["artwork_revision"] == rev
    d._on_artwork_frame(0, b"")
    assert status["artwork_revision"] is None
    assert read_artwork(str(tmp_path), "dev-1") is None
    clear_artwork(str(tmp_path), "dev-1")


def test_color_multichannel_and_client_name_listeners(tmp_path):
    d, status, _notified = _daemon(tmp_path)
    color = SimpleNamespace(
        timestamp=1,
        primary=(10, 20, 30),
        accent=(255, 0, 128),
        background_dark=(1, 2, 3),
        background_light=(240, 241, 242),
        on_dark=(255, 255, 255),
        on_light=(0, 0, 0),
    )
    d._on_color_update(SimpleNamespace(color=color))
    assert status["track_color"]["primary"] == "#0a141e"
    assert status["track_color"]["accent"] == "#ff0080"

    mc_group = SimpleNamespace(
        id="stereo-1",
        name="Bedroom Pair",
        speakers=[SimpleNamespace(channel=SpeakerChannel.FRONT_LEFT)],
    )
    d._on_multichannel_group_update(mc_group)
    assert status["multichannel_group"] == {
        "id": "stereo-1",
        "name": "Bedroom Pair",
        "channels": ["front_left"],
    }

    d._on_client_name_update("Kitchen Boom")
    assert status["server_client_name"] == "Kitchen Boom"


def test_create_client_registers_v13_roles_and_listeners(tmp_path, monkeypatch):
    d, _status, _notified = _daemon(tmp_path)
    captured: dict = {}

    class _FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            self.output_delay_ms = 0.0
            self.listeners: list[str] = []

        def add_group_update_listener(self, cb):
            self.listeners.append("group")

        def add_metadata_listener(self, cb):
            self.listeners.append("metadata")

        def add_controller_state_listener(self, cb):
            self.listeners.append("controller")

        def add_disconnect_listener(self, cb):
            self.listeners.append("disconnect")

        def add_server_command_listener(self, cb):
            self.listeners.append("server_command")

        def add_artwork_listener(self, cb):
            self.listeners.append("artwork")

        def add_color_listener(self, cb):
            self.listeners.append("color")

        def add_multichannel_group_listener(self, cb):
            self.listeners.append("multichannel")

        def add_client_name_listener(self, cb):
            self.listeners.append("client_name")

    import aiosendspin.client as ac

    monkeypatch.setattr(ac, "SendspinClient", _FakeClient)
    client = d._create_client(0.0)
    assert Roles.ARTWORK in captured["roles"]
    assert Roles.COLOR in captured["roles"]
    assert captured["artwork_state"].channels[0].width == 256
    assert set(["artwork", "color", "multichannel", "client_name"]).issubset(client.listeners)


def test_gapless_track_change_and_empty_artwork_clear_stale_media_state(tmp_path):
    from aiosendspin.models.types import UndefinedField

    d, status, _notified = _daemon(tmp_path)
    d._on_metadata_update(SimpleNamespace(metadata=SimpleNamespace(title="Track A", artist="Artist A")))
    d._on_artwork_frame(0, b"\xff\xd8\xff\xe0" + b"imgA")
    d._on_color_update(SimpleNamespace(color=SimpleNamespace(primary=(10, 20, 30), accent=(40, 50, 60))))
    status["artwork_url"] = "https://example.com/a.jpg"
    assert status["artwork_revision"] is not None
    assert status["track_color"] is not None

    # Gapless switch to Track B without a new color or artwork_url clears Track A's leftovers.
    d._on_metadata_update(
        SimpleNamespace(metadata=SimpleNamespace(title="Track B", artist="Artist B", artwork_url=UndefinedField()))
    )
    assert status["current_track"] == "Track B"
    assert status["artwork_revision"] is None
    assert status["artwork_url"] is None
    assert status["track_color"] is None
    assert read_artwork(str(tmp_path), "dev-1") is None

    # Empty artwork frame clears artwork_url as well as cached frame revision.
    status["artwork_url"] = "https://example.com/b.jpg"
    d._on_artwork_frame(0, b"")
    assert status["artwork_url"] is None


@pytest.mark.asyncio
async def test_pa_mute_failure_rolls_back_and_reports_true_state(tmp_path):
    from unittest.mock import AsyncMock

    from aiosendspin.models.types import PlayerCommand

    d, status, _notified = _daemon(tmp_path)
    d._volume = 55
    d._muted = False
    d._volume_controller = SimpleNamespace(set_state=AsyncMock(side_effect=RuntimeError("pa denied")))
    d._client = SimpleNamespace(connected=True, send_player_state=AsyncMock())

    d._handle_server_command(
        SimpleNamespace(player=SimpleNamespace(command=PlayerCommand.MUTE, volume=None, mute=True))
    )
    await asyncio.sleep(0)
    await asyncio.sleep(0)

    assert d._muted is False
    assert status["muted"] is False
    d._client.send_player_state.assert_awaited_with(available=True, volume=55, muted=False)


@pytest.mark.asyncio
async def test_daemon_available_leave_and_pairing_window_controls(tmp_path):
    from unittest.mock import AsyncMock, MagicMock

    d, status, _notified = _daemon(tmp_path)
    client = SimpleNamespace(
        connected=True,
        pairing_window_open=True,
        send_available=AsyncMock(),
        send_leave=AsyncMock(),
        send_player_state=AsyncMock(),
        open_pairing_window=MagicMock(),
        close_pairing_window=MagicMock(),
        cancel_pairing=MagicMock(),
    )
    d._client = client

    await d.set_available(False)
    client.send_available.assert_awaited_once_with(available=False)
    await d.leave_group()
    client.send_leave.assert_awaited_once()

    d.open_pairing_window()
    assert status["pairing_window_open"] is True
    d.close_pairing_window()
    client.close_pairing_window.assert_called_once()
    assert status["pairing_window_open"] is False
    assert status["pairing_pin"] is None

    d._on_pairing_abort("server_cancelled")
    assert status["pairing_abort_reason"] == "server_cancelled"
