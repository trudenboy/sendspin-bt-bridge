"""Audio sink discovery and SBC codec forcing for Bluetooth devices.

Extracted from ``bluetooth_manager.py`` — contains ``_force_sbc_codec()``
and the standalone ``configure_bluetooth_audio()`` function that discovers
the PulseAudio/PipeWire sink for a connected BT device, restores saved
volume, and caches the sink name.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sendspin_bridge.bluetooth.address import DeviceAddress
from sendspin_bridge.config import config_lock as config_lock
from sendspin_bridge.config import save_device_sink
from sendspin_bridge.services.audio.pulse import (
    cycle_card_profile,
    get_sink_volume,
    list_cards,
    list_sinks,
    set_card_profile,
    set_sink_mute,
    set_sink_volume,
)
from sendspin_bridge.services.audio.sink_names import is_bluez_sink_name, sink_name_candidates

if TYPE_CHECKING:
    from collections.abc import Callable

    from sendspin_bridge.bluetooth.device import BluetoothDevice
    from sendspin_bridge.bridge.bt_types import BluetoothManagerHost

logger = logging.getLogger(__name__)

# Timing constants (mirrors values in bluetooth_manager.py)
_A2DP_PROFILE_DELAY = 3.0
_SINK_RETRY_DELAY = 3.0
_SINK_RETRY_COUNT = int(os.environ.get("SINK_RETRY_COUNT", "5"))


def _get_sink_retry_count() -> int:
    """Resolve sink discovery retry count (env overrides config.json, clamped 1..30)."""
    raw_env = os.environ.get("SINK_RETRY_COUNT", "").strip()
    if raw_env:
        try:
            return max(1, min(30, int(raw_env)))
        except ValueError:
            pass
    if _SINK_RETRY_COUNT != 5:
        return max(1, min(30, int(_SINK_RETRY_COUNT)))
    try:
        from sendspin_bridge.config import load_config

        cfg = load_config() or {}
        raw_cfg = cfg.get("SINK_RETRY_COUNT")
        if raw_cfg is not None and not isinstance(raw_cfg, bool):
            return max(1, min(30, int(raw_cfg)))
    except Exception:
        pass
    return 5


# BlueZ 5.82 + PipeWire publishes the A2DP sink profile as ``a2dp-sink``
# (with a dash); classic PulseAudio uses ``a2dp_sink`` (underscore). Both
# are accepted upstream by ``pactl set-card-profile``, so we treat them
# as equivalent here and pass through whichever the card actually
# advertises. Issue #314. Some builds add the codec to the name, such as
# ``a2dp_sink_sbc``, and offer no plain profile. Issue #643.
_A2DP_SINK_PROFILE_ALIASES = ("a2dp_sink", "a2dp-sink")
_HFP_PROFILE_MARKERS = (
    "headset-head-unit",
    "headset_head_unit",
    "headset-audio-gateway",
    "headset_audio_gateway",
    "handsfree",
    "headset",
)


@dataclass(frozen=True, slots=True)
class CardProfileState:
    """The profiles a bluez card actually offers and the one it is using."""

    active_profile: str
    profiles: tuple[str, ...]
    a2dp_available: bool
    hfp_available: bool

    @property
    def hfp_only(self) -> bool:
        return self.hfp_available and not self.a2dp_available

    @property
    def mode(self) -> str:
        active = self.active_profile.lower()
        if any(alias in active for alias in _A2DP_SINK_PROFILE_ALIASES):
            return "a2dp"
        if self.hfp_only:
            return "hfp_only"
        if any(marker in active for marker in _HFP_PROFILE_MARKERS):
            return "hfp"
        return "unknown" if not self.active_profile else "other"


def card_profile_state(pa_mac: str) -> CardProfileState | None:
    """Read the bluez card's profile set without switching anything.

    ``None`` means the card is not registered yet (normal immediately after a
    connect). An empty A2DP set with HFP profiles is the #586 shape: the peer
    supports A2DP but BlueZ never registered a sink profile.
    """
    expected = f"bluez_card.{pa_mac}"
    try:
        cards = list_cards() or []
    except Exception as exc:  # pragma: no cover — defensive
        logger.debug("list_cards failed while reading profiles: %s", exc)
        return None
    card = next((entry for entry in cards if entry.get("name") == expected), None)
    if card is None:
        return None
    profiles = tuple(str(profile) for profile in card.get("profiles") or ())
    active = str(card.get("active_profile") or "")
    return CardProfileState(
        active_profile=active,
        profiles=profiles,
        a2dp_available=_pick_a2dp_sink_profile(list(profiles)) is not None,
        hfp_available=any(marker in profile.lower() for profile in profiles for marker in _HFP_PROFILE_MARKERS),
    )


def _is_a2dp_sink_profile(profile: str) -> bool:
    """Whether *profile* is an A2DP sink profile, with or without a codec suffix."""
    return any(
        profile == alias or profile.startswith((f"{alias}_", f"{alias}-")) for alias in _A2DP_SINK_PROFILE_ALIASES
    )


def _pick_a2dp_sink_profile(profiles: list[str]) -> str | None:
    """Return the actual profile string the card advertises for A2DP
    sink, accepting either underscore (PulseAudio / legacy) or dash
    (PipeWire / BlueZ 5.82+) naming. A card that only has one profile per
    codec gets the first of them. ``None`` if there is no A2DP sink profile.
    """
    for alias in _A2DP_SINK_PROFILE_ALIASES:
        if alias in profiles:
            return alias
    return next((profile for profile in profiles if _is_a2dp_sink_profile(profile)), None)


#: Delays between attempts to set the A2DP sink profile (#476). Right after a connect the card
#: answers "Input/output error" until BlueZ has connected the sink profile; with bluez/bluez#1898
#: (the source profile is tried first) that can take a moment. The first attempt runs at once.
PROFILE_SWITCH_RETRY_S = (0.0, 0.5, 1.0, 2.0)


def _set_profile_with_retry(name: str, target: str) -> bool:
    """Switch the card's profile, retrying the transient refusal a fresh connect gives."""
    for delay in PROFILE_SWITCH_RETRY_S:
        if delay:
            time.sleep(delay)
        try:
            if set_card_profile(name, target):
                return True
        except Exception as exc:  # pragma: no cover — defensive
            logger.debug("Profile switch for %s errored: %s", name, exc)
    return False


def _switch_card_profile_to_a2dp(pa_mac: str) -> bool:
    """If a bluez_card for *pa_mac* exists with a non-A2DP-sink active
    profile and an A2DP-sink profile available, switch it. Accepts both
    ``a2dp_sink`` and ``a2dp-sink`` spellings (PulseAudio vs PipeWire).

    Returns ``True`` when a switch was performed (caller should retry sink
    discovery), ``False`` otherwise. Silently ignores all subprocess errors.
    """
    try:
        cards = list_cards() or []
    except Exception as exc:  # pragma: no cover — defensive
        logger.debug("list_cards failed during profile auto-switch: %s", exc)
        return False

    expected = f"bluez_card.{pa_mac}"
    for card in cards:
        name = card.get("name", "")
        if name != expected:
            continue
        active = card.get("active_profile") or ""
        profiles = card.get("profiles") or []
        if _is_a2dp_sink_profile(active):
            return False
        target = _pick_a2dp_sink_profile(profiles)
        if target is None:
            logger.warning(
                "BlueZ card %s has no A2DP sink profile available (active=%s, profiles=%s)",
                name,
                active or "—",
                ",".join(profiles) or "—",
            )
            return False
        logger.warning(
            "BlueZ card %s is in profile %s (has: %s) — switching to %s to expose audio sink",
            name,
            active or "—",
            ", ".join(profiles) or "—",
            target,
        )
        if _set_profile_with_retry(name, target):
            logger.info("✓ Switched %s to %s profile", name, target)
            return True
        logger.warning("Failed to switch %s to %s profile after %d attempts", name, target, len(PROFILE_SWITCH_RETRY_S))
        return False
    return False


def _cycle_card_profile_for_mac(pa_mac: str) -> bool:
    """Cycle the ``bluez_card.{pa_mac}`` profile off → A2DP-sink as a
    fallback. Accepts both ``a2dp_sink`` and ``a2dp-sink`` profile
    names.

    Used when the direct ``set_card_profile`` succeeded but PA still did
    not publish a ``bluez_sink.*`` for the device (state-confusion after
    ``module-rescue-streams`` / rapid reconnect). Returns ``True`` only
    when the off → A2DP-sink cycle completes successfully, including
    the final switch back to the target profile.
    """
    expected = f"bluez_card.{pa_mac}"
    try:
        cards = list_cards() or []
    except Exception as exc:  # pragma: no cover — defensive
        logger.debug("list_cards failed during profile cycle: %s", exc)
        return False
    card = next((c for c in cards if c.get("name") == expected), None)
    if card is None:
        return False
    profiles = card.get("profiles") or []
    target = _pick_a2dp_sink_profile(profiles)
    if target is None:
        return False
    logger.info("Cycling %s profile off→%s to force sink re-publish", expected, target)
    try:
        return bool(cycle_card_profile(expected, target))
    except Exception as exc:  # pragma: no cover — defensive
        logger.debug("cycle_card_profile(%s) errored: %s", expected, exc)
        return False


def _force_sbc_codec(pa_mac: str) -> None:
    """Attempt to force SBC codec on the BlueZ card for this device.

    SBC is the simplest mandatory A2DP codec — least CPU for the PA encoder.
    Silently ignores failures (older PA, device already on SBC, or PA 14 that
    lacks the send-message routing).
    """
    card_prefix = f"bluez_card.{pa_mac}"
    try:
        cards = subprocess.check_output(["pactl", "list", "short", "cards"], text=True, timeout=5)
        for line in cards.splitlines():
            if card_prefix in line:
                card_name = line.split()[1]
                result = subprocess.run(
                    [
                        "pactl",
                        "send-message",
                        f"/card/{card_name}/bluez5/set_codec",
                        "a2dp_sink",
                        "SBC",
                    ],
                    timeout=5,
                    check=False,
                    capture_output=True,
                    text=True,
                )
                if result.returncode == 0:
                    logger.info("✓ Forced SBC codec on %s", card_name)
                else:
                    logger.debug("SBC force failed for %s: %s", card_name, result.stderr.strip())
                return
    except (OSError, subprocess.SubprocessError) as e:
        logger.debug("SBC codec force skipped: %s", e)


def configure_bluetooth_audio(
    mac_address: str,
    prefer_sbc: bool,
    on_sink_found: Callable[[str, int | None], None] | None,
    host: BluetoothManagerHost | None,
    wait_with_cancel: Callable[[float], bool],
    *,
    device: BluetoothDevice | None = None,
    link_alive: Callable[[], bool] | None = None,
    allow_hfp: bool = False,
    logger: logging.Logger = logger,
) -> bool:
    """Configure PipeWire/PulseAudio to use a Bluetooth device as audio output.

    This is the standalone version of ``BluetoothManager.configure_bluetooth_audio``.
    The *wait_with_cancel* callback should sleep for the given duration while
    checking for reconnect cancellation; it returns ``True`` when the full
    duration elapsed normally, ``False`` if cancelled. *device_path* is the
    speaker's device module; when provided, it gates the
    LAST_SINKS fast-path on the A2DP transport state to avoid the issue #269
    AVDTP collision window.

    *link_alive* answers "is the link still up?"; when it goes down during the
    search, the search stops instead of spending its retry budget on a speaker
    that is gone (#476: a just-paired ENEBY drops the link, and five 3-second
    retries then delayed the reconnect that would have fixed it by 12 s). It
    is only consulted when the link was up as the search began, so a caller
    that could not tell gets the old behaviour.
    """
    try:
        address = DeviceAddress.require(mac_address)
        pa_mac = address.underscores

        # Try cached sink name first — avoids 3s A2DP delay on service restart
        from sendspin_bridge.config import load_player_state_for_mac

        cached_sink = load_player_state_for_mac(mac_address).get("sink")
        profile_state = card_profile_state(pa_mac)
        if profile_state is not None and not profile_state.a2dp_available and not allow_hfp:
            logger.warning(
                "BlueZ card %s has no A2DP sink profile (active=%s, profiles=%s); "
                "refusing to play through the HFP profile (#586)",
                f"bluez_card.{pa_mac}",
                profile_state.active_profile or "—",
                ", ".join(profile_state.profiles) or "—",
            )
            return False

        # Playback is A2DP-only unless this speaker is allowed the headset
        # profile (calls). PipeWire/WirePlumber restore the last profile it saw,
        # so a speaker that once landed in HFP comes back in HFP on every
        # reconnect — and `bluez_output.<MAC>.1` exists in both profiles, so the
        # sink lookup below cannot tell them apart (#476 follow-up).
        switched_from_headset = False
        if not allow_hfp and _switch_card_profile_to_a2dp(pa_mac):
            switched_from_headset = True
            if not wait_with_cancel(_A2DP_PROFILE_DELAY):
                return False

        fast_path_taken = False
        configured_sink: str | None = None
        success = False
        link_dropped = False
        # A speaker that was already down when the search started is the
        # caller's business — only a link that dies *during* the wait is worth
        # aborting for.
        watch_link = link_alive is not None and link_alive()
        if cached_sink and not switched_from_headset and get_sink_volume(cached_sink) is not None:
            # Even when the PA/PipeWire sink object exists, BlueZ's AVDTP
            # transport may still be settling after the reconnect. If the
            # peer has *already* brought the transport to "active" (an
            # inbound stream is being negotiated or running), taking the
            # fast-path here races with the anti-pop mute and triggers
            # AVDTP-Suspend from the peer → cancel_request collision in
            # bluetoothd. See issue #269.
            transport_state = device.transport_state_blocking() if device else None
            if transport_state == "active":
                logger.info(
                    "Cached sink %s present but MediaTransport1 is active — "
                    "falling back to delayed discovery to avoid AVDTP collision",
                    cached_sink,
                )
            else:
                logger.info(
                    "✓ Using cached sink: %s (skipped A2DP delay, transport=%s)",
                    cached_sink,
                    transport_state or "unknown",
                )
                configured_sink = cached_sink
                success = True
                fast_path_taken = True

        if not fast_path_taken:
            if cached_sink:
                logger.debug("Cached sink %s not available, falling back to discovery", cached_sink)
            # Wait for PipeWire/PulseAudio to register the device. After the
            # early profile switch the card already had its settle pause.
            if not switched_from_headset and not wait_with_cancel(_A2DP_PROFILE_DELAY):
                return False

            # Log available sinks for diagnostics
            sinks = list_sinks()
            logger.info("Available audio sinks: %s", [s["name"] for s in sinks])

            # Find the Bluetooth sink
            # CRITICAL: Audio routing — sink discovery with bounded retries (_SINK_RETRY_COUNT).
            # If no sink found after retries, BT speaker will connect but play no audio.
            # The names come from the shared grammar, which is also what reads
            # them back, so the two cannot drift apart again.
            sink_names = sink_name_candidates(address)
            known_names = {s["name"] for s in sinks}

            success = False
            configured_sink = None
            for attempt in range(_get_sink_retry_count()):
                for sink_name in sink_names:
                    if sink_name in known_names or get_sink_volume(sink_name) is not None:
                        logger.info("✓ Found audio sink: %s", sink_name)
                        configured_sink = sink_name
                        success = True
                        break
                    else:
                        logger.debug("Sink %s not found, trying next...", sink_name)
                if success:
                    break
                if watch_link and link_alive is not None and not link_alive():
                    link_dropped = True
                    logger.warning(
                        "Link to %s went away while looking for its audio sink — stopping the search",
                        mac_address,
                    )
                    break
                if attempt < _SINK_RETRY_COUNT - 1:
                    logger.info(
                        "Sink not yet available, retrying in 3s... (attempt %s/%s)",
                        attempt + 1,
                        _SINK_RETRY_COUNT,
                    )
                    if not wait_with_cancel(_SINK_RETRY_DELAY):
                        return False
                    sinks = list_sinks()
                    known_names = {s["name"] for s in sinks}

            # AKG Y500 / BlueZ 5.82 regression: card connects in headset_head_unit
            # profile and no bluez_*sink is ever exposed. If a bluez_card for this
            # MAC exists with a non-a2dp active profile, switch it to a2dp_sink
            # and try one more sink discovery pass.
            if not success and not link_dropped and _switch_card_profile_to_a2dp(pa_mac):
                if not wait_with_cancel(_SINK_RETRY_DELAY):
                    return False
                sinks = list_sinks()
                known_names = {s["name"] for s in sinks}
                for sink_name in sink_names:
                    if sink_name in known_names or get_sink_volume(sink_name) is not None:
                        logger.info("✓ Found audio sink after profile switch: %s", sink_name)
                        configured_sink = sink_name
                        success = True
                        break

            # Fallback: direct set_card_profile sometimes leaves the card on
            # a2dp_sink but PA never re-publishes bluez_sink.*. A cycle
            # off → wait → a2dp_sink forces the republish in that scenario.
            if not success and not link_dropped and _cycle_card_profile_for_mac(pa_mac):
                if not wait_with_cancel(_SINK_RETRY_DELAY):
                    return False
                sinks = list_sinks()
                known_names = {s["name"] for s in sinks}
                for sink_name in sink_names:
                    if sink_name in known_names or get_sink_volume(sink_name) is not None:
                        logger.info("✓ Found audio sink after profile cycle: %s", sink_name)
                        configured_sink = sink_name
                        success = True
                        break

        final_profile = card_profile_state(pa_mac)
        if (
            success
            and configured_sink
            and final_profile is not None
            and not final_profile.a2dp_available
            and not allow_hfp
        ):
            logger.warning(
                "BlueZ card %s exposed only HFP while looking for a sink; refusing to play through it (#586)",
                f"bluez_card.{pa_mac}",
            )
            success = False
            configured_sink = None

        if success and configured_sink:
            if prefer_sbc:
                _force_sbc_codec(pa_mac)

            # Ensure sink is unmuted (PulseAudio may mute on BT reconnect)
            set_sink_mute(configured_sink, False)

            # Resolve last saved volume for this device
            restored_volume = None
            try:
                last_volume = load_player_state_for_mac(mac_address).get("volume")
                if last_volume is not None and isinstance(last_volume, int) and 0 <= last_volume <= 100:
                    if set_sink_volume(configured_sink, last_volume):
                        logger.info("✓ Restored volume to %s%% for %s", last_volume, mac_address)
                        restored_volume = last_volume
            except (OSError, ValueError) as e:
                logger.warning("Could not restore volume: %s", e)

            if restored_volume is None:
                logger.info("No saved volume to restore, will use current volume")

            # Notify caller via callback (decoupled) or fall back to direct host mutation
            if on_sink_found:
                on_sink_found(configured_sink, restored_volume)
            elif host:
                host.bluetooth_sink_name = configured_sink
                logger.info("Stored Bluetooth sink for volume sync: %s", configured_sink)
                if restored_volume is not None:
                    host.update_status({"volume": restored_volume})

            # Cache sink name for faster restart
            save_device_sink(mac_address, configured_sink)
        elif not success and not link_dropped:
            logger.warning("Could not find Bluetooth sink for %s", mac_address)
            logger.warning("Audio may play from default device instead of Bluetooth")
            _warn_pipewire_session(known_names, device)

        return success

    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as e:
        logger.error("Error configuring Bluetooth audio: %s", e)
        return False


def _warn_pipewire_session(known_sink_names: set[str], device: BluetoothDevice | None = None) -> None:
    """Log a targeted warning when sink discovery fails on PipeWire.

    On PipeWire, Bluetooth audio sinks are managed by WirePlumber which
    runs as a user-session service (``systemd --user``).  After a host
    reboot without an active login session, WirePlumber may not be running
    and PipeWire will never create the ``bluez_output.*`` sink node.

    Even when WirePlumber *is* running, its ``with-logind`` option
    (enabled by default) causes continuous A2DP endpoint churn on headless
    systems — endpoints register then unregister every ~10 s, preventing
    any stable Bluetooth connection.

    This helper checks the audio backend and emits clear remediation hints
    so the operator doesn't have to dig through generic "sink not found" logs.
    """
    try:
        from sendspin_bridge.services.audio.pulse import get_server_name

        server = get_server_name()
    except Exception:
        return

    if not server or "pipewire" not in str(server).lower():
        return

    has_bt_sink = any(is_bluez_sink_name(n) for n in known_sink_names)
    if has_bt_sink:
        return

    # The file-path checks below (_warn_wireplumber_logind /
    # _warn_wireplumber_seat_monitoring) read host config files that are
    # invisible from inside a Docker container — they only ever fire on
    # bare-metal/LXC installs. The device module instead asks
    # BlueZ directly whether *any* local audio backend has registered
    # A2DP support for this device — a signal that works the same way
    # inside a container and is independent of audio server or
    # WirePlumber version.
    has_endpoint = device.has_media_endpoint_blocking() if device else None
    if has_endpoint is False:
        logger.warning(
            "BlueZ has no registered Bluetooth audio (A2DP) endpoint for this device at all — "
            "this is independent of PipeWire/PulseAudio internals: no local audio backend has "
            "claimed Bluetooth audio yet."
        )
    else:
        logger.warning(
            "PipeWire detected but no Bluetooth audio sinks are visible. "
            "WirePlumber (the Bluetooth policy manager) may not be running."
        )
    logger.warning(
        "On headless/server systems, run 'loginctl enable-linger <user>' "
        "so PipeWire + WirePlumber start at boot without a login session. "
        "See https://trudenboy.github.io/sendspin-bt-bridge/installation/docker/"
    )
    _warn_wireplumber_logind()
    _warn_wireplumber_seat_monitoring()


def _warn_wireplumber_logind() -> None:
    """Warn about WirePlumber ``with-logind`` causing A2DP endpoint churn.

    On headless PipeWire systems, WirePlumber's logind integration
    continuously re-registers and unregisters A2DP media endpoints with
    BlueZ (~every 10 s) because there is no active graphical seat.  This
    prevents any Bluetooth audio connection from stabilizing — the speaker
    connects briefly then drops with ``a2dp-sink profile connect failed:
    Protocol not available`` in bluetoothd logs.

    The fix is to disable ``with-logind`` in WirePlumber's bluetooth
    config.  This function detects the condition and logs the remedy.
    """
    logind_active = _is_wireplumber_logind_active()
    if logind_active is None:
        return  # cannot determine — stay silent
    if not logind_active:
        return  # already disabled — nothing to warn about

    logger.warning(
        "WirePlumber 'with-logind' is enabled — on headless systems this "
        "causes A2DP endpoint churn that prevents Bluetooth connections "
        "from stabilizing."
    )
    logger.warning(
        "Fix: create ~/.config/wireplumber/bluetooth.lua.d/51-disable-logind.lua "
        'containing:  bluez_monitor.properties["with-logind"] = false  — '
        "then restart WirePlumber. "
        "See https://trudenboy.github.io/sendspin-bt-bridge/installation/docker/"
    )


def _warn_wireplumber_seat_monitoring() -> None:
    """Warn about WirePlumber 0.5 ``seat-monitoring`` blocking BT sinks.

    The 0.5 series replaced the ``bluetooth.lua.d`` / ``with-logind``
    knob with the SPA-JSON ``monitor.bluez.seat-monitoring`` setting
    (enabled by default).  On headless systems with no active graphical
    seat it prevents WirePlumber from creating Bluetooth sink nodes at
    all — the speaker connects at the BlueZ level but no ``bluez_*``
    sink ever appears (issue #347, Raspberry Pi OS Trixie).
    """
    if not _is_wireplumber_seat_monitoring_active():
        return

    logger.warning(
        "WirePlumber 0.5 'monitor.bluez.seat-monitoring' appears enabled — on "
        "headless systems this prevents Bluetooth sink creation entirely."
    )
    logger.warning(
        "Fix: create ~/.config/wireplumber/wireplumber.conf.d/51-disable-seat-monitoring.conf "
        "containing:  wireplumber.profiles = { main = { monitor.bluez.seat-monitoring = disabled } }  — "
        "then restart WirePlumber (systemctl --user restart wireplumber). "
        "See https://trudenboy.github.io/sendspin-bt-bridge/installation/raspberry-pi/"
    )


def _is_wireplumber_seat_monitoring_active(
    *,
    _override_dirs: list | None = None,
    _default_cfg_path: str | os.PathLike[str] | None = None,
) -> bool | None:
    """Check whether WirePlumber 0.5's ``seat-monitoring`` is active.

    Returns ``False`` when a ``wireplumber.conf.d`` override disables it,
    ``True`` when the 0.5 config layout is present without such an
    override (the setting defaults to enabled and typically does not
    appear in the default config at all), and ``None`` when the 0.5
    layout cannot be detected (older WirePlumber, or config not visible
    from this process — the typical Docker case).
    """
    import pathlib

    # User override takes precedence (WirePlumber merges conf.d in order)
    if _override_dirs is None:
        _override_dirs = [
            pathlib.Path.home() / ".config" / "wireplumber" / "wireplumber.conf.d",
            pathlib.Path("/etc/wireplumber/wireplumber.conf.d"),
        ]
    for d in _override_dirs:
        try:
            for f in sorted(pathlib.Path(d).glob("*.conf")):
                try:
                    content = f.read_text()
                except OSError:
                    continue
                if "seat-monitoring" in content and "disabled" in content:
                    return False
        except OSError:
            continue

    # 0.5 layout marker: the monolithic SPA-JSON default config.
    if _default_cfg_path is None:
        _default_cfg_path = pathlib.Path("/usr/share/wireplumber/wireplumber.conf")
    try:
        content = pathlib.Path(_default_cfg_path).read_text()
    except OSError:
        return None

    # The default config rarely mentions the knob (enabled by default);
    # respect an explicit disable if a distro ships one.
    if "seat-monitoring" in content and "disabled" in content:
        return False
    return True


def _is_wireplumber_logind_active(
    *,
    _override_dirs: list | None = None,
    _default_cfg_path: str | os.PathLike[str] | None = None,
) -> bool | None:
    """Check whether WirePlumber's ``with-logind`` is active.

    Returns ``True`` if the default config has ``with-logind = true`` and
    no user override disables it.  Returns ``None`` when the check cannot
    be performed (e.g. config files unreadable).
    """
    import pathlib

    # User override takes precedence (WirePlumber merges lua.d in order)
    if _override_dirs is None:
        _override_dirs = [
            pathlib.Path.home() / ".config" / "wireplumber" / "bluetooth.lua.d",
            pathlib.Path("/etc/wireplumber/bluetooth.lua.d"),
        ]
    for d in _override_dirs:
        try:
            for f in sorted(pathlib.Path(d).glob("*.lua")):
                try:
                    content = f.read_text()
                except OSError:
                    continue
                # Look for explicit with-logind = false
                if "with-logind" in content and "false" in content:
                    return False
        except OSError:
            continue

    # Check default config
    if _default_cfg_path is None:
        _default_cfg_path = pathlib.Path("/usr/share/wireplumber/bluetooth.lua.d/50-bluez-config.lua")
    try:
        content = pathlib.Path(_default_cfg_path).read_text()
    except OSError:
        return None

    # Default WirePlumber ships with-logind = true
    if "with-logind" in content and "true" in content:
        return True

    return None
