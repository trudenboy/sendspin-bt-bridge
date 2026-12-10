"""Bluetooth monitoring loops — D-Bus signal and polling fallback.

Extracted from ``bluetooth_manager.py``.  Each function receives the
``BluetoothManager`` instance as its first argument so it can access the
same attributes and helpers as the original methods.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import logging
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sendspin_bridge.bluetooth.adapter_session import bt_executor
from sendspin_bridge.services.bluetooth.headset import owns_link
from sendspin_bridge.services.ipc.commands import Pause

if TYPE_CHECKING:
    from sendspin_bridge.bluetooth.manager import BluetoothManager

UTC = timezone.utc

logger = logging.getLogger(__name__)

# Delay (seconds) after a BT device connects before correcting sink routing.
# Gives PulseAudio time to create the new sink and module-rescue-streams to act.
_SINK_CORRECTION_DELAY = 3

# Device-card message for a link that has no A2DP sink (#476). Kept as a
# constant so a later successful connect can clear exactly this error and
# nothing else.
_MISSING_SINK_ERROR = (
    "Bluetooth link is up but the speaker exposes no audio sink. "
    "Enable Recover a missing audio sink and reconnect, or pair the speaker again."
)

# Strong references to fire-and-forget background tasks.  A bare
# ``asyncio.ensure_future`` keeps no reference, so the event loop may garbage
# collect the task mid-flight and any exception it raises is silently dropped.
_background_tasks: set[asyncio.Task] = set()


def _spawn_background(coro) -> None:
    """Schedule *coro* fire-and-forget while retaining a reference and logging
    any exception it raises (with traceback) when it finishes."""
    task = asyncio.ensure_future(coro)
    _background_tasks.add(task)

    def _on_done(t: asyncio.Task) -> None:
        _background_tasks.discard(t)
        if not t.cancelled() and t.exception() is not None:
            logger.error("Background sink-routing task failed: %s", t.exception(), exc_info=t.exception())

    task.add_done_callback(_on_done)


def _log_reconnect_attempt(device_name: str, attempt: int) -> None:
    """Log a reconnect attempt at WARNING on the first try, DEBUG thereafter.

    A speaker left off for a long time keeps retrying with a saturated
    back-off; logging every attempt at WARNING floods the log (#322).  The
    first attempt still surfaces as a warning so the disconnect is visible.
    """
    level = logging.WARNING if attempt <= 1 else logging.DEBUG
    logger.log(level, "[%s] Disconnected, reconnecting... (attempt %s)", device_name, attempt)


async def _standby_sleep(mgr: BluetoothManager, seconds: float = 5) -> None:
    """Sleep interruptibly — returns early when ``signal_standby_wake()`` fires."""
    evt = mgr.standby_wake_event
    if evt is None:
        await asyncio.sleep(seconds)
        return
    evt.clear()
    try:
        await asyncio.wait_for(evt.wait(), timeout=seconds)
    except TimeoutError:
        pass


async def _correct_other_devices_routing(triggering_mgr: BluetoothManager) -> None:
    """After a BT device connects, correct PA sink routing for all OTHER running players.

    PulseAudio's ``module-rescue-streams`` may silently move an existing
    stream to a newly-appeared sink.  We wait briefly for PA to settle,
    then verify each running subprocess is still on its expected sink.
    """
    await asyncio.sleep(_SINK_CORRECTION_DELAY)

    from sendspin_bridge.services.audio.pulse import amove_pid_sink_inputs
    from sendspin_bridge.services.bluetooth.device_registry import get_active_clients_snapshot

    clients = get_active_clients_snapshot()
    for client in clients:
        if getattr(client, "bt_manager", None) is triggering_mgr:
            continue
        pid = client.get_subprocess_pid()
        sink = client.bluetooth_sink_name
        if pid is None or not sink:
            continue
        try:
            moved = await amove_pid_sink_inputs(pid, sink)
            if moved:
                logger.info(
                    "[%s] Sink routing corrected: %d stream(s) moved back → %s",
                    client.player_name,
                    moved,
                    sink,
                )
        except Exception as exc:
            logger.debug("[%s] Sink routing correction failed: %s", client.player_name, exc)


async def _finish_auto_reclaim(mgr: BluetoothManager, loop, *, connected: bool | None = None) -> bool:
    """Reclaim after auto-release and bring the player back up (#349/#350).

    ``BluetoothManager.maybe_auto_reclaim`` performs the state flip
    (gated on ``bt_released_by == "auto"``, an established link and the
    quiet period); this helper then mirrors the external-reconnect path:
    configure audio, restart the player subprocess and correct sink
    routing for the other devices.

    A link the Source feed owns is reclaimed as usual — the link is back —
    but the Player stays stopped: the feed resumes it itself after its own
    verified A2DP restore, and a fenced configure is not a missing sink.
    """
    if not mgr.maybe_auto_reclaim(connected=connected):
        return False
    owned = owns_link(mgr.mac_address)
    if owned:
        logger.debug("[%s] Link is owned by the Source capture — leaving the player stopped", mgr.device_name)
    else:
        await loop.run_in_executor(bt_executor(), mgr.configure_bluetooth_audio)
    mgr.policy.record_reconnect()
    if mgr.host:
        mgr.host.update_status(
            {
                "bluetooth_connected": True,
                "bluetooth_connected_at": datetime.now(tz=UTC).isoformat(),
            }
        )
        if owned:
            logger.info("BT management reclaimed for %s — the Source feed owns the link", mgr.device_name)
        else:
            logger.info("BT management reclaimed for %s, starting sendspin...", mgr.device_name)
            await mgr.host.start_subprocess()
    _spawn_background(_correct_other_devices_routing(mgr))
    return True


async def _link_confirmed(device) -> bool:
    """BlueZ's own answer: ``mgr.connected`` may be stale after a missed signal."""
    try:
        return bool(await device.is_connected())
    except Exception as exc:
        logger.debug("link confirmation failed: %s", exc)
        return False


async def _early_role_flip(mgr: BluetoothManager, loop) -> None:
    """Run the manager's early role flip (#476) off the loop; it blocks on D-Bus.

    For links the monitor sees first. A bridge-started connect owns the flip
    while it runs: asked now, BlueZ would answer "in progress" mid-connect.
    """
    if not mgr.early_role_flip_pending or mgr.connect_in_progress:
        return
    await loop.run_in_executor(bt_executor(), mgr.early_a2dp_role_flip)


async def _retry_due_early_flip(mgr: BluetoothManager, loop) -> None:
    """Ask again once the manager's retry schedule comes due (#476).

    A refusal right after pairing is ``br-connection-busy`` — "not now", not
    "no". The manager schedules the next attempt; without this the promised
    later attempt never ran, because BlueZ never re-announced the services.
    """
    if not mgr.early_role_flip_pending or not mgr.early_flip_retry_due or mgr.connect_in_progress:
        return
    await loop.run_in_executor(bt_executor(), mgr.early_a2dp_role_flip)


def _connected_wait_timeout(mgr: BluetoothManager) -> float:
    """How long the connected branch may sleep before looking again.

    The heartbeat cadence, shortened to the next scheduled early-flip retry so
    a busy speaker is asked again in a second rather than in three heartbeats.
    """
    timeout = mgr.check_interval * 3
    retry_delay = mgr.early_flip_retry_delay
    if retry_delay is not None and not mgr.connect_in_progress:
        # A bridge-started connect owns the flip and will ask on its own; its
        # lock can be held for half a minute, so don't spin waiting for it.
        timeout = min(timeout, max(retry_delay, 0.05))
    return timeout


async def _start_player_on_established_link(mgr: BluetoothManager, loop) -> bool:
    """Configure audio and start the player for a link that is already up.

    Returns ``False`` when the adapter is busy (another operation will be
    done shortly) so the caller can look again soon.
    """
    lease = mgr.adapter_handle.try_lease(f"start {mgr.device_name}")
    if lease is None:
        return False
    try:
        if owns_link(mgr.mac_address):
            # The microphone owns this link: the Player is stopped and the
            # Source feed resumes it after its own verified A2DP restore.
            logger.debug("[%s] Link is owned by the Source capture — leaving it alone", mgr.device_name)
            return True
        logger.info("[%s] Connected without a player — configuring audio and starting sendspin", mgr.device_name)
        if mgr.early_role_flip_pending:
            # Waits briefly for a flip another path has in flight, so audio
            # is not configured while the speaker is still choosing its role.
            await loop.run_in_executor(bt_executor(), functools.partial(mgr.early_a2dp_role_flip, wait=2.0))
        sink_ok = await loop.run_in_executor(bt_executor(), mgr.configure_bluetooth_audio)
    finally:
        lease.release()
    if owns_link(mgr.mac_address):
        # Capture began while audio was being configured: the owner refused
        # the configuration on purpose, so a False sink_ok is not a missing
        # sink and must not be reported or reconnected.
        logger.debug("[%s] Source capture took the link during configuration — leaving it alone", mgr.device_name)
        return True
    if mgr.host:
        if not sink_ok:
            # #476: a link with no A2DP sink has nowhere to play. Starting the
            # daemon anyway parks it on the ``default`` null sink and the
            # device looks healthy while it is silent. When the link itself
            # went away there is nothing to report — the reconnect path does.
            if mgr.connected:
                _report_missing_sink(mgr)
                if mgr.sink_recovery_enabled:
                    # Ask again with a fresh connect: the role flip and the profile switch run
                    # on that path, and a speaker stuck on a2dp_source often lands right the
                    # second time (bluez/bluez#1898). Bounded in the manager.
                    await loop.run_in_executor(bt_executor(), mgr.request_sink_reconnect)
            return True
        _clear_missing_sink_error(mgr)
        mgr.host.update_status(
            {
                "bluetooth_connected": True,
                "bluetooth_connected_at": datetime.now(tz=UTC).isoformat(),
            }
        )
        await mgr.host.start_subprocess()
    _spawn_background(_correct_other_devices_routing(mgr))
    return True


def _link_ready_or_owned(mgr: BluetoothManager) -> bool:
    """Does this link have a sink, or is a Source capture owning it on purpose?

    Every reconnect success/failure decision asks this instead of
    ``audio_sink_ready`` alone: while a capture owns the link the manager's
    configuration is fenced and the card stays on HFP, so a missing sink is
    the expected shape of a call, not a failed reconnect.
    """
    return bool(mgr.audio_sink_ready) or owns_link(mgr.mac_address)


def _report_missing_sink(mgr: BluetoothManager) -> None:
    """Say on the device card that the link has no sink (#476)."""
    logger.warning(
        "[%s] Link is up but the speaker exposes no audio sink — leaving the player stopped",
        mgr.device_name,
    )
    if mgr.host:
        mgr.host.update_status(
            {
                "last_error": _MISSING_SINK_ERROR,
                "last_error_at": datetime.now(tz=UTC).isoformat(),
            }
        )


def _clear_missing_sink_error(mgr: BluetoothManager) -> None:
    """Clear the "no sink" card error once the speaker has a sink again."""
    if mgr.host and mgr.host.get_status_value("last_error") == _MISSING_SINK_ERROR:
        mgr.host.update_status({"last_error": None})


async def _poll_auto_reclaim(mgr: BluetoothManager, loop) -> bool:
    """Polling-monitor variant of the auto-reclaim check.

    The polling path has no PropertiesChanged handler keeping
    ``mgr.connected`` fresh while management is released, so poll the
    live state — rate-limited to the regular ``check_interval`` cadence
    via ``mgr.last_check`` (idle while released, so it's free to reuse).
    """
    if mgr.host is None or mgr.host.get_status_value("bt_released_by") != "auto":
        return False
    now = time.time()
    if now - mgr.last_check < mgr.check_interval:
        return False
    mgr.last_check = now
    connected = await loop.run_in_executor(bt_executor(), mgr.is_device_connected)
    if not connected:
        return False
    return await _finish_auto_reclaim(mgr, loop, connected=True)


async def monitor_and_reconnect(mgr: BluetoothManager) -> None:
    """Watch this speaker's link and bring it back when it drops.

    Connection state arrives as `PropertiesChanged` signals from the speaker's
    device module, which owns the bus and re-establishes it when bluetoothd
    restarts. There is no polling path any more: an unresolvable device object
    is now an answer ("BlueZ has no such speaker on this controller"), not a
    transport failure, and a bus that will not come back is reported as one
    rather than worked around by asking bluetoothctl the same question every
    five seconds.
    """
    logger.info("[%s] monitor_and_reconnect task started", mgr.device_name)
    # Create an asyncio.Event in the running loop for standby-wake signaling.
    mgr.attach_standby_wake_event(asyncio.Event())
    await _monitor_dbus(mgr)


async def _monitor_dbus(mgr: BluetoothManager) -> None:
    """Watch the speaker's link through its device module.

    The module owns the bus, the subscription and the reconnect; this owns
    what to do about what it reports. A bus that cannot be reached is said
    out loud on the device card after three attempts rather than silently
    retried for ever — there is no polling path behind it any more.
    """
    loop = asyncio.get_running_loop()
    device = mgr.device
    logger.info("[%s] D-Bus monitor started (controller=%s)", mgr.device_name, device.controller)
    unavailable_reported = False

    while mgr.running:
        try:
            current = mgr.device
            if current is not device:
                # The speaker moved to another controller (re-added from a
                # scan, or its adapter changed in the config). Watching the
                # old object reads Connected=False there forever.
                logger.info(
                    "[%s] D-Bus monitor moving to controller %s",
                    mgr.device_name,
                    current.controller,
                )
                await device.close()
                device = current
            state = await device.state()
            if state.object_path is None and not device.transport_available:
                if not unavailable_reported and mgr.host:
                    unavailable_reported = True
                    mgr.host.update_status(
                        {
                            "bluetooth_available": False,
                            "last_error": "bluetooth_transport_unavailable",
                            "last_error_at": datetime.now(tz=UTC).isoformat(),
                        }
                    )
                    logger.warning(
                        "[%s] Cannot reach the system bus — the speaker's state is unknown until it returns",
                        mgr.device_name,
                    )
                await asyncio.sleep(5)
                continue

            if unavailable_reported and mgr.host:
                unavailable_reported = False
                mgr.host.update_status({"bluetooth_available": True})

            # ``apply_connected_state`` routes the assignment through the
            # on_connected / on_disconnected fire, so MPRIS registration lands
            # on the monitor's own startup as well as on later signals.
            mgr.apply_connected_state(state.connected)
            if mgr.host:
                mgr.host.update_status(
                    {
                        "bluetooth_connected": mgr.connected,
                        "bluetooth_connected_at": datetime.now(tz=UTC).isoformat(),
                    }
                )

            disconnect_event = asyncio.Event()
            if not mgr.connected:
                disconnect_event.set()
            # Mirrors disconnect_event for the connect direction so a
            # Connected signal arriving during the failed-reconnect backoff
            # wakes the loop immediately (#312 — battery-powered speakers that
            # auto-reconnect would otherwise wait out the remaining backoff).
            connect_event = asyncio.Event()

            def _on_property(
                name: str,
                value: object,
                *,
                # Bound now: the loop builds a fresh pair of events every cycle,
                # and a handler that closed over the names would signal the
                # cycle that is running rather than the one it belongs to.
                disconnect_event: asyncio.Event = disconnect_event,
                connect_event: asyncio.Event = connect_event,
            ) -> None:
                if name in ("UUIDs", "ServicesResolved"):
                    # BlueZ learned the services of a link whose early role
                    # flip had to wait for them (#476).
                    if value and mgr.connected and mgr.early_role_flip_pending and not mgr.connect_in_progress:
                        loop.call_soon_threadsafe(_spawn_background, _early_role_flip(mgr, loop))
                    return
                if name != "Connected":
                    return
                new_connected = bool(value)
                if new_connected == mgr.connected:
                    return
                mgr.apply_connected_state(new_connected)
                if mgr.host:
                    mgr.host.update_status(
                        {
                            "bluetooth_connected": new_connected,
                            "bluetooth_connected_at": datetime.now(tz=UTC).isoformat(),
                        }
                    )
                if not new_connected:
                    logger.warning("[%s] PropertiesChanged: Disconnected!", mgr.device_name)
                    loop.call_soon_threadsafe(disconnect_event.set)
                    return
                logger.info("[%s] PropertiesChanged: Connected!", mgr.device_name)
                # A link the speaker brought up itself (an Echo, #476): ask
                # for its sink before it opens its own source stream.
                if mgr.early_role_flip_pending and not mgr.connect_in_progress:
                    loop.call_soon_threadsafe(_spawn_background, _early_role_flip(mgr, loop))
                # The disconnect that set this event is over; left set, the
                # connected branch's wait returns at once and the loop spins
                # without yielding (#470).
                loop.call_soon_threadsafe(disconnect_event.clear)
                loop.call_soon_threadsafe(connect_event.set)
                # Correct sink routing for other devices that module-rescue-streams
                # may have disrupted when this sink appeared.
                loop.call_soon_threadsafe(asyncio.ensure_future, _correct_other_devices_routing(mgr))

            device.watch(_on_property)
            logger.info("[%s] D-Bus monitoring active (connected=%s)", mgr.device_name, mgr.connected)
            try:
                await _inner_dbus_monitor(mgr, device, disconnect_event, connect_event, loop)
            finally:
                # This cycle's handler is bound to this cycle's events; leaving
                # it on would have the next cycle's signals processed twice —
                # including a duplicate routing correction per other speaker.
                device.unwatch(_on_property)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("[%s] D-Bus monitor cycle failed: %s", mgr.device_name, exc)
            await asyncio.sleep(5)

    await device.close()


async def _inner_dbus_monitor(
    mgr: BluetoothManager,
    device,
    disconnect_event,
    connect_event,
    loop,
) -> None:
    """Inner D-Bus monitor loop; returns when D-Bus re-subscription is needed.

    ``connect_event`` is set by the PropertiesChanged handler on the
    outer scope when BlueZ reports the device connected externally
    (e.g. battery-powered speaker waking up). It interrupts the
    failed-reconnect backoff sleep so audio is configured as soon as
    the link is back. Issue #312.
    """
    # Set when this loop stopped the daemon because the link dropped, so the
    # connected branch knows to bring it back however the link returned —
    # including BlueZ reconnecting on its own while the poll was deferred (#460).
    stopped_daemon_for_disconnect = False
    adapter_generation = mgr.adapter_generation
    while mgr.running:
        if mgr.adapter_generation != adapter_generation:
            # The speaker moved to another controller: hand back so the
            # outer loop re-subscribes on the object it lives on now.
            return
        if not mgr.management_enabled:
            # ``mgr.connected`` stays fresh here even while released —
            # the PropertiesChanged handler keeps applying state — so an
            # auto-released speaker that reconnects on its own can be
            # reclaimed without polling (#349/#350).
            if await _finish_auto_reclaim(mgr, loop):
                continue
            await asyncio.sleep(5)
            continue

        if mgr.host and mgr.host.get_status_value("bt_standby") and not mgr.host.get_status_value("bt_waking"):
            await _standby_sleep(mgr)
            continue

        if mgr.connected:
            # #476: a refusal that said "not now" (BlueZ busy right after
            # pairing) is retried here, on the manager's back-off schedule.
            await _retry_due_early_flip(mgr, loop)
            # Standby wake: direct connect already finished — trigger reroute
            if mgr.host and mgr.host.get_status_value("bt_waking"):
                logger.info("[%s] BT already reconnected during wake — triggering reroute", mgr.device_name)
                await mgr.host.start_subprocess()
                continue
            if stopped_daemon_for_disconnect:
                stopped_daemon_for_disconnect = False
                if mgr.host and not mgr.host.is_subprocess_running():
                    logger.info("[%s] Link back but daemon still stopped — starting sendspin...", mgr.device_name)
                    await mgr.host.start_subprocess()
            elif mgr.host and not mgr.host.is_subprocess_running() and await _link_confirmed(device):
                # A link that was already up when the bridge started: the
                # startup connect found the adapter busy and left it to this
                # loop, which used to only wait for a disconnect — the
                # speaker stayed connected with no player.
                if not await _start_player_on_established_link(mgr, loop):
                    await asyncio.sleep(2)  # adapter busy: look again shortly
                    continue
            # Clear reconnect state — only once the speaker has a sink, or the
            # Source capture owns the link on purpose; a genuinely sinkless
            # speaker is the failure being counted (#414).
            if _link_ready_or_owned(mgr):
                if mgr.host and mgr.host.get_status_value("reconnecting"):
                    mgr.host.update_status({"reconnecting": False, "reconnect_attempt": 0})
                mgr.reconnect_attempt = 0

            # A disconnect signal is only news while the link is up; one left
            # set from the offline or released period would make the wait
            # below return at once, every iteration (#470).
            if disconnect_event.is_set():
                if not mgr.connected:
                    # The link died while audio was being configured, so the
                    # signal arrived mid-iteration and nothing consumed it.
                    # Waiting here would idle a whole heartbeat before the
                    # reconnect (#476: 30 s after a just-paired speaker dropped
                    # the link).
                    continue
                disconnect_event.clear()

            # Wait for disconnect signal or heartbeat timeout
            try:
                await asyncio.wait_for(disconnect_event.wait(), timeout=_connected_wait_timeout(mgr))
            except TimeoutError:
                # Heartbeat — verify state directly
                try:
                    current_val = await device.is_connected()
                    if not current_val and mgr.connected:
                        logger.warning("[%s] Heartbeat: missed disconnect signal", mgr.device_name)
                        mgr.apply_connected_state(False)
                        if mgr.host:
                            mgr.host.update_status(
                                {
                                    "bluetooth_connected": False,
                                    "bluetooth_connected_at": datetime.now(tz=UTC).isoformat(),
                                }
                            )
                        disconnect_event.set()
                except Exception as exc:
                    logger.debug("heartbeat connected-state check failed: %s", exc)
                # Read battery level during heartbeat
                mgr.battery_level = await mgr.device.battery_level()
        else:
            # Device is disconnected — attempt reconnect
            mgr.battery_level = None
            disconnect_event.clear()

            # Phase 2: if in standby the daemon is intentionally parked on a
            # null sink — do NOT kill it or attempt reconnect.
            # Exception: bt_waking means auto-wake requested BT reconnect.
            if mgr.host and mgr.host.get_status_value("bt_standby"):
                if not mgr.host.get_status_value("bt_waking"):
                    await _standby_sleep(mgr)
                    continue
                # bt_waking: reconnect BT but skip daemon kill below
                logger.info("[%s] Standby wake — reconnecting BT (daemon stays alive)", mgr.device_name)
            else:
                enter_standby_fn = (
                    getattr(mgr.host, "enter_standby_on_disconnect", None)
                    if mgr.host
                    and not mgr.host.get_status_value("bt_waking")
                    and mgr.host.get_status_value("idle_mode") == "auto_disconnect"
                    else None
                )
                if inspect.iscoroutinefunction(enter_standby_fn) and await enter_standby_fn():
                    # #608: in auto_disconnect mode an unexpected BT drop parks the
                    # player on the null sink instead of tearing down the daemon.
                    mgr.reconnect_attempt = 0
                    await _standby_sleep(mgr)
                    continue

            lease = mgr.adapter_handle.try_lease(f"reconnect {mgr.device_name}")
            if lease is None:
                # A UI scan/pair/reconnect holds the adapter — defer instead
                # of contending (same rationale as the polling path). The
                # defer is not a device failure and must not feed the
                # auto-disable counter. Sleep first — this branch is the
                # loop bottom, so without a cadence the defer would spin hot.
                logger.info(
                    "[%s] BT operation in progress — deferring reconnect poll",
                    mgr.device_name,
                )
                await asyncio.sleep(min(mgr.check_interval, 5))
                continue
            try:
                paired = await loop.run_in_executor(bt_executor(), mgr.is_device_paired)
                mgr.paired = paired
                mgr.reconnect_attempt += 1
                reconnect_attempt = mgr.reconnect_attempt
                if mgr.host:
                    mgr.host.update_status(
                        {
                            "reconnecting": True,
                            "reconnect_attempt": reconnect_attempt,
                        }
                    )

                # Auto-disable after too many failures.  Offload: may run the
                # adapter-recovery ladder + a config write — never on the loop.
                if await loop.run_in_executor(bt_executor(), mgr.handle_reconnect_failure, reconnect_attempt):
                    return

                # Stop sendspin (BT sink is gone — would flood PortAudioErrors)
                # Skip when waking from standby — daemon must stay alive for reroute.
                is_waking = mgr.host and mgr.host.get_status_value("bt_waking")
                if not is_waking and mgr.host and mgr.host.is_subprocess_running():
                    logger.info("BT disconnected for %s, stopping sendspin daemon...", mgr.device_name)
                    is_grouped = bool(mgr.host.get_status_value("group_id"))
                    if not is_grouped:
                        await mgr.host.send_command(Pause(), best_effort=True)
                        await asyncio.sleep(0.2)
                    await mgr.host.stop_subprocess()
                    stopped_daemon_for_disconnect = True

                _log_reconnect_attempt(mgr.device_name, reconnect_attempt)
                success = await loop.run_in_executor(bt_executor(), mgr.connect_device)
            finally:
                lease.release()
            if mgr.reconnect_cancelled():
                mgr.reconnect_attempt = 0
                continue

            owned = owns_link(mgr.mac_address)
            if success and not mgr.audio_sink_ready and not owned:
                logger.warning(
                    "[%s] Link is up but the speaker offers no audio sink — counting attempt %d as failed",
                    mgr.device_name,
                    reconnect_attempt,
                )
            elif success:
                mgr.reconnect_attempt = 0
            if success:
                mgr.policy.record_reconnect()
                mgr.apply_connected_state(True)
                if mgr.host:
                    mgr.host.update_status(
                        {
                            "reconnecting": False,
                            "reconnect_attempt": 0,
                            "bluetooth_connected": True,
                            "bluetooth_connected_at": datetime.now(tz=UTC).isoformat(),
                        }
                    )
                # Re-subscribe signals — device object may have changed
                logger.info("[%s] Reconnected, restarting D-Bus subscription...", mgr.device_name)
                if mgr.host:
                    if owned:
                        # The Source feed owns the card: no A2DP sink is the
                        # expected shape of a live call, it never publishes the
                        # missing-sink error, and it resumes the Player after
                        # its own verified restore.
                        _clear_missing_sink_error(mgr)
                        logger.debug("[%s] Link is owned by the Source capture — leaving it alone", mgr.device_name)
                    elif mgr.audio_sink_ready:
                        _clear_missing_sink_error(mgr)
                        logger.info("BT reconnected for %s, starting sendspin...", mgr.device_name)
                        await mgr.host.start_subprocess()
                    else:
                        # #476: the link came back without a sink. Starting the
                        # daemon here parks it on the ``default`` null sink
                        # while the device card claims it is playing.
                        _report_missing_sink(mgr)
                _spawn_background(_correct_other_devices_routing(mgr))
                return
            else:
                # Failed — back off proportional to failure count.  An
                # external PropertiesChanged: Connected interrupts the
                # sleep so we don't waste the remainder of a saturated
                # backoff window on a speaker that's already back (#312).
                delay = mgr.policy.delay_for(reconnect_attempt)
                logger.debug("[%s] Backoff: next attempt in %.0fs", mgr.device_name, delay)
                try:
                    await asyncio.wait_for(connect_event.wait(), timeout=delay)
                    logger.info(
                        "[%s] External connect detected during backoff — waking early",
                        mgr.device_name,
                    )
                except TimeoutError:
                    pass
                connect_event.clear()
                # Re-read state in case external reconnect happened
                try:
                    mgr.apply_connected_state(await device.is_connected())
                except Exception as exc:
                    logger.debug("re-read connected state failed: %s", exc)
                if mgr.connected:
                    owned = owns_link(mgr.mac_address)
                    if owned:
                        sink_ok = False
                        logger.debug(
                            "[%s] External reconnect, but the Source capture owns the link — leaving it alone",
                            mgr.device_name,
                        )
                    else:
                        logger.info("[%s] External reconnect detected, configuring audio...", mgr.device_name)
                        sink_ok = await loop.run_in_executor(bt_executor(), mgr.configure_bluetooth_audio)
                    if sink_ok or owned:
                        mgr.reconnect_attempt = 0
                    mgr.policy.record_reconnect()
                    if mgr.host:
                        mgr.host.update_status(
                            {
                                "reconnecting": False,
                                "reconnect_attempt": 0,
                                "bluetooth_connected": True,
                                "bluetooth_connected_at": datetime.now(tz=UTC).isoformat(),
                            }
                        )
                        if owned:
                            _clear_missing_sink_error(mgr)
                        elif sink_ok:
                            _clear_missing_sink_error(mgr)
                            logger.info("BT reconnected for %s, starting sendspin...", mgr.device_name)
                            await mgr.host.start_subprocess()
                        else:
                            _report_missing_sink(mgr)
                    _spawn_background(_correct_other_devices_routing(mgr))
                    return
