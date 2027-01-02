"""Tests for services/pulse.py — PulseAudio helpers."""

import asyncio
import sys
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

# Stub pulsectl libraries before importing the module under test.
sys.modules.setdefault("pulsectl", MagicMock())
sys.modules.setdefault("pulsectl_asyncio", MagicMock())

# Another test file (test_daemon_process) may stub services.pulse with a
# MagicMock at module-import time.  Force-reload the real module here.
sys.modules.pop("sendspin_bridge.services.audio.pulse", None)

import sendspin_bridge.services.audio.pulse as _pulse_mod  # noqa: E402
from sendspin_bridge.services.audio.pulse import _fallback_set_volume  # noqa: E402


def _pulse_context(pulse: MagicMock) -> MagicMock:
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=pulse)
    context.__aexit__ = AsyncMock(return_value=False)
    return context


@pytest.mark.asyncio
async def test_move_pid_sink_inputs_normalizes_only_bridge_streams():
    """The sink remains the sole gain point; unrelated app streams are untouched."""
    own_input = SimpleNamespace(index=11, sink=7, proplist={"application.process.id": "1234"})
    other_input = SimpleNamespace(index=12, sink=7, proplist={"application.process.id": "9999"})
    target = SimpleNamespace(index=7, name="bluez_sink.target")
    pulse = MagicMock()
    pulse.sink_input_list = AsyncMock(return_value=[own_input, other_input])
    pulse.sink_list = AsyncMock(return_value=[target])
    pulse.volume_set_all_chans = AsyncMock()
    pulse.sink_input_move = AsyncMock()

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
    ):
        moved = await _pulse_mod.amove_pid_sink_inputs(1234, target.name)

    assert moved == 0
    pulse.volume_set_all_chans.assert_awaited_once_with(own_input, 1.0)
    pulse.sink_input_move.assert_not_awaited()


@pytest.mark.asyncio
async def test_move_pid_sink_inputs_normalizes_before_routing():
    own_input = SimpleNamespace(index=11, sink=3, proplist={"application.process.id": "1234"})
    target = SimpleNamespace(index=7, name="bluez_sink.target")
    pulse = MagicMock()
    pulse.sink_input_list = AsyncMock(return_value=[own_input])
    pulse.sink_list = AsyncMock(return_value=[target])
    pulse.volume_set_all_chans = AsyncMock()
    pulse.sink_input_move = AsyncMock()

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
    ):
        moved = await _pulse_mod.amove_pid_sink_inputs(1234, target.name)

    assert moved == 1
    pulse.volume_set_all_chans.assert_awaited_once_with(own_input, 1.0)
    pulse.sink_input_move.assert_awaited_once_with(own_input.index, target.index)


@pytest.mark.asyncio
async def test_move_sink_input_passes_indexes():
    """pulsectl takes indexes here, not the info objects (#648)."""
    stream = SimpleNamespace(index=11, sink=3)
    target = SimpleNamespace(index=7, name="bluez_sink.target")
    pulse = MagicMock()
    pulse.sink_input_list = AsyncMock(return_value=[stream])
    pulse.sink_list = AsyncMock(return_value=[target])
    pulse.sink_input_move = AsyncMock()

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
    ):
        assert await _pulse_mod.amove_sink_input(stream.index, target.name) is True

    pulse.sink_input_move.assert_awaited_once_with(stream.index, target.index)


def test_fallback_move_pid_sink_inputs_normalizes_only_matching_pid():
    listing = """\
Sink Input #11
    application.process.id = "1234"
Sink Input #12
    application.process.id = "9999"
"""
    with patch.object(_pulse_mod.subprocess, "run") as run:
        run.side_effect = [
            MagicMock(returncode=0, stdout=listing),
            MagicMock(returncode=0, stderr=""),
            MagicMock(returncode=0, stderr=""),
        ]

        moved = _pulse_mod._fallback_move_pid_sink_inputs(1234, "bluez_sink.target")

    assert moved == 1
    assert run.call_args_list == [
        call(["pactl", "list", "sink-inputs"], capture_output=True, text=True, timeout=5),
        call(
            ["pactl", "set-sink-input-volume", "11", "100%"],
            capture_output=True,
            text=True,
            timeout=3,
        ),
        call(
            ["pactl", "move-sink-input", "11", "bluez_sink.target"],
            capture_output=True,
            text=True,
            timeout=3,
        ),
    ]


# ---------------------------------------------------------------------------
# _fallback_set_volume clamping
# ---------------------------------------------------------------------------


def test_fallback_set_volume_clamps_high():
    """Volume above 100 should be clamped to 100."""
    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=0)
        result = _fallback_set_volume("test_sink", 150)
        assert result is True
        cmd = mock_sub.run.call_args[0][0]
        assert cmd == ["pactl", "set-sink-volume", "test_sink", "100%"]


def test_fallback_set_volume_clamps_low():
    """Negative volume should be clamped to 0."""
    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=0)
        result = _fallback_set_volume("test_sink", -10)
        assert result is True
        cmd = mock_sub.run.call_args[0][0]
        assert cmd == ["pactl", "set-sink-volume", "test_sink", "0%"]


def test_fallback_set_volume_normal():
    """Normal volume value should pass through unchanged."""
    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=0)
        result = _fallback_set_volume("test_sink", 50)
        assert result is True
        cmd = mock_sub.run.call_args[0][0]
        assert cmd == ["pactl", "set-sink-volume", "test_sink", "50%"]


def test_fallback_set_volume_failure():
    """Non-zero returncode should return False."""
    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=1)
        assert _fallback_set_volume("bad_sink", 50) is False


# ---------------------------------------------------------------------------
# _cleanup_loops
# ---------------------------------------------------------------------------


def test_cleanup_loops_closes_open_loops():
    """_cleanup_loops should close all tracked loops and clear the list."""
    loop1 = asyncio.new_event_loop()
    loop2 = asyncio.new_event_loop()
    with _pulse_mod._thread_loops_lock:
        _pulse_mod._thread_loops.append(loop1)
        _pulse_mod._thread_loops.append(loop2)
    try:
        _pulse_mod._cleanup_loops()
        assert loop1.is_closed()
        assert loop2.is_closed()
        with _pulse_mod._thread_loops_lock:
            assert len(_pulse_mod._thread_loops) == 0
    finally:
        if not loop1.is_closed():
            loop1.close()
        if not loop2.is_closed():
            loop2.close()


def test_cleanup_loops_skips_already_closed():
    """_cleanup_loops should not error on already-closed loops."""
    loop = asyncio.new_event_loop()
    loop.close()
    with _pulse_mod._thread_loops_lock:
        _pulse_mod._thread_loops.append(loop)
    _pulse_mod._cleanup_loops()  # should not raise
    with _pulse_mod._thread_loops_lock:
        assert len(_pulse_mod._thread_loops) == 0


def test_run_closes_the_loop_of_a_thread_that_died():
    """A helper loop is bound to its thread; the next call must reap it.

    Short-lived worker threads (executor pools, hardware snapshots) create one
    loop each.  Left in ``_thread_loops`` until process exit they strand a
    selector and a socket pair per thread, which is how the add-on ran out of
    file descriptors.
    """
    captured: dict[str, asyncio.AbstractEventLoop] = {}

    def worker() -> None:
        _pulse_mod._run(asyncio.sleep(0))
        captured["loop"] = _pulse_mod._thread_local.loop

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    loop = captured["loop"]
    assert not loop.is_closed()

    del thread  # the only strong reference; the loop must not keep the thread alive
    _pulse_mod._run(asyncio.sleep(0))

    assert loop.is_closed()


# ---------------------------------------------------------------------------
# _fallback_list_cards — parses `pactl list cards` output
# ---------------------------------------------------------------------------


_PACTL_LIST_CARDS_SAMPLE = """\
Card #2
\tName: alsa_card.platform-sound
\tDriver: module-alsa-card.c
\tProperties:
\t\talsa.card = "0"
\tProfiles:
\t\toutput:analog-stereo: Analog Stereo Output (sinks: 1, sources: 0, priority: 6500, available: yes)
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\tActive Profile: output:analog-stereo
\tPorts:
\t\tanalog-output: Analog Output (type: Analog, priority: 9900, latency offset: 0 usec, available: unknown)

Card #3
\tName: bluez_card.FC_58_FA_EB_08_6C
\tDriver: module-bluez5-device.c
\tOwner Module: 25
\tProperties:
\t\tdevice.description = "ENEBY20"
\tProfiles:
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\t\ta2dp_sink: High Fidelity Playback (A2DP Sink) (sinks: 1, sources: 0, priority: 40, available: yes)
\t\theadset_head_unit: Headset Head Unit (HSP/HFP) (sinks: 1, sources: 1, priority: 30, available: yes)
\tActive Profile: headset_head_unit
\tPorts:
"""


def test_fallback_list_cards_parses_name_and_active_profile():
    """`pactl list cards` output → list of dicts with name, driver, active_profile."""
    from sendspin_bridge.services.audio.pulse import _fallback_list_cards

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=0, stdout=_PACTL_LIST_CARDS_SAMPLE)
        cards = _fallback_list_cards()

    assert len(cards) == 2
    alsa = next(c for c in cards if c["name"] == "alsa_card.platform-sound")
    bluez = next(c for c in cards if c["name"] == "bluez_card.FC_58_FA_EB_08_6C")
    assert alsa["driver"] == "module-alsa-card.c"
    assert alsa["active_profile"] == "output:analog-stereo"
    assert bluez["driver"] == "module-bluez5-device.c"
    assert bluez["active_profile"] == "headset_head_unit"


def test_fallback_list_cards_collects_available_profiles():
    """Each card dict lists available profile names."""
    from sendspin_bridge.services.audio.pulse import _fallback_list_cards

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=0, stdout=_PACTL_LIST_CARDS_SAMPLE)
        cards = _fallback_list_cards()

    bluez = next(c for c in cards if c["name"] == "bluez_card.FC_58_FA_EB_08_6C")
    assert "a2dp_sink" in bluez["profiles"]
    assert "headset_head_unit" in bluez["profiles"]
    assert "off" in bluez["profiles"]


def test_fallback_list_cards_handles_pactl_error():
    """Non-zero returncode returns empty list."""
    from sendspin_bridge.services.audio.pulse import _fallback_list_cards

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=1, stdout="")
        assert _fallback_list_cards() == []


def test_fallback_list_cards_handles_subprocess_exception():
    """subprocess errors return empty list rather than crashing."""
    import subprocess as _sp

    from sendspin_bridge.services.audio.pulse import _fallback_list_cards

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.SubprocessError = _sp.SubprocessError
        mock_sub.run.side_effect = OSError("pactl missing")
        assert _fallback_list_cards() == []


# ---------------------------------------------------------------------------
# _fallback_set_card_profile — wraps `pactl set-card-profile`
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("profile_name", ["a2dp_sink", "a2dp-sink"])
def test_fallback_set_card_profile_success(profile_name):
    """pactl returncode 0 → True. Profile string is passed through
    verbatim — pactl accepts both ``a2dp_sink`` (PulseAudio) and
    ``a2dp-sink`` (PipeWire) variants. Issue #314."""
    from sendspin_bridge.services.audio.pulse import _fallback_set_card_profile

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=0)
        assert _fallback_set_card_profile("bluez_card.FC_58_FA_EB_08_6C", profile_name) is True
        cmd = mock_sub.run.call_args[0][0]
        assert cmd == [
            "pactl",
            "set-card-profile",
            "bluez_card.FC_58_FA_EB_08_6C",
            profile_name,
        ]


def test_fallback_set_card_profile_failure():
    """pactl returncode non-zero → False."""
    from sendspin_bridge.services.audio.pulse import _fallback_set_card_profile

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=1, stderr="Failed")
        assert _fallback_set_card_profile("bluez_card.xx", "a2dp_sink") is False


# ---------------------------------------------------------------------------
# _fallback_cycle_card_profile — off → target cycle via pactl
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("profile_name", ["a2dp_sink", "a2dp-sink"])
def test_fallback_cycle_card_profile_sets_off_then_target(profile_name):
    """Cycle runs `pactl set-card-profile <card> off`, sleeps, then sets
    target. Profile string is passed through verbatim — pactl accepts
    both ``a2dp_sink`` and ``a2dp-sink`` spellings. Issue #314."""
    from sendspin_bridge.services.audio.pulse import _fallback_cycle_card_profile

    with (
        patch.object(_pulse_mod, "subprocess") as mock_sub,
        patch.object(_pulse_mod, "time", create=True) as mock_time,
    ):
        mock_sub.run.return_value = MagicMock(returncode=0)
        mock_time.sleep = MagicMock()
        result = _fallback_cycle_card_profile("bluez_card.xx", profile_name, off_wait=0.0)

    assert result is True
    cmds = [call.args[0] for call in mock_sub.run.call_args_list]
    assert ["pactl", "set-card-profile", "bluez_card.xx", "off"] in cmds
    assert ["pactl", "set-card-profile", "bluez_card.xx", profile_name] in cmds


def test_fallback_cycle_card_profile_continues_when_off_set_fails():
    """Cycle does not abort if the `off` step errors — final target still attempted."""
    import subprocess as _sp

    from sendspin_bridge.services.audio.pulse import _fallback_cycle_card_profile

    call_results = [_sp.SubprocessError("off failed"), MagicMock(returncode=0)]

    def run_side_effect(*_args, **_kwargs):
        result = call_results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.SubprocessError = _sp.SubprocessError
        mock_sub.run.side_effect = run_side_effect
        assert _fallback_cycle_card_profile("bluez_card.xx", "a2dp_sink", off_wait=0.0) is True
    assert not call_results  # both steps executed


# ---------------------------------------------------------------------------
# areload_bluez5_discover_module — global cooldown + module lookup
# ---------------------------------------------------------------------------


def _reset_bluez5_reload_cooldown():
    _pulse_mod._LAST_BLUEZ5_RELOAD_TS = 0.0


def test_reload_bluez5_discover_module_cooldown_throttles_calls():
    """Second reload within the 60s window returns False without hitting pactl."""
    from sendspin_bridge.services.audio.pulse import areload_bluez5_discover_module

    _reset_bluez5_reload_cooldown()
    _pulse_mod._LAST_BLUEZ5_RELOAD_TS = 1000.0

    with patch("time.monotonic", return_value=1010.0):
        result = asyncio.run(areload_bluez5_discover_module())

    assert result is False


def test_reload_bluez5_discover_module_returns_false_when_module_not_loaded():
    """If `pactl list modules short` shows no module-bluez5-discover, return False."""
    from sendspin_bridge.services.audio.pulse import areload_bluez5_discover_module

    _reset_bluez5_reload_cooldown()

    async def fake_create_subprocess_exec(*args, **_kwargs):
        proc = MagicMock()
        proc.returncode = 0

        async def communicate():
            # stdout has no module-bluez5-discover row
            return (b"12\tmodule-null-sink\tc=1\n", b"")

        proc.communicate = communicate
        return proc

    with patch.object(asyncio, "create_subprocess_exec", side_effect=fake_create_subprocess_exec):
        result = asyncio.run(areload_bluez5_discover_module())

    assert result is False


def test_reload_bluez5_discover_module_unloads_and_loads_when_present():
    """When module is found, pactl unload + load are issued in order."""
    from sendspin_bridge.services.audio.pulse import areload_bluez5_discover_module

    _reset_bluez5_reload_cooldown()

    call_log: list[tuple[str, ...]] = []

    async def fake_create_subprocess_exec(*args, **_kwargs):
        call_log.append(args)
        proc = MagicMock()
        proc.returncode = 0

        async def communicate():
            if args[:3] == ("pactl", "list", "modules"):
                return (b"25\tmodule-bluez5-discover\t\n", b"")
            return (b"", b"")

        proc.communicate = communicate
        return proc

    async def fake_sleep(_delay):
        return None

    with (
        patch.object(asyncio, "create_subprocess_exec", side_effect=fake_create_subprocess_exec),
        patch.object(asyncio, "sleep", side_effect=fake_sleep),
    ):
        result = asyncio.run(areload_bluez5_discover_module())

    assert result is True
    verbs = [args[1] if len(args) > 1 else "" for args in call_log]
    assert "list" in verbs
    assert "unload-module" in verbs
    assert "load-module" in verbs


def test_reload_bluez5_discover_module_propagates_cancellation():
    """``asyncio.CancelledError`` during pactl must NOT be swallowed.

    Suppressing cancellation here can hang shutdown/restart. The function
    must let the cancel propagate so the outer task can unwind cleanly.
    """
    from sendspin_bridge.services.audio.pulse import areload_bluez5_discover_module

    _reset_bluez5_reload_cooldown()

    async def fake_create_subprocess_exec(*_args, **_kwargs):
        raise asyncio.CancelledError

    async def runner():
        with patch.object(asyncio, "create_subprocess_exec", side_effect=fake_create_subprocess_exec):
            await areload_bluez5_discover_module()

    import pytest as _pytest

    with _pytest.raises(asyncio.CancelledError):
        asyncio.run(runner())


def test_reload_bluez5_discover_module_does_not_burn_cooldown_on_trivial_failures():
    """A failed ``pactl list modules`` call must NOT set the cooldown timestamp.

    If we burn the 60s cooldown before confirming anything happened, a later
    successful reload attempt is needlessly blocked. Cooldown should only
    fire after a reload actually completes.
    """
    from sendspin_bridge.services.audio.pulse import areload_bluez5_discover_module

    _reset_bluez5_reload_cooldown()
    assert _pulse_mod._LAST_BLUEZ5_RELOAD_TS == 0.0

    async def fake_create_subprocess_exec(*_args, **_kwargs):
        proc = MagicMock()
        proc.returncode = 1  # pactl list fails

        async def communicate():
            return (b"", b"pactl not available")

        proc.communicate = communicate
        return proc

    with patch.object(asyncio, "create_subprocess_exec", side_effect=fake_create_subprocess_exec):
        result = asyncio.run(areload_bluez5_discover_module())

    assert result is False
    # Cooldown must NOT be burned because nothing actually got reloaded.
    assert _pulse_mod._LAST_BLUEZ5_RELOAD_TS == 0.0


def test_reload_bluez5_discover_module_does_not_burn_cooldown_when_module_absent():
    """If module-bluez5-discover isn't loaded, cooldown must NOT be burned."""
    from sendspin_bridge.services.audio.pulse import areload_bluez5_discover_module

    _reset_bluez5_reload_cooldown()

    async def fake_create_subprocess_exec(*_args, **_kwargs):
        proc = MagicMock()
        proc.returncode = 0

        async def communicate():
            return (b"12\tmodule-null-sink\tc=1\n", b"")

        proc.communicate = communicate
        return proc

    with patch.object(asyncio, "create_subprocess_exec", side_effect=fake_create_subprocess_exec):
        result = asyncio.run(areload_bluez5_discover_module())

    assert result is False
    assert _pulse_mod._LAST_BLUEZ5_RELOAD_TS == 0.0


def test_reload_bluez5_discover_module_serializes_concurrent_callers():
    """Two concurrent callers must not both execute unload+load back-to-back.

    The 60s cooldown is set only on success, so without an in-progress guard
    two callers can both pass the cooldown check before either sets the
    timestamp, causing two global BT-sink disruptions where the contract
    promised one. Second concurrent caller must observe "in progress" and
    return False without issuing its own ``unload-module`` call.
    """
    from sendspin_bridge.services.audio.pulse import areload_bluez5_discover_module

    _reset_bluez5_reload_cooldown()

    started = asyncio.Event()
    block = asyncio.Event()
    call_log: list[tuple[str, ...]] = []
    unload_seen = 0

    async def fake_create_subprocess_exec(*args, **_kwargs):
        proc = MagicMock()
        proc.returncode = 0

        async def communicate():
            nonlocal unload_seen
            call_log.append(args[:2])
            if args[:3] == ("pactl", "list", "modules"):
                return (b"25\tmodule-bluez5-discover\t\n", b"")
            if len(args) >= 2 and args[1] == "unload-module":
                unload_seen += 1
                if unload_seen == 1:
                    # Only the first caller blocks — guarantees the second caller
                    # can't also stall the test if the in-progress guard is absent.
                    started.set()
                    await block.wait()
            return (b"", b"")

        proc.communicate = communicate
        return proc

    async def fake_sleep(_delay):
        return None

    async def runner():
        with (
            patch.object(asyncio, "create_subprocess_exec", side_effect=fake_create_subprocess_exec),
            patch.object(asyncio, "sleep", side_effect=fake_sleep),
        ):
            task1 = asyncio.create_task(areload_bluez5_discover_module())
            await started.wait()  # first caller is mid-unload, holding in-progress
            r2 = await areload_bluez5_discover_module()  # should bail out fast
            block.set()
            r1 = await task1
            return r1, r2

    r1, r2 = asyncio.run(runner())

    assert r1 is True, "first caller should complete the reload"
    assert r2 is False, "second concurrent caller must bail out, not run another reload"
    unload_count = sum(1 for c in call_log if len(c) >= 2 and c[1] == "unload-module")
    assert unload_count == 1, f"expected exactly one unload across concurrent callers, got {unload_count}"


def test_reload_bluez5_discover_module_burns_cooldown_after_success():
    """On successful unload+load, the cooldown timestamp must be updated."""
    from sendspin_bridge.services.audio.pulse import areload_bluez5_discover_module

    _reset_bluez5_reload_cooldown()

    async def fake_create_subprocess_exec(*args, **_kwargs):
        proc = MagicMock()
        proc.returncode = 0

        async def communicate():
            if args[:3] == ("pactl", "list", "modules"):
                return (b"25\tmodule-bluez5-discover\t\n", b"")
            return (b"", b"")

        proc.communicate = communicate
        return proc

    async def fake_sleep(_delay):
        return None

    with (
        patch.object(asyncio, "create_subprocess_exec", side_effect=fake_create_subprocess_exec),
        patch.object(asyncio, "sleep", side_effect=fake_sleep),
    ):
        result = asyncio.run(areload_bluez5_discover_module())

    assert result is True
    assert _pulse_mod._LAST_BLUEZ5_RELOAD_TS > 0.0


# ---------------------------------------------------------------------------
# aread_sink_state — single-connection sink state read used by
# pa_volume_controller's subscribe loop (avoids per-event PA churn).
# ---------------------------------------------------------------------------


def test_aread_sink_state_returns_volume_and_mute_for_existing_sink():
    """When the sink is found, aread_sink_state returns (vol_pct, muted)."""

    class _FakeSink:
        name = "bluez_sink.AA_BB.a2dp_sink"

        class volume:
            value_flat = 0.42  # 42%

        mute = 1  # truthy non-bool to confirm coercion

    async def _fake_sink_list():
        return [_FakeSink()]

    pulse = MagicMock()
    pulse.sink_list = _fake_sink_list

    vol, muted = asyncio.run(_pulse_mod.aread_sink_state(pulse, "bluez_sink.AA_BB.a2dp_sink"))

    assert vol == 42
    assert muted is True


def test_aread_sink_state_returns_none_when_sink_absent():
    """Sink not present (BT disconnect, PA restart) → (None, None)."""

    async def _empty_sink_list():
        return []

    pulse = MagicMock()
    pulse.sink_list = _empty_sink_list

    vol, muted = asyncio.run(_pulse_mod.aread_sink_state(pulse, "bluez_sink.MISSING.a2dp_sink"))

    assert vol is None
    assert muted is None


@pytest.mark.asyncio
async def test_aensure_null_sink_offloads_blocking_fallback(monkeypatch):
    """The blocking ``pactl`` null-sink creation must run via run_in_executor,
    never inline on the loop — even when pulsectl is unavailable."""
    import sendspin_bridge.services.audio.pulse as P

    monkeypatch.setattr(P, "_PULSECTL_AVAILABLE", False)
    monkeypatch.setattr(P, "_fallback_load_null_sink", lambda: True)

    loop = asyncio.get_running_loop()
    dispatched_fallback = []

    async def _recording_executor(executor, fn, *args):
        dispatched_fallback.append(fn is P._fallback_load_null_sink)
        return fn(*args)

    with patch.object(loop, "run_in_executor", side_effect=_recording_executor):
        result = await P.aensure_null_sink()

    assert result is True
    assert any(dispatched_fallback), "null-sink fallback was not offloaded to the executor"


@pytest.mark.asyncio
async def test_audio_server_snapshot_uses_one_connection():
    """The host probe asks for the server name and the sink list together;
    each PulseAsync session is a new PulseAudio client with its own buffers,
    so the two answers come from one session."""
    pulse = MagicMock()
    pulse.server_info = AsyncMock(return_value=SimpleNamespace(server_name="pulseaudio"))
    sink = SimpleNamespace(
        name="bluez_sink.x", description="X", volume=SimpleNamespace(value_flat=0.5), mute=0, state="idle"
    )
    pulse.sink_list = AsyncMock(return_value=[sink])

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)) as opened,
    ):
        server_name, sinks = await _pulse_mod.aget_audio_server_snapshot()

    assert opened.call_count == 1
    assert server_name == "pulseaudio"
    assert [s["name"] for s in sinks] == ["bluez_sink.x"]


@pytest.mark.asyncio
async def test_pid_sink_input_latency_reads_only_this_process_stream():
    own = SimpleNamespace(index=11, buffer_usec=87_000, sink_usec=25_300, proplist={"application.process.id": "1234"})
    other = SimpleNamespace(index=12, buffer_usec=1, sink_usec=1, proplist={"application.process.id": "9999"})
    pulse = MagicMock()
    pulse.sink_input_list = AsyncMock(return_value=[other, own])

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
    ):
        latency = await _pulse_mod.apid_sink_input_latency(1234)

    assert latency == {"buffer_ms": 87.0, "sink_ms": 25.3}


@pytest.mark.asyncio
async def test_pid_sink_input_latency_is_none_without_a_stream():
    pulse = MagicMock()
    pulse.sink_input_list = AsyncMock(return_value=[])

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
    ):
        assert await _pulse_mod.apid_sink_input_latency(1234) is None


# -- the default sink -----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_default_sink_comes_from_the_server_info_first():
    pulse = MagicMock()
    pulse.server_info = AsyncMock(return_value=SimpleNamespace(default_sink_name="alsa_output.usb.dac"))

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
        patch.object(_pulse_mod.subprocess, "run") as run,
    ):
        assert await _pulse_mod.aget_default_sink_name() == "alsa_output.usb.dac"

    run.assert_not_called()


@pytest.mark.asyncio
async def test_the_default_sink_falls_back_to_pactl():
    pulse = MagicMock()
    pulse.server_info = AsyncMock(side_effect=RuntimeError("no server"))

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
        patch.object(_pulse_mod.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="bluez_sink.x\n")),
    ):
        assert await _pulse_mod.aget_default_sink_name() == "bluez_sink.x"


def test_pactl_saying_nothing_means_none():
    with patch.object(_pulse_mod.subprocess, "run", return_value=SimpleNamespace(returncode=1, stdout="")):
        assert _pulse_mod._fallback_default_sink_name() is None


# ---------------------------------------------------------------------------
# set_sink_port — explicit port switch, via pulsectl or `pactl set-sink-port`
# ---------------------------------------------------------------------------


def test_fallback_set_sink_port_runs_pactl():
    from sendspin_bridge.services.audio.pulse import _fallback_set_sink_port

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=0)
        assert _fallback_set_sink_port("alsa_output.usb-dac.analog-stereo", "analog-output-headphones") is True
        assert mock_sub.run.call_args[0][0] == [
            "pactl",
            "set-sink-port",
            "alsa_output.usb-dac.analog-stereo",
            "analog-output-headphones",
        ]


def test_fallback_set_sink_port_reports_a_refusal():
    from sendspin_bridge.services.audio.pulse import _fallback_set_sink_port

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.run.return_value = MagicMock(returncode=1, stderr="Failure: No such entity")
        assert _fallback_set_sink_port("alsa_output.usb-dac.analog-stereo", "hdmi-output-0") is False


def test_fallback_set_sink_port_survives_a_missing_pactl():
    from sendspin_bridge.services.audio.pulse import _fallback_set_sink_port

    with patch.object(_pulse_mod, "subprocess") as mock_sub:
        mock_sub.SubprocessError = __import__("subprocess").SubprocessError
        mock_sub.run.side_effect = OSError("pactl missing")
        assert _fallback_set_sink_port("any", "any") is False


@pytest.mark.asyncio
async def test_aset_sink_port_switches_the_sink_to_the_named_port():
    sink = SimpleNamespace(index=72, name="alsa_output.usb-dac.analog-stereo")
    pulse = MagicMock()
    pulse.sink_list = AsyncMock(return_value=[sink])
    pulse.sink_port_set = AsyncMock()

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
    ):
        assert await _pulse_mod.aset_sink_port(sink.name, "analog-output-headphones") is True

    pulse.sink_port_set.assert_awaited_once_with(sink.index, "analog-output-headphones")


@pytest.mark.asyncio
async def test_aset_sink_port_reports_a_sink_that_is_not_there():
    pulse = MagicMock()
    pulse.sink_list = AsyncMock(return_value=[])
    pulse.sink_port_set = AsyncMock()

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
    ):
        assert await _pulse_mod.aset_sink_port("gone", "analog-output") is False

    pulse.sink_port_set.assert_not_awaited()


@pytest.mark.asyncio
async def test_aset_card_profile_sets_the_choice_without_cycling_through_off():
    """The explicit-choice setter must not pass through ``off``: that would drop audio."""
    card = SimpleNamespace(name="bluez_card.FC_58_FA_EB_08_6C")
    pulse = MagicMock()
    pulse.card_list = AsyncMock(return_value=[card])
    pulse.card_profile_set = AsyncMock()

    with (
        patch.object(_pulse_mod, "_PULSECTL_AVAILABLE", True),
        patch.object(_pulse_mod.pulsectl_asyncio, "PulseAsync", return_value=_pulse_context(pulse)),
    ):
        assert await _pulse_mod.aset_card_profile(card.name, "headset_head_unit") is True

    assert [call.args for call in pulse.card_profile_set.await_args_list] == [(card, "headset_head_unit")]
