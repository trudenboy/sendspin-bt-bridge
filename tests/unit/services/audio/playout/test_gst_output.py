"""PlayoutPlayer: the playout engine behind StreamPlayer's daemon-facing interface (Task 1.12).

The feeder thread is replaced by one whose ``start()`` does nothing, so each test drives
``player._tick(now_us)`` by hand on a fake RAW timeline; GStreamer itself is real (fakesink).
"""

from __future__ import annotations

import itertools
import time
from types import SimpleNamespace

import pytest

from sendspin_bridge.services.audio.player.player import PcmFormat
from sendspin_bridge.services.audio.playout.engine import PlayoutSettings
from sendspin_bridge.services.audio.playout.sensor import PortSample

PCM_S16_STEREO_48K = PcmFormat(sample_rate=48000, channels=2, bit_depth=16)

# StreamPlayer.metrics() keys the daemon and the telemetry already read.
STREAM_PLAYER_METRIC_KEYS = {
    "backend_output_latency_ms",
    "buffered_audio_ms",
    "playback_position_us",
    "playback_sync_error_ms",
    "discontinuity_count",
    "rendered_buffers",
    "resync_count",
    "in_place_shift_count",
    "queued_chunks",
    "overdue_dropped_ms",
}


def _gst_available() -> bool:
    try:
        from sendspin_bridge.services.audio.player.gst_support import Gst

        return Gst.ElementFactory.make("fakesink", None) is not None
    except Exception:
        return False


requires_gst = pytest.mark.skipif(not _gst_available(), reason="GStreamer is not available")


class FakePortClock:
    """A port clock that advances 100 ms per read, or never provides a clock."""

    def __init__(self, *, never: bool = False) -> None:
        self._never = never
        self._reads = 0

    def read(self) -> PortSample | None:
        if self._never:
            return None
        self._reads += 1
        t_us = 1_000_000.0 + self._reads * 100_000.0
        return PortSample(t_us=t_us, a_ns=self._reads * 100_000_000, mono_us=t_us, bracket_us=10.0)


class _ManualThread:
    def __init__(self, *args, **kwargs) -> None:
        self.started = False

    def start(self) -> None:
        self.started = True

    def join(self, timeout: float | None = None) -> None:
        return None

    def is_alive(self) -> bool:
        return False


def _manual(*args, **kwargs) -> _ManualThread:
    return _ManualThread(*args, **kwargs)


def _fakesink():
    from sendspin_bridge.services.audio.player.gst_support import Gst

    sink = Gst.ElementFactory.make("fakesink", "sink")
    assert sink is not None
    sink.set_property("sync", False)
    sink.set_property("async", False)
    return sink


def _recording_fakesink(handed: list):
    from sendspin_bridge.services.audio.player.gst_support import Gst

    def _make():
        sink = Gst.ElementFactory.make("fakesink", "sink")
        assert sink is not None
        sink.set_property("sync", False)
        sink.set_property("async", False)
        sink.set_property("signal-handoffs", True)
        # The buffer may be reused after the callback: keep its timestamps only.
        sink.connect(
            "handoff",
            lambda _s, buf, _pad: handed.append(SimpleNamespace(pts=int(buf.pts), duration=int(buf.duration))),
        )
        return sink

    return _make


def _player(**kw):
    from sendspin_bridge.services.audio.playout.gst_output import PlayoutPlayer

    kw.setdefault("sink_factory", _fakesink)
    kw.setdefault("settings", PlayoutSettings(mode="measure"))
    kw.setdefault("out_rate", 48000)
    kw.setdefault("port_factory", lambda sink: FakePortClock())
    kw.setdefault("thread_factory", _manual)
    return PlayoutPlayer(**kw)


def _wait_until(predicate, *, timeout_s: float = 2.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met before timeout")


def _drive_paced(player, ticks: int, *, start_us: float = 1_000_000.0) -> None:
    """Tick on the fake timeline, giving appsrc's streaming thread real time to drain between ticks."""
    for i in range(ticks):
        player._tick(now_us=start_us + i * 5_000)
        time.sleep(0.002)


# -- the brief's tests -------------------------------------------------------------------


@requires_gst
def test_feeder_keeps_the_lead_and_writes_contiguous_blocks():
    from sendspin_bridge.services.audio.playout.gst_output import PlayoutPlayer

    handed = []
    player = PlayoutPlayer(
        sink_factory=_recording_fakesink(handed),
        settings=PlayoutSettings(mode="measure"),
        out_rate=48000,
        port_factory=lambda sink: FakePortClock(),
        thread_factory=_manual,
    )
    player.start(PCM_S16_STEREO_48K)
    for i in range(20):
        player._tick(now_us=1_000_000.0 + i * 5_000)
    pts = [(b.pts, b.duration) for b in handed]
    assert all(p2 == p1 + d1 for (p1, d1), (p2, _) in itertools.pairwise(pts))
    player.stop()


@requires_gst
def test_input_rate_change_keeps_the_sink():
    player = _player()
    player.start(PCM_S16_STEREO_48K)
    sink = player._sink
    player.start(PcmFormat(sample_rate=44100, channels=2, bit_depth=16))
    assert player._sink is sink
    player.stop()


@requires_gst
def test_resync_never_rebuilds_the_pipeline():
    player = _player()
    player.start(PCM_S16_STEREO_48K)
    pipeline = player._pipeline
    player.submit(2_000_000, bytes(19200))
    player._tick(now_us=1_000_000.0)
    assert player.resync(10_000) is True
    player._tick(now_us=1_005_000.0)
    assert player._pipeline is pipeline
    player.stop()


@requires_gst
def test_a_sink_without_clock_reports_fallback():
    player = _player(port_factory=lambda sink: FakePortClock(never=True))
    player.start(PCM_S16_STEREO_48K)
    for i in range(500):
        player._tick(now_us=1_000_000.0 + i * 5_000)
    assert player.metrics()["playout"]["state"] == "fallback"
    player.stop()


# -- further behaviour -------------------------------------------------------------------


@requires_gst
def test_blocks_reach_the_sink_from_zero_with_their_durations():
    handed = []
    player = _player(sink_factory=_recording_fakesink(handed))
    player.start(PCM_S16_STEREO_48K)
    _drive_paced(player, 20)
    _wait_until(lambda: len(handed) >= 5)
    assert handed[0].pts == 0
    assert all(b.duration == 10_000_000 for b in handed[:5])  # BLOCK_MS at 48 kHz
    player.stop()


@requires_gst
def test_a_sink_that_never_blocks_is_fed_no_faster_than_time_plus_the_lead():
    handed = []
    player = _player(sink_factory=_recording_fakesink(handed))
    player.start(PCM_S16_STEREO_48K)
    _drive_paced(player, 200)  # 1 s on the fake timeline
    _wait_until(lambda: len(handed) >= 50)
    time.sleep(0.05)
    end_ns = handed[-1].pts + handed[-1].duration
    assert end_ns <= 1_200_000_000  # 1 s elapsed + lead + slack, not 8x real time
    player.stop()


@requires_gst
def test_a_sink_with_a_clock_does_not_fall_back():
    player = _player()
    player.start(PCM_S16_STEREO_48K)
    for i in range(500):
        player._tick(now_us=1_000_000.0 + i * 5_000)
    playout = player.metrics()["playout"]
    assert playout["state"] != "fallback"
    assert playout["fallback_reason"] is None
    player.stop()


@requires_gst
def test_fallback_names_the_reason():
    player = _player(port_factory=lambda sink: FakePortClock(never=True))
    player.start(PCM_S16_STEREO_48K)
    for i in range(390):  # 1.95 s: not yet
        player._tick(now_us=1_000_000.0 + i * 5_000)
    assert player.metrics()["playout"]["state"] != "fallback"
    for i in range(390, 430):
        player._tick(now_us=1_000_000.0 + i * 5_000)
    playout = player.metrics()["playout"]
    assert playout["state"] == "fallback"
    assert "clock" in playout["fallback_reason"]
    player.stop()


@requires_gst
def test_metrics_expose_stream_player_keys_and_playout():
    player = _player()
    assert set(player.metrics()) >= STREAM_PLAYER_METRIC_KEYS
    player.start(PCM_S16_STEREO_48K)
    player.submit(1_100_000, bytes(19200))
    for i in range(40):
        player._tick(now_us=1_000_000.0 + i * 5_000)
    metrics = player.metrics()
    assert set(metrics) >= STREAM_PLAYER_METRIC_KEYS
    assert metrics["rendered_buffers"] > 0
    assert metrics["playout"]["mode"] == "measure"
    assert metrics["playout"]["state"] == "playing"
    player.stop()


@requires_gst
def test_stop_is_idempotent_and_closes_the_output():
    player = _player()
    player.stop()  # before any start
    player.start(PCM_S16_STEREO_48K)
    player._tick(now_us=1_000_000.0)
    player.stop()
    player.stop()
    assert player._pipeline is None
    assert player.needs_output() is True
    with pytest.raises(RuntimeError):
        player.submit(0, bytes(384))


@requires_gst
def test_stop_joins_the_feeder_thread():
    joined = []

    class _Thread(_ManualThread):
        def join(self, timeout=None):
            joined.append(timeout)

    player = _player(thread_factory=lambda *a, **k: _Thread())
    player.start(PCM_S16_STEREO_48K)
    player.stop()
    assert len(joined) == 1


@requires_gst
def test_public_methods_only_enqueue_until_the_feeder_ticks():
    handed = []
    player = _player(sink_factory=_recording_fakesink(handed))
    player.start(PCM_S16_STEREO_48K)
    player.submit(1_000_000, bytes(19200))
    player.clear()
    player.set_volume(0.5, False)
    time.sleep(0.05)
    assert handed == []  # nothing reached GStreamer from the caller thread
    assert player.metrics()["rendered_buffers"] == 0
    player._tick(now_us=1_000_000.0)
    assert player.metrics()["rendered_buffers"] > 0
    player.stop()


@requires_gst
def test_volume_is_applied_by_the_feeder():
    from sendspin_bridge.services.audio.player.gst_support import Gst

    def _sink_with_volume():
        sink = Gst.ElementFactory.make("pulsesink", "sink")
        if sink is None:
            pytest.skip("pulsesink is not available")
        return sink

    player = _player()
    player.start(PCM_S16_STEREO_48K)
    # Swap in an element with volume/mute to observe what the feeder sets.
    probe = _sink_with_volume()
    player._sink = probe
    player.set_volume(0.25, True)
    assert probe.get_property("mute") is False
    player._tick(now_us=1_000_000.0)
    assert probe.get_property("volume") == pytest.approx(0.25)
    assert probe.get_property("mute") is True
    player._sink = None  # not part of the pipeline: do not tear it down
    player.stop()


@requires_gst
def test_resync_without_audio_reports_nothing_playing():
    player = _player()
    assert player.resync(10_000) is False  # no output
    player.start(PCM_S16_STEREO_48K)
    player._tick(now_us=1_000_000.0)
    assert player.resync(10_000) is False
    player.submit(2_000_000, bytes(19200))
    assert player.resync(10_000) is True  # a submit still waiting for the feeder counts
    player.clear()
    assert player.resync(10_000) is False
    player.stop()


@requires_gst
def test_daemon_facing_output_lifecycle():
    player = _player()
    assert player.needs_output() is True
    assert player.stream_generation == 0
    assert player.awaiting_reopen is None
    output = player.prepare_output(PCM_S16_STEREO_48K)
    assert player.needs_output() is True  # prepare touches no player state
    player.adopt_output(output, PCM_S16_STEREO_48K)
    assert player.needs_output() is False
    assert player.stream_generation == 1
    player.start(PCM_S16_STEREO_48K)  # the running output serves it
    assert player.stream_generation == 1
    player.forget_reopen()
    spare = player.prepare_output(PCM_S16_STEREO_48K)
    player.discard_output(spare)
    assert isinstance(player.now_us(), int)
    player.submit(player.now_us() + 500_000, bytes(19200))
    report = player.start_report()
    assert report is not None and report["first_lead_ms"] == pytest.approx(500.0, abs=50.0)
    assert player.audio_clock_ns() is None  # fakesink provides no clock
    player.stop()
    assert player.start_report() is None


@requires_gst
def test_end_stream_keeps_output_warm_and_stop_closes_it():
    player = _player()
    player.start(PCM_S16_STEREO_48K)
    pipeline = player._pipeline
    player.close_stream()
    assert player._pipeline is pipeline
    assert player.needs_output() is False
    player.end_stream()
    assert player._pipeline is pipeline
    player._tick(now_us=1_000_000.0)
    assert player.is_drained() is True
    player.stop()
    assert player._pipeline is None


@requires_gst
def test_is_drained_follows_queued_audio():
    player = _player()
    assert player.is_drained() is True
    player.start(PCM_S16_STEREO_48K)
    player.submit(5_000_000, bytes(19200))
    assert player.is_drained() is False
    player._tick(now_us=1_000_000.0)
    assert player.is_drained() is False
    player.clear()
    player._tick(now_us=1_005_000.0)
    assert player.is_drained() is True
    player.stop()


def test_k0_is_the_resampler_latency_never_negative():
    from sendspin_bridge.services.audio.playout.gst_output import k0_from_latencies

    assert k0_from_latencies(resample_ns=0, convert_ns=0) == 0
    assert k0_from_latencies(resample_ns=1_500_000, convert_ns=500_000) == 1_000_000
    assert k0_from_latencies(resample_ns=None, convert_ns=0) == 0
    assert k0_from_latencies(resample_ns=100, convert_ns=500) == 0


def test_output_rate_from_the_sink_sample_spec_else_48000():
    from sendspin_bridge.services.audio.playout.gst_output import output_rate

    assert output_rate(None) == 48000
    assert output_rate("bluez_sink.X", probe=lambda device: 44100) == 44100
    assert output_rate("bluez_sink.X", probe=lambda device: None) == 48000

    def _boom(device):
        raise OSError("no PulseAudio")

    assert output_rate("bluez_sink.X", probe=_boom) == 48000


# -- pipeline.py --------------------------------------------------------------------------


@requires_gst
def test_playout_pulsesink_runs_unsynced_and_provides_its_clock():
    from sendspin_bridge.services.audio.player.gst_support import Gst
    from sendspin_bridge.services.audio.player.pipeline import playout_pulsesink_factory

    if Gst.ElementFactory.find("pulsesink") is None:
        pytest.skip("pulsesink is not available")
    sink = playout_pulsesink_factory(device="bluez_sink.X.a2dp_sink", client_name="spk", buffer_time_us=800_000)()
    assert sink.get_property("sync") is False
    assert sink.get_property("provide-clock") is True
    assert int(sink.get_property("slave-method")) == 2  # none
    assert sink.get_property("buffer-time") == 800_000
    assert sink.get_property("device") == "bluez_sink.X.a2dp_sink"
    assert sink.get_property("client-name") == "spk"


@requires_gst
def test_playout_pipeline_fixes_the_output_format_and_the_system_clock():
    from sendspin_bridge.services.audio.player.gst_support import Gst
    from sendspin_bridge.services.audio.player.pipeline import build_playout_pipeline

    pipeline, appsrc = build_playout_pipeline(sink=_fakesink(), out_rate=44100)
    assert all(pipeline.get_by_name(name) is not None for name in ("src", "convert", "resample", "outcaps", "sink"))
    caps = pipeline.get_by_name("outcaps").get_property("caps").get_structure(0)
    assert (caps.get_value("format"), caps.get_value("channels"), caps.get_value("rate")) == ("S16LE", 2, 44100)
    assert appsrc.get_property("is-live") is True
    assert appsrc.get_property("format") == Gst.Format.TIME
    assert pipeline.get_clock() is None or pipeline.get_clock() == Gst.SystemClock.obtain()
    pipeline.set_state(Gst.State.PLAYING)
    assert pipeline.get_clock() == Gst.SystemClock.obtain()
    pipeline.set_state(Gst.State.NULL)


@requires_gst
def test_the_real_feeder_thread_feeds_and_stops():
    import threading

    handed = []
    player = _player(sink_factory=_recording_fakesink(handed), thread_factory=threading.Thread)
    player.start(PCM_S16_STEREO_48K)
    player.submit(player.now_us() + 100_000, bytes(19200))
    _wait_until(lambda: player.metrics()["rendered_buffers"] >= 10)
    _wait_until(lambda: player.metrics()["playout"]["state"] == "playing")
    feeder = player._thread
    player.stop()
    assert not feeder.is_alive()
    pts = [(b.pts, b.duration) for b in handed]
    assert len(pts) >= 10
    assert all(p2 == p1 + d1 for (p1, d1), (p2, _) in itertools.pairwise(pts))


# -- R13: tail mute on clear ---------------------------------------------------------------


class _SetPort:
    """A port clock whose audio position the test sets (k stays 0 while it trails the data)."""

    def __init__(self) -> None:
        self.a_ns = 0
        self._t_us = 1_000_000.0

    def read(self) -> PortSample:
        self._t_us += 100_000.0
        return PortSample(t_us=self._t_us, a_ns=self.a_ns, mono_us=self._t_us, bracket_us=10.0)


class _MuteProbe:
    """Stands in for pulsesink's volume/mute properties."""

    def __init__(self) -> None:
        self.props: dict[str, object] = {}
        self.mute_history: list[bool] = []

    def find_property(self, name: str):
        return True if name in ("volume", "mute") else None

    def set_property(self, name: str, value) -> None:
        self.props[name] = value
        if name == "mute":
            self.mute_history.append(bool(value))

    def get_property(self, name: str):
        return self.props.get(name)


class _TailRig:
    def __init__(self) -> None:
        self.port = _SetPort()
        self.player = _player(port_factory=lambda sink: self.port)
        self.player.start(PCM_S16_STEREO_48K)
        self.probe = _MuteProbe()
        self.player._sink = self.probe
        self.now = 1_000_000.0
        self.player.submit(int(self.now) + 100_000, bytes(192_000))  # 1 s of audio

    def run(self, ticks: int) -> None:
        for _ in range(ticks):
            self.now += 5_000
            self.player._tick(now_us=self.now)
            time.sleep(0.001)

    def clear(self) -> int:
        """Clear and let the feeder apply it; returns x_end (the write head at the clear)."""
        self.player.clear()
        x_end = self.player._x_w_ns
        self.run(1)
        return x_end

    @property
    def muted(self) -> bool:
        return bool(self.probe.get_property("mute"))

    def close(self) -> None:
        self.player._sink = None
        self.player.stop()


@requires_gst
def test_a_clear_mutes_the_stream_until_the_port_passes_the_end_plus_20_ms():
    rig = _TailRig()
    rig.run(40)
    assert not rig.muted
    x_end = rig.clear()
    assert rig.muted
    rig.run(20)
    rig.port.a_ns = x_end + 19_000_000
    rig.run(25)
    assert rig.muted, "the port has not yet passed x_end + 20 ms"
    rig.port.a_ns = x_end + 20_500_000
    rig.run(25)
    assert not rig.muted
    rig.close()


@requires_gst
def test_a_user_muted_stream_stays_muted_after_the_tail():
    rig = _TailRig()
    rig.player.set_volume(0.5, True)
    rig.run(40)
    x_end = rig.clear()
    rig.run(20)
    rig.port.a_ns = x_end + 30_000_000
    rig.run(25)
    assert rig.muted
    assert rig.probe.get_property("volume") == pytest.approx(0.5)
    assert False not in rig.probe.mute_history
    rig.close()


@requires_gst
def test_a_user_unmute_during_the_tail_waits_for_the_tail_to_end():
    rig = _TailRig()
    rig.player.set_volume(0.5, True)
    rig.run(40)
    x_end = rig.clear()
    rig.player.set_volume(0.7, False)
    rig.run(20)
    assert rig.muted
    assert rig.probe.get_property("volume") == pytest.approx(0.7)
    rig.port.a_ns = x_end + 30_000_000
    rig.run(25)
    assert not rig.muted
    rig.close()


@requires_gst
def test_a_user_mute_during_the_tail_outlasts_it():
    rig = _TailRig()
    rig.player.set_volume(0.5, False)
    rig.run(40)
    x_end = rig.clear()
    rig.player.set_volume(0.5, True)
    rig.run(20)
    rig.port.a_ns = x_end + 30_000_000
    rig.run(25)
    assert rig.muted
    assert False not in rig.probe.mute_history[1:]
    rig.close()


_PACTL_SINKS_SHORT = (
    "1\tsendspin_fallback\tmodule-null-sink.c\ts16le 2ch 44100Hz\tIDLE\n"
    "11\tbluez_sink.30_21_0E_0A_AE_5A.a2dp_sink\tmodule-bluez5-device.c\ts16le 2ch 48000Hz\tRUNNING\n"
    "12\tbluez_sink.FC_58_FA_EB_08_6C.a2dp_sink\tmodule-bluez5-device.c\ts16le 2ch 44100Hz\tRUNNING\n"
)


def test_sink_rate_is_read_from_pactl_short_listing():
    """pulsectl's sample_spec points at freed memory (HAOS read 32655 Hz, 96 ch)."""
    from sendspin_bridge.services.audio.playout.gst_output import sink_rate_from_pactl

    assert sink_rate_from_pactl(_PACTL_SINKS_SHORT, "bluez_sink.FC_58_FA_EB_08_6C.a2dp_sink") == 44100
    assert sink_rate_from_pactl(_PACTL_SINKS_SHORT, "bluez_sink.30_21_0E_0A_AE_5A.a2dp_sink") == 48000
    assert sink_rate_from_pactl(_PACTL_SINKS_SHORT, "bluez_sink.missing") is None
    assert sink_rate_from_pactl("garbage\n", "bluez_sink.FC_58_FA_EB_08_6C.a2dp_sink") is None


@requires_gst
def test_every_feeder_tick_reports_what_the_sink_took():
    # R3: an underrun's silence played after the last reading is seen at the first delivery,
    # so the engine hears of deliveries every tick, not only at the 100 ms readings.
    player = _player()
    player.start(PCM_S16_STEREO_48K)
    player.submit(2_000_000, bytes(19200))
    seen: list[tuple[float, int]] = []
    engine = player._engine
    real = engine.delivered
    engine.delivered = lambda now_us, delivered_ns: (seen.append((now_us, delivered_ns)), real(now_us, delivered_ns))
    ticks = [1_000_000.0 + i * 5_000 for i in range(6)]
    for now_us in ticks:
        player._tick(now_us=now_us)
        time.sleep(0.002)
    assert [t for t, _ in seen] == ticks
    assert all(0 <= d <= player._x_w_ns for _, d in seen)
    player.stop()


@requires_gst
def test_buffers_reaching_the_sink_are_reported_while_the_engine_asks():
    # R3: the feeder's delivered report races the streaming thread; the buffer probe dates the
    # arrival itself (on the streaming thread), whichever side of a tick it happens on.
    handed = []
    player = _player(sink_factory=_recording_fakesink(handed))
    player.start(PCM_S16_STEREO_48K)
    player.submit(2_000_000, bytes(19200))
    engine = player._engine
    noted: list[tuple[int, object]] = []
    engine.arrival_wanted = lambda now_us: True
    engine.note_arrival = lambda x_ns, sample: noted.append((x_ns, sample))
    _drive_paced(player, 10)
    _wait_until(lambda: len(handed) >= 4)
    player._tick(now_us=2_000_000.0)  # drains what arrived since the last tick
    assert noted, "no arrival reported"
    # The probe reports a buffer on the streaming thread; the fake sink's Python-side record of
    # that push can trail it. Wait for the two views to settle instead of sampling them once.
    _wait_until(lambda: all(x in {b.pts for b in handed} for x, _sample in noted))
    pushed = {b.pts for b in handed}
    assert all(x in pushed and sample is not None for x, sample in noted)
    xs = [x for x, _ in noted]
    assert xs == sorted(xs)
    player.stop()


@requires_gst
def test_no_arrival_is_reported_while_the_engine_does_not_ask():
    player = _player()
    player.start(PCM_S16_STEREO_48K)
    engine = player._engine
    noted = []
    engine.arrival_wanted = lambda now_us: False
    engine.note_arrival = lambda x_ns, sample: noted.append(x_ns)
    _drive_paced(player, 10)
    assert noted == []
    player.stop()


# -- the arrival probe's callback (R3): never in the way of the audio ------------------------


class _Info:
    def __init__(self, pts: int | None = 0, *, raises: bool = False) -> None:
        self.pts, self.raises, self.asked = pts, raises, 0

    def get_buffer(self):
        self.asked += 1
        if self.raises:
            raise RuntimeError("no buffer")
        return SimpleNamespace(pts=self.pts)


class _Target:
    def __init__(self, *, armed: bool = True, raises: bool = False) -> None:
        self.armed, self.raises, self.seen = armed, raises, []

    def on_buffer(self, pts_ns: int) -> None:
        if self.raises:
            raise RuntimeError("probe broke")
        self.seen.append(pts_ns)


@requires_gst
@pytest.mark.parametrize(("target_kw", "info_kw"), [({"raises": True}, {}), ({}, {"raises": True})])
def test_the_arrival_callback_never_drops_a_buffer(caplog, target_kw, info_kw):
    from sendspin_bridge.services.audio.player.gst_support import Gst
    from sendspin_bridge.services.audio.playout.gst_output import _arrival_callback

    target = _Target(**target_kw)
    callback = _arrival_callback(lambda: target)
    with caplog.at_level("WARNING"):
        for _ in range(3):
            assert callback(None, _Info(10_000_000, **info_kw)) == Gst.PadProbeReturn.OK
    warnings = [r for r in caplog.records if "arrival probe" in r.getMessage()]
    assert len(warnings) == 1  # rate-limited


@requires_gst
def test_the_arrival_callback_does_not_look_at_buffers_while_disarmed():
    from sendspin_bridge.services.audio.player.gst_support import Gst
    from sendspin_bridge.services.audio.playout.gst_output import _arrival_callback

    target = _Target(armed=False)
    info = _Info(10_000_000)
    assert _arrival_callback(lambda: target)(None, info) == Gst.PadProbeReturn.OK
    assert info.asked == 0 and target.seen == []
    target.armed = True
    assert _arrival_callback(lambda: target)(None, info) == Gst.PadProbeReturn.OK
    assert target.seen == [10_000_000]


@requires_gst
def test_stop_removes_the_arrival_probe(monkeypatch):
    from sendspin_bridge.services.audio.playout import gst_output

    removed = []
    real_detach = gst_output._detach_arrival_probe
    monkeypatch.setattr(
        gst_output, "_detach_arrival_probe", lambda handle: (removed.append(handle), real_detach(handle))
    )
    player = _player()
    player.start(PCM_S16_STEREO_48K)
    handle = player._arrival_probe
    assert handle is not None
    _pad, probe_id = handle
    assert probe_id > 0
    player.stop()
    assert removed == [handle] and player._arrival_probe is None


# -- B5b: the air feed ------------------------------------------------------------------------


class _SpyFeed:
    def __init__(self) -> None:
        self.reopened: list[int] = []

    def reopen(self, min_tap_gen: int) -> None:
        self.reopened.append(min_tap_gen)

    def take(self):  # never reached: the engine is built but not driven
        raise AssertionError


class _FakeTap:
    def __init__(self, feed) -> None:
        self.gen = 5
        self.error = None
        self._feed = feed
        self.order: list[str] = []

    def reset(self) -> None:
        self.gen += 1
        self.order.append(f"reset:{len(self._feed.reopened)}")


@requires_gst
def test_adopt_output_hands_the_feed_to_the_engine_and_reopens_it_after_the_tap_reset():
    feed = _SpyFeed()
    tap = _FakeTap(feed)
    player = _player(settings=PlayoutSettings(mode="loop"), air_tap=tap, air_feed=feed)
    output = player.prepare_output(PCM_S16_STEREO_48K)
    player.adopt_output(output, PCM_S16_STEREO_48K)
    assert player._engine._bias._feed is feed
    assert tap.order == ["reset:0"]  # the reset came first
    assert feed.reopened == [6]  # the tap's generation after its reset
    player.stop()


@requires_gst
def test_a_player_without_a_feed_has_no_bias():
    player = _player(settings=PlayoutSettings(mode="loop"))
    output = player.prepare_output(PCM_S16_STEREO_48K)
    player.adopt_output(output, PCM_S16_STEREO_48K)
    assert player._engine._bias is None
    player.stop()
