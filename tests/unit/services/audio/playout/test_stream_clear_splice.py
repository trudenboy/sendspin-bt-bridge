"""Unit tests for partial ``stream/clear(from_timestamp)`` splice across scheduler, engine, and daemon."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from sendspin_bridge.services.audio.playout.engine import PlayoutEngine, PlayoutSettings
from sendspin_bridge.services.audio.playout.scheduler import InputFormat, PlayoutScheduler
from sendspin_bridge.services.audio.playout.timeline import ScheduleMap
from sendspin_bridge.services.ipc.bridge_daemon import BridgeDaemon, DaemonArgs
from tests.unit.services.audio.playout.sim import FakeRaw, SimulatedPort

FS = 48000
FRAME = b"\x10\x00\x20\x00"


def _make_daemon(tmp_path):
    args = DaemonArgs(
        client_id="splice-id",
        client_name="Speaker",
        identity_path=str(tmp_path / "identity.key"),
        playout_mode="measure",
    )
    return BridgeDaemon(args, {}, None)


def test_scheduler_partial_clear_preserves_prior_audio_without_placement():
    sched = PlayoutScheduler(schedule=ScheduleMap())
    sched.set_format(InputFormat(sample_rate=FS))
    t0 = 1_000_000.0
    # Submit 2 seconds starting at t0 = 1.0 s (occupies [1_000_000, 3_000_000) us).
    sched.submit(t0, FRAME * (FS * 2))
    # Drain placement_pending as first render would.
    sched.render(audible_us=t0, now_us=t0, rate=0.0, jump_us=None)
    assert sched.placement_pending is False

    # Partial clear at t0 + 500_000 us keeps the first 500 ms and drops the remaining 1500 ms.
    sched.clear(from_play_us=t0 + 500_000.0)
    assert sched.queued is True
    assert sched.placement_pending is False

    # Full clear drops all queued audio and marks a placement pending.
    sched.clear(None)
    assert sched.queued is False
    assert sched.placement_pending is True


def test_engine_partial_clear_forwards_from_play_us_without_placement():
    raw = FakeRaw(1_000_000.0)
    port = SimulatedPort(raw)
    eng = PlayoutEngine(settings=PlayoutSettings(mode="measure"), port=port)
    eng.set_format(InputFormat(sample_rate=FS))
    eng.submit(int(raw.t_us + 100_000.0), FRAME * (FS * 2))
    eng.next_block(raw.t_us)
    assert eng._pending_place is None

    eng.clear(raw.t_us + 600_000.0)
    assert eng.queued is True
    assert eng._pending_place is None

    eng.clear(None)
    assert eng.queued is False
    assert eng._pending_place == "clear"


def test_daemon_on_stream_clear_handles_roles_and_from_timestamp(tmp_path):
    daemon = _make_daemon(tmp_path)
    player = MagicMock()
    daemon._player = player
    daemon._player_delay_ms = 50.0
    daemon._target_delay_ms = 120.0
    daemon._client = SimpleNamespace(compute_play_time=lambda ts: ts + 1_000_000)

    # Non-player role is ignored.
    daemon._on_stream_clear(SimpleNamespace(roles=["metadata"], from_timestamp=5_000_000))
    player.clear.assert_not_called()

    # Player role with from_timestamp converts server timestamp + queued delay correction.
    daemon._opening_chunks.extend([(5_900_000, b"a", InputFormat(FS)), (6_200_000, b"b", InputFormat(FS))])
    daemon._next_play_time_us = 6_300_000
    daemon._on_stream_clear(SimpleNamespace(roles=["player"], from_timestamp=5_000_000))
    expected_from = 6_000_000 + int((120.0 - 50.0) * 1000)
    player.clear.assert_called_once_with(expected_from)
    assert [chunk[0] for chunk in daemon._opening_chunks] == [5_900_000]
    assert daemon._next_play_time_us == expected_from

    # Player role without from_timestamp performs full clear.
    player.clear.reset_mock()
    daemon._on_stream_clear(SimpleNamespace(roles=["player"], from_timestamp=None))
    player.clear.assert_called_once_with(None)
    assert daemon._next_play_time_us is None
    assert len(daemon._opening_chunks) == 0
