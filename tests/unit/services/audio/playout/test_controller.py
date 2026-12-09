import pytest

from sendspin_bridge.services.audio.playout.controller import HAMPEL_FLOOR_US, MAX_STEADY_JUMP_US, LoopController


def run(ctrl, samples, t0=0.0, *, commit=True):
    out = []
    for i, e in enumerate(samples):
        t = t0 + 0.1 * i
        dec = ctrl.update(t, e)
        if commit and dec.jump_us is not None:
            ctrl.commit_jump(t, clamped=dec.clamped_from_us is not None)
        out.append(dec)
    return out


def test_measure_never_corrects_small_errors():
    d = run(LoopController(mode="measure"), [3000.0] * 50)
    assert all(x.rate == 0.0 and x.jump_us is None for x in d)
    assert d[-1].error_us == pytest.approx(3000.0, rel=0.05)


def test_single_outlier_is_rejected():
    d = run(LoopController(mode="measure"), [100.0] * 20 + [9000.0] + [100.0] * 5)
    assert d[20].rejected
    assert d[-1].error_us == pytest.approx(100.0, abs=20)


def test_persistent_step_over_the_threshold_jumps_once():
    ctrl = LoopController(mode="measure")
    d = run(ctrl, [0.0] * 20 + [25_000.0] * 60)  # persistent over JUMP_PERSIST_S (#556)
    jumps = [x.jump_us for x in d if x.jump_us is not None]
    assert jumps == [pytest.approx(25_000.0, rel=0.01)]


def test_second_steady_jump_within_10_s_is_refused_and_marks_degraded():
    ctrl = LoopController(mode="measure")
    run(ctrl, [0.0] * 20 + [25_000.0] * 60)
    ctrl.placed(8.0)
    d = run(ctrl, [-25_000.0] * 60, t0=8.1)  # persistent over JUMP_PERSIST_S, inside 10 s
    assert all(x.jump_us is None for x in d) and d[-1].degraded


def test_hampel_floor_pins_the_gate_width():
    assert HAMPEL_FLOOR_US == 8000.0
    ok = run(LoopController(mode="measure"), [3000.0] * 20 + [10_000.0])
    assert not ok[-1].rejected
    bad = run(LoopController(mode="measure"), [3000.0] * 20 + [12_000.0])
    assert bad[-1].rejected


def test_negative_steady_error_jumps_negative_after_interval():
    ctrl = LoopController(mode="measure")
    ctrl.placed(0.0)
    d = run(ctrl, [-30_000.0] * 51, t0=10.0)  # persistent over JUMP_PERSIST_S (#556)
    assert [x.jump_us for x in d if x.jump_us is not None] == [pytest.approx(-30_000.0)]


def test_step_of_five_outliers_is_accepted_and_reseeds():
    d = run(LoopController(mode="measure"), [0.0] * 20 + [15_000.0] * 8)
    assert [x.rejected for x in d[20:25]] == [True] * 4 + [False]
    assert d[-1].error_us > 5000.0


def test_steady_jump_over_the_bound_is_clamped():
    assert MAX_STEADY_JUMP_US == 50_000.0
    ctrl = LoopController(mode="measure")
    ctrl.placed(0.0)
    d = run(ctrl, [-80_000.0] * 60, t0=10.0)
    jumps = [x for x in d if x.jump_us is not None]
    assert [x.jump_us for x in jumps] == [pytest.approx(-50_000.0)]
    assert jumps[0].clamped_from_us == pytest.approx(-80_000.0) and not jumps[0].degraded
    ok = run(LoopController(mode="measure"), [0.0] * 20 + [45_000.0] * 60)
    assert [(x.jump_us, x.clamped_from_us) for x in ok if x.jump_us is not None] == [(pytest.approx(45_000.0), None)]


def test_loop_mode_asks_for_a_slow_rate_correction_instead_of_a_jump():
    """Stage B2 (#546): inside the jump threshold the error is removed by speed, not a jump."""
    ctrl = LoopController(mode="loop")
    d = run(ctrl, [0.0] * 20 + [4_000.0] * 30)  # 4 ms late, never beyond the 10 ms jump threshold
    assert all(x.jump_us is None for x in d)
    assert d[-1].rate > 0  # positive drops frames: catch up
    assert ctrl.rate_estimate == 0.0  # the estimate is Stage 3; the decision carries the rate


def test_vetoed_jump_does_not_call_placed_or_start_holdoff():
    ctrl = LoopController(mode="measure")
    d = run(ctrl, [0.0] * 20 + [25_000.0] * 60, commit=False)
    jumps = [x.jump_us for x in d if x.jump_us is not None]
    assert len(jumps) > 1
    # Committing once triggers placed() and starts the min-interval holdoff
    ctrl.commit_jump(8.0)
    follow = ctrl.update(8.1, 25_000.0)
    assert follow.jump_us is None


def test_the_rate_correction_works_around_the_error_a_placement_left():
    ctrl = LoopController(mode="loop")
    run(ctrl, [7_000.0] * 10)
    ctrl.placed(1.0, residual_us=7_000.0)  # a delay jump kept a 7 ms residual
    d = ctrl.update(1.1, 7_000.0)
    assert d.rate == 0.0  # the residual is the reference, not drift
    d = ctrl.update(1.2, 15_000.0)  # drift on top of it, past the 0.5 ms dead band
    assert d.rate > 0


def test_measure_mode_never_asks_for_a_rate():
    ctrl = LoopController(mode="measure")
    d = run(ctrl, [0.0] * 20 + [4_000.0] * 30)
    assert all(x.rate == 0.0 for x in d)
