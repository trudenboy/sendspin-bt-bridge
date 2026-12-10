"""Tests for Sendspin v13 (aiosendspin 13.1.0) daemon & artwork cache support."""

from __future__ import annotations

from types import SimpleNamespace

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
