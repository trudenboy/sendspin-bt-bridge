from sendspin_bridge.config.players import (
    record_air_host_offset,
    resolve_air_host_offset,
    valid_air_host_offset_map,
)


def test_host_offset_requires_three_samples_and_low_mad():
    key = ("sbc", 48000, "00:02:72:0A:E4:3B")
    m = record_air_host_offset(None, key, 12.0, "2026-10-30T12:52:39+00:00")
    assert resolve_air_host_offset({"air_host_offset": m}, *key) is None
    m = record_air_host_offset(m, key, 14.0, "2026-10-30T12:53:39+00:00")
    assert resolve_air_host_offset({"air_host_offset": m}, *key) is None
    m = record_air_host_offset(m, key, 13.0, "2026-10-30T12:54:39+00:00")
    assert resolve_air_host_offset({"air_host_offset": m}, *key) == 13.0


def test_host_offset_rejects_high_mad_and_clamps_to_300_ms():
    key = ("sbc", 44100, "00:02:72:0A:E4:3B")
    m = record_air_host_offset(None, key, 500.0, "2026-10-30T12:52:39+00:00")
    assert valid_air_host_offset_map(m)["sbc:44100:00:02:72:0A:E4:3B"]["offset_ms"] == 300.0
    m = record_air_host_offset(m, key, 10.0, "2026-10-30T12:53:39+00:00")
    m = record_air_host_offset(m, key, -200.0, "2026-10-30T12:54:39+00:00")
    # MAD > 15 ms -> returns None rather than seeding a noisy offset
    assert resolve_air_host_offset({"air_host_offset": m}, *key) is None
