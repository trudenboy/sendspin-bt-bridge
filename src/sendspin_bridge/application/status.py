"""The bridge's current state as API v1 models — one build serves REST and events."""

from __future__ import annotations

import os
import socket
from dataclasses import asdict

from sendspin_bridge.application import read_model
from sendspin_bridge.application.models import (
    Bridge,
    BridgeStatus,
    BridgeVerdict,
    Device,
    DisabledDevice,
    Group,
    SendspinSourceStatus,
    StartupProgress,
    UpdateInfo,
)
from sendspin_bridge.application.models.devices import LinkStatus
from sendspin_bridge.config import load_config
from sendspin_bridge.services.bluetooth.device_registry import get_device_registry_snapshot
from sendspin_bridge.services.diagnostics.status_model import ma_account_state


def bridge_name(config: dict) -> str:
    """BRIDGE_NAME as the bridge uses it: ``auto``/``hostname``/empty mean the host name."""
    raw = str(config.get("BRIDGE_NAME") or os.getenv("BRIDGE_NAME") or "").strip()
    return socket.gethostname() if raw.lower() in ("", "auto", "hostname") else raw


def _disabled(entry: dict, config: dict) -> DisabledDevice:
    """A disabled player, with its output and room from its config entry when the startup list lacks them."""
    from sendspin_bridge.config import _player_id_from_mac
    from sendspin_bridge.config.players import PULSE_SINK, find_player_by_id

    mac = entry.get("mac")
    player_id = entry.get("id") or (_player_id_from_mac(str(mac)) if mac else None)
    player = find_player_by_id(config, str(player_id)) if player_id else None
    from_config: dict = {}
    if player:
        raw_backend = player.get("backend")
        backend: dict = raw_backend if isinstance(raw_backend, dict) else {}
        if not entry.get("sink") and backend.get("type") == PULSE_SINK and backend.get("sink"):
            from_config["sink"] = backend["sink"]
        if not entry.get("room_name") and player.get("room_name"):
            from_config["room_name"] = player["room_name"]
    return DisabledDevice.model_validate({**entry, **from_config, "id": player_id})


def _disabled_running(device) -> DisabledDevice:
    """A disabled speaker whose client still runs: its commands take the client's id."""
    return DisabledDevice.model_validate(
        {
            "id": device.player_id,
            "mac": device.bluetooth_mac,
            "player_name": device.player_name,
            "adapter": device.bluetooth_adapter,
            "room_name": device.room_name,
            "enabled": False,
        }
    )


def _device(running_device, config: dict) -> Device:
    """The /devices entry for a running speaker, tied to its configuration entry.

    A Bluetooth speaker is found by its MAC; a pulse_sink player's runtime id
    is its config id.
    """
    from sendspin_bridge.config.players import (
        PULSE_SINK,
        WARM_HOLD_DEFAULT_SECONDS,
        find_player_by_id,
        find_player_by_mac,
    )

    status = running_device.to_dict()
    mac = status.get("bluetooth_mac")
    if status.get("backend_type") == PULSE_SINK:
        player = find_player_by_id(config, str(status.get("player_id") or ""))
    else:
        player = find_player_by_mac(config, str(mac)) if mac else None
    warm_hold = player.get("warm_hold_seconds") if isinstance(player, dict) else None
    return Device.from_status(
        status,
        config_id=str(player["id"]) if player and player.get("id") else None,
        playout_sync_enabled=not (player and player.get("playout_sync_enabled") is False),
        warm_hold_seconds=int(warm_hold)
        if isinstance(warm_hold, int) and not isinstance(warm_hold, bool)
        else WARM_HOLD_DEFAULT_SECONDS,
    )


def build_status(*, auth_enabled: bool) -> BridgeStatus:
    """Bridge, devices and groups, with guidance — what the dashboard renders."""
    from sendspin_bridge.services.lifecycle.bridge_runtime_state import get_bridge_system_info

    inputs = read_model.inputs_now(registry=get_device_registry_snapshot(), config=load_config())
    view = read_model.build(inputs)
    snapshot, config, startup = inputs.snapshot, inputs.config, inputs.startup_progress
    # A speaker disabled since the bridge started keeps its client until a
    # restart; it belongs with the disabled speakers all the same.
    running = [d for d in snapshot.devices if d.enabled]
    off = [d for d in snapshot.devices if not d.enabled]
    info = get_bridge_system_info()
    verdict = view.verdict
    bridge = Bridge(
        name=bridge_name(config),
        version=info.get("version", ""),
        build_date=info.get("build_date", ""),
        hostname=info.get("hostname", ""),
        ip_address=info.get("ip_address", ""),
        uptime=info.get("uptime", ""),
        runtime=info.get("runtime", "unknown"),
        runtime_mode=snapshot.runtime_mode,
        config_schema_version=info.get("config_schema_version"),
        ipc_protocol_version=info.get("ipc_protocol_version"),
        auth_enabled=auth_enabled,
        show_technical_details=bool(config.get("SHOW_TECHNICAL_DETAILS", False)),
        ma_connected=snapshot.ma_connected,
        music_assistant_account=LinkStatus(
            **asdict(
                ma_account_state(
                    configured=bool(config.get("MA_API_URL") and config.get("MA_API_TOKEN")),
                    connected=bool(snapshot.ma_connected),
                )
            )
        ),
        verdict=BridgeVerdict(level=verdict.level, count=verdict.count),
        ma_web_url=snapshot.ma_web_url,
        ma_addon_slug=snapshot.ma_addon_slug,
        device_count=len(running),
        disabled_devices=[_disabled(d, config) for d in snapshot.disabled_devices]
        + [_disabled_running(d) for d in off],
        startup=StartupProgress(**startup) if startup else None,
        update_available=UpdateInfo(**snapshot.update_available) if snapshot.update_available else None,
        mock_runtime=snapshot.mock_runtime.to_dict() if snapshot.mock_runtime else None,
        sendspin_source=_sendspin_source(config),
        preflight=inputs.preflight,
        state_model=view.bridge_state.to_dict(),
        guidance=view.guidance,
        onboarding=view.onboarding,
        recovery=view.recovery,
    )
    return BridgeStatus(
        bridge=bridge,
        devices=[_device(device, config) for device in running],
        groups=[Group.from_snapshot(group.to_dict()) for group in snapshot.groups],
    )


def _sendspin_source(config: dict) -> SendspinSourceStatus | None:
    """The source's state, also while the feed is off and its error must show.

    A bridge configured for the source always reports it. A bridge whose feed is
    off reports the phone pairing window (or the bond it produced) with
    ``enabled`` false: the Hardware page shows the window the operator opened,
    and capture stays off. It also keeps reporting a failed headset hand-off:
    the operator switched the feed off, the return to A2DP failed, and that
    error is the only public explanation for a silent speaker. Any other off
    bridge reports nothing.
    """
    from sendspin_bridge.services.source import state as source_state

    current = source_state.snapshot()
    if not (
        config.get("SENDSPIN_SOURCE") or current.pairing_until or current.paired_phone_mac or _headset_restore_failed()
    ):
        return None
    from sendspin_bridge.application import source as source_uc

    data = source_uc.status(config).as_status_dict()
    if not config.get("SENDSPIN_SOURCE"):
        data["enabled"] = False
    return SendspinSourceStatus(**data)


def _headset_restore_failed() -> bool:
    """Is a headset stuck after its A2DP restore failed (manual retry pending)?"""
    from sendspin_bridge.services.bluetooth.headset import get_headset_profiles

    return get_headset_profiles().restore_failed()


def find_client(device_id: str):
    """The running client for *device_id*, or raise 404."""
    from sendspin_bridge.application.errors import UseCaseError

    for client in get_device_registry_snapshot().active_clients:
        if str(getattr(client, "player_id", "") or "") == device_id:
            return client
    raise UseCaseError(404, "unknown_device", f"Unknown device: {device_id}")
