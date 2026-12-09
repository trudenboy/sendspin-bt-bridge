import logging
import math

import pytest

from sendspin_bridge.services.audio.playout.air_bias import (
    AIR_ERROR_STALE_US,
    AIR_SOFT_CORR_MAX_US,
    MAX_BIAS_US,
    SEED_MAX_WINDOWS,
    STEP_WINDOWS,
    AirBias,
    AirFeed,
    AirSample,
)

KEY = ("sbc", 44100, "C0:FB:F9:62:D7:D6")
INFO = logging.INFO


class FakeHistory:
    def __init__(self, e_us=5_000.0):
        self.e_us = e_us

    def median_over(self, lo, hi):
        return None if self.e_us is None else (self.e_us, 30)


def win(i, h_us, *, conf=1.0, gen=1):
    return AirSample(gen, 20e9 + i * 1e9, 23e9 + i * 1e9, 20e6 + i * 1e6, h_us, conf)


def bias(*, host_offset_ms=None):
    feed = AirFeed()
    feed.set_key(*KEY)
    feed.set_lock("locked", 1.0)
    if host_offset_ms is not None:
        feed.set_host_offset(host_offset_ms)
    return AirBias(feed), feed


def run(b, feed, hist, samples, t0=20.0, beta_us=0.0, measurement_mode=False):
    actions = []
    for k, s in enumerate(samples):
        feed.push(s)
        a = b.update(t0 + k, hist, beta_us=beta_us, measurement_mode=measurement_mode)
        if a is not None:
            actions.append(a)
    return actions


def seeded(*, h_us=0.0, e_us=5_000.0):
    b, feed = bias()
    run(b, feed, FakeHistory(e_us), [win(i, h_us) for i in range(3)])
    assert b.state == "active" and b.value_us == pytest.approx(e_us - h_us)
    return b, feed


def more(b, feed, i0, n, h=0.0, e=5_000.0, **kw):
    return run(b, feed, FakeHistory(e), [win(i0 + k, h) for k in range(n)], t0=20.0 + i0, **kw)


def test_three_agreeing_windows_seed_with_one_full_correction():
    b, feed = bias()
    # H = +38.7 ms (> AIR_SOFT_CORR_MAX_US = 8 ms): jump +38.7 ms, b = e_pulse - H
    acts = run(b, feed, FakeHistory(5_000.0), [win(i, 38_700.0 + d) for i, d in enumerate((0.0, 300.0, -400.0))])
    assert b.state == "active"
    assert len(acts) == 1 and acts[0].reason == "air_seed"
    assert acts[0].jump_us == pytest.approx(38_700.0, abs=1.0)
    assert b.value_us == pytest.approx(5_000.0 - 38_700.0, abs=1.0)


def test_seeded_now_only_for_the_seeding_update():
    b, feed = bias()
    for i in range(3):
        feed.push(win(i, 0.0))
        b.update(20.0 + i, FakeHistory())
        assert b.seeded_now is (i == 2)
    feed.push(win(3, 0.0))
    b.update(23.0, FakeHistory())
    assert b.seeded_now is False


def test_the_seed_folds_the_baseline():
    b, feed = bias()
    h = 12_000.0
    run(b, feed, FakeHistory(35_000.0), [win(i, h) for i in range(3)], beta_us=30_000.0)
    assert b.value_us == pytest.approx(35_000.0 - h, abs=1.0)


def test_inside_dead_band_and_soft_corr_band_give_no_jump():
    b1, feed1 = bias()
    assert run(b1, feed1, FakeHistory(), [win(i, 1_500.0) for i in range(3)]) == []
    assert b1.state == "active"

    b2, feed2 = bias()
    # Between DEAD_BAND_US (2 ms) and AIR_SOFT_CORR_MAX_US (8 ms): let rate slew fix smoothly without jump
    assert run(b2, feed2, FakeHistory(5_000.0), [win(i, AIR_SOFT_CORR_MAX_US) for i in range(3)]) == []
    assert b2.state == "active" and b2.value_us == pytest.approx(5_000.0 - AIR_SOFT_CORR_MAX_US)


def test_measurement_mode_suppresses_seed_jump():
    b, feed = bias()
    acts = run(b, feed, FakeHistory(5_000.0), [win(i, 40_000.0) for i in range(3)], measurement_mode=True)
    assert acts == []
    assert b.state == "active"
    assert b.value_us == pytest.approx(-35_000.0)


def test_bias_is_clamped_to_plus_minus_300_ms():
    b, feed = bias()
    acts = run(b, feed, FakeHistory(0.0), [win(i, 450_000.0) for i in range(3)])
    assert b.value_us == pytest.approx(-MAX_BIAS_US)
    assert len(acts) == 1 and acts[0].jump_us == pytest.approx(MAX_BIAS_US)


def test_pre_seed_from_cached_host_offset():
    b, feed = bias(host_offset_ms=40.0)
    feed.set_lock("no_signal", None)
    assert b.update(10.0, FakeHistory()) is None
    assert b.state == "seeded"
    assert b.value_us == pytest.approx(-40_000.0)


def test_pre_seed_before_lock_starts_seeded_then_refines_on_triple():
    b, feed = bias(host_offset_ms=25.0)
    feed.set_lock("locked", 1.0)
    feed.push(win(0, 1_000.0))
    assert b.update(20.0, FakeHistory(5_000.0)) is None
    assert b.state == "seeded"
    assert b.value_us == pytest.approx(-25_000.0)


def test_disagreeing_windows_slide_and_fall_back_after_12():
    b, feed = bias()
    hs = [(-6_000.0 if i % 2 else -10_000.0) for i in range(SEED_MAX_WINDOWS)]  # 4 ms apart: never agree
    acts = run(b, feed, FakeHistory(), [win(i, h) for i, h in enumerate(hs)])
    assert acts == [] and b.state == "active" and b.snapshot()["air_host_offset"] is None


def test_low_confidence_or_thin_coverage_is_not_eligible():
    b, feed = bias()
    run(b, feed, FakeHistory(), [win(i, -6_000.0, conf=0.4) for i in range(5)])
    run(b, feed, FakeHistory(e_us=None), [win(i + 5, -6_000.0) for i in range(5)])
    assert b.state == "none" and b.snapshot()["air_bias_skipped"] == 10


def test_tracking_follows_with_tau_30_s():
    b, feed = bias()
    run(b, feed, FakeHistory(5_000.0), [win(i, 0.0) for i in range(3)])
    run(b, feed, FakeHistory(8_000.0), [win(i + 3, 0.0) for i in range(30)], t0=23.0)
    assert b.value_us == pytest.approx(5_000.0 + 3_000.0 * (1 - math.exp(-1.0)), abs=150.0)


def test_one_wrong_window_is_gated_and_does_not_widen_the_gate():
    b, feed = bias()
    run(b, feed, FakeHistory(5_000.0), [win(i, 0.0) for i in range(3)])
    before = b.value_us
    run(b, feed, FakeHistory(5_000.0), [win(3 + k, -50_000.0) for k in range(5)], t0=23.0)
    assert abs(b.value_us - before) < 100.0 and b.snapshot()["air_bias_gated"] == 5


def test_a_persistent_hidden_step_is_absorbed_after_15_windows():
    b, feed = bias()
    run(b, feed, FakeHistory(5_000.0), [win(i, 0.0) for i in range(3)])
    run(b, feed, FakeHistory(5_000.0), [win(i + 3, 25_000.0) for i in range(STEP_WINDOWS)], t0=23.0)
    assert b.value_us == pytest.approx(5_000.0 - 25_000.0, abs=200.0)


def test_host_offset_emitted_once_on_clean_start():
    b, feed = bias()
    run(b, feed, FakeHistory(5_000.0), [win(i, -35_000.0) for i in range(6)])
    s = b.snapshot()["air_host_offset"]
    assert b.state == "active" and s is not None and s["seq"] == 1
    assert (s["codec"], s["rate"], s["adapter"]) == KEY and s["offset_ms"] == pytest.approx(-40.0, abs=0.01)
    run(b, feed, FakeHistory(5_000.0), [win(i + 6, -35_000.0) for i in range(6)], t0=26.0)
    assert b.snapshot()["air_host_offset"]["seq"] == 1


def test_host_offset_not_emitted_after_reading_break():
    b, feed = bias()
    b.on_reading_break("underrun", 20.5e9, 20.0)
    run(b, feed, FakeHistory(5_000.0), [win(i + 2, -35_000.0) for i in range(3)], t0=22.0)
    assert b.state == "active" and b.snapshot()["air_host_offset"] is None


def test_no_key_no_host_offset():
    feed = AirFeed()
    feed.set_lock("locked", 1.0)
    b = AirBias(feed)
    run(b, feed, FakeHistory(), [win(i, -35_000.0) for i in range(3)])
    assert b.snapshot()["air_host_offset"] is None


def test_events_inside_a_window_exclude_it():
    b, feed = bias()
    b.on_event(21.5e9)
    run(b, feed, FakeHistory(), [win(i, 30_000.0) for i in range(3)])
    assert b.state == "seeding"


def test_delay_excludes_spanning_window_and_preserves_b():
    b, feed = seeded(h_us=0.0, e_us=5_000.0)
    b.on_event(23.5e9)
    acts = run(b, feed, FakeHistory(5_000.0), [win(i, 0.0) for i in range(3, 9)], t0=23.0)
    assert acts == [] and b.snapshot()["air_bias_skipped"] == 1
    assert b.value_us == pytest.approx(5_000.0, abs=100.0)


def test_format_change_reseeds_provisionally_at_the_same_error_without_a_jump():
    b, feed = seeded()
    b.on_format(22.5e9)
    assert b.state == "seeding" and b.value_us == pytest.approx(5_000.0)
    assert more(b, feed, 3, 2) == [] and b.state == "seeding"
    assert more(b, feed, 5, 1) == [] and b.state == "active"


def test_format_change_with_a_new_error_seeds_one_jump():
    b, feed = seeded()
    b.on_format(22.5e9)
    acts = more(b, feed, 3, 3, h=15_000.0)
    assert [a.reason for a in acts] == ["air_seed"] and acts[0].jump_us == pytest.approx(15_000.0, abs=1.0)
    assert b.value_us == pytest.approx(-10_000.0, abs=1.0)


def test_underrun_freezes_until_the_reseed():
    b, feed = seeded()
    assert b.handles_breaks
    b.on_reading_break("underrun", 22.5e9, 23.0)
    assert b.frozen and b.handles_breaks and b.state == "seeding"
    assert b.air_error_us is None  # cleared on reading break
    more(b, feed, 3, 3)
    assert b.state == "active" and not b.frozen


def test_air_error_us_expires_after_stale_window():
    b, _feed = seeded(h_us=12_000.0)
    assert b.air_error_us == pytest.approx(12_000.0)
    b.update(22.0 + AIR_ERROR_STALE_US / 1e6 + 1.0, FakeHistory())
    assert b.air_error_us is None


def test_reseed_timeout_with_the_lock_kept_goes_active_with_the_provisional_value():
    b, _feed = seeded()
    b.on_reading_break("stall", 22.5e9, 23.0)
    assert b.update(37.9, FakeHistory()) is None and b.frozen
    assert b.update(38.0, FakeHistory()) is None
    assert b.state == "active" and not b.frozen and b.value_us == pytest.approx(5_000.0)


def test_underrun_then_lock_lost_holds_the_reseed_and_runs_it_when_the_lock_returns():
    b, feed = seeded()
    b.on_reading_break("underrun", 22.5e9, 23.0)
    feed.set_lock("no_lock", None)
    b.update(24.0, FakeHistory())
    assert b.state == "held" and b.reseed_pending and not b.frozen
    assert b.snapshot()["air_bias_reason"] == "not_locked" and not b.handles_breaks
    feed.set_lock("locked", 1.0)
    assert more(b, feed, 3, 1, h=1_000.0) == [] and b.state == "seeding" and not b.reseed_pending
    assert more(b, feed, 4, 1, h=1_000.0) == [] and b.state == "seeding"
    assert more(b, feed, 5, 1, h=1_000.0) == [] and b.state == "active"


def test_a_reseed_after_held_jumps_only_beyond_soft_corr_band():
    b, feed = seeded()
    b.on_format(22.5e9)
    feed.set_lock("no_lock", None)
    b.update(24.0, FakeHistory())
    assert b.state == "held" and b.reseed_pending
    feed.set_lock("locked", 1.0)
    acts = more(b, feed, 3, 3, h=12_000.0)
    assert [a.reason for a in acts] == ["air_seed"] and b.state == "active"


def test_held_in_a_break_or_format_only_marks_the_reseed():
    b, feed = seeded()
    feed.set_lock("no_lock", None)
    b.update(24.0, FakeHistory())
    b.on_format(22.5e9)
    assert b.state == "held" and b.reseed_pending
    b2, feed2 = seeded()
    feed2.set_lock("no_lock", None)
    b2.update(24.0, FakeHistory())
    b2.on_reading_break("pa_step", 22.5e9, 24.0)
    assert b2.state == "held" and b2.reseed_pending and not b2.frozen


def test_lock_lost_holds_b_and_resume_folds_beta(caplog):
    b, feed = seeded()
    with caplog.at_level(INFO):
        feed.set_lock("no_lock", None)
        b.update(24.0, FakeHistory())
    assert any("air bias held (sensor no_lock)" in r.getMessage() for r in caplog.records)
    run(b, feed, FakeHistory(), [win(3 + i, 0.0, conf=0.0) for i in range(60)], t0=25.0)
    assert b.state == "held" and b.value_us == pytest.approx(5_000.0) and not b.reseed_pending
    assert b.snapshot()["air_bias_skipped"] == 60
    feed.set_lock("locked", 1.0)
    acts = run(b, feed, FakeHistory(5_000.0), [win(63, 0.0)], t0=90.0, beta_us=12_000.0)
    assert acts == [] and b.state == "active"
    assert b.value_us == pytest.approx(5_000.0 + 12_000.0) and b.resume_beta() == 12_000.0


def test_holding_counts_as_locked():
    b, feed = seeded()
    feed.set_lock("holding", 0.8)
    more(b, feed, 3, 30, e=8_000.0)
    assert b.state == "active" and b.value_us > 5_500.0


def test_fallback_seeds_b_from_the_median_of_the_last_five():
    b, feed = bias()
    hs = [(-6_000.0 if i % 2 else -10_000.0) for i in range(SEED_MAX_WINDOWS)]
    run(b, feed, FakeHistory(5_000.0), [win(i, h) for i, h in enumerate(hs)])
    assert b.value_us == pytest.approx(5_000.0 - (-6_000.0))


def test_fallback_needs_five_surviving_candidates_and_an_event_resets_the_count():
    b, feed = bias()
    hs = [(-6_000.0 if i % 2 else -10_000.0) for i in range(SEED_MAX_WINDOWS - 1)]
    run(b, feed, FakeHistory(), [win(i, h) for i, h in enumerate(hs)])
    b.on_event(20e9 + 9.5e9)
    run(b, feed, FakeHistory(), [win(20 + i, hs[i]) for i in range(2)], t0=40.0)
    assert b.state == "seeding"


def test_dt_is_clamped_to_five_seconds():
    b, feed = seeded()
    s = AirSample(1, 24e9, 27e9, 20e6 + 500e6, 0.0, 1.0)
    feed.push(s)
    b.update(30.0, FakeHistory(8_000.0))
    assert b.value_us == pytest.approx(5_000.0 + 3_000.0 * (1 - math.exp(-5.0 / 30.0)), abs=1.0)


def test_the_mad_term_widens_the_gate():
    b, feed = seeded()
    run(b, feed, FakeHistory(0.0), [win(3, 0.0)], t0=23.0)
    for k in range(20):
        run(b, feed, FakeHistory(10_000.0 if k % 2 else 0.0), [win(4 + k, 0.0)], t0=24.0 + k)
    gated = b.snapshot()["air_bias_gated"]
    run(b, feed, FakeHistory(25_000.0), [win(30, 0.0)], t0=50.0)
    assert b.snapshot()["air_bias_gated"] == gated
    c, cfeed = seeded()
    run(c, cfeed, FakeHistory(25_000.0), [win(3, 0.0)], t0=23.0)
    assert c.snapshot()["air_bias_gated"] == 1


def test_a_pa_step_before_the_first_seed_does_not_restart_the_triple():
    h = 20_000.0
    b, feed = bias()
    hist = FakeHistory()
    run(b, feed, hist, [win(0, h), win(1, h)])
    b.on_reading_break("pa_step", 21.5e9, 22.0)
    acts = run(b, feed, hist, [win(2, h)], t0=22.0)
    assert b.state == "active"
    assert [a.reason for a in acts] == ["air_seed"]

    b2, feed2 = bias()
    run(b2, feed2, hist, [win(0, h), win(1, h)])
    b2.on_reading_break("underrun", 21.5e9, 22.0)
    assert run(b2, feed2, hist, [win(2, h)], t0=22.0) == []
    assert b2.state == "seeding"


def test_a_hidden_step_is_absorbed_despite_a_few_noisy_windows():
    b, feed = bias()
    run(b, feed, FakeHistory(5_000.0), [win(i, 0.0) for i in range(3)])
    offs = [25_000.0] * 15
    offs[2], offs[7], offs[11] = 29_500.0, 20_500.0, 30_000.0
    run(b, feed, FakeHistory(5_000.0), [win(i + 3, o) for i, o in enumerate(offs)], t0=23.0)
    assert b.value_us == pytest.approx(5_000.0 - 25_000.0, abs=200.0)


def test_a_scattered_run_is_not_a_step():
    b, feed = bias()
    run(b, feed, FakeHistory(5_000.0), [win(i, 0.0) for i in range(3)])
    offs = [25_000.0 + (8_000.0 if i % 2 else -8_000.0) for i in range(15)]
    run(b, feed, FakeHistory(5_000.0), [win(i + 3, o) for i, o in enumerate(offs)], t0=23.0)
    assert b.value_us == pytest.approx(5_000.0, abs=200.0)
