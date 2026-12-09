import struct

from sendspin_bridge.services.audio.latency_calibration import build_calibration_pcm


def test_calibration_pcm_warms_suspended_sink_before_audible_probe():
    sample_rate = 48000
    pcm = build_calibration_pcm(sample_rate=sample_rate, duration_seconds=2)
    samples = [frame[0] for frame in struct.iter_unpack("<hh", pcm)]

    assert max(abs(sample) for sample in samples[: sample_rate // 2]) == 0
    assert max(abs(sample) for sample in samples[sample_rate // 2 :]) >= 20000
