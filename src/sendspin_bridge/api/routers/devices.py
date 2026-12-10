"""Commands on speakers and groups."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from sendspin_bridge.api.auth import require_principal
from sendspin_bridge.api.errors import PROBLEM_RESPONSES
from sendspin_bridge.application import config as cfg
from sendspin_bridge.application import devices as dev
from sendspin_bridge.application import playback
from sendspin_bridge.application.errors import UseCaseError
from sendspin_bridge.application.jobs import Job
from sendspin_bridge.application.models.devices import Device
from sendspin_bridge.config.players import Player

router = APIRouter(tags=["devices"], dependencies=[Depends(require_principal)], responses=PROBLEM_RESPONSES)


def supports(action: str) -> Any:
    """Route dependency: 409 unless the device's backend supports *action*."""

    def _check(device_id: str) -> None:
        dev.require_action(device_id, action)

    return Depends(_check)


class VolumeIn(BaseModel):
    level: int = Field(ge=0, le=100)


class VolumeOut(BaseModel):
    volume: int
    results: list[dict[str, Any]] | None = None


class MuteIn(BaseModel):
    muted: bool | None = Field(default=None, description="Omit to toggle.")


class MuteOut(BaseModel):
    muted: bool


class PlaybackIn(BaseModel):
    action: Literal["pause", "play"]


class TransportIn(BaseModel):
    command: playback.TransportAction
    value: Any = Field(
        default=None,
        description="volume: 0-100; mute: bool; seek: ms position; seek_relative: signed ms offset.",
    )


class ManagementIn(BaseModel):
    enabled: bool = Field(description="false releases the speaker to the host, true reclaims it.")


class PowerSaveIn(BaseModel):
    enabled: bool


class RepairIn(BaseModel):
    quiesce_adapter: StrictBool = Field(
        default=False, description="Park other speakers on this adapter during the attempt (single-adapter hosts)."
    )


class LatencyIn(BaseModel):
    field: playback.LatencyField = "static_delay_ms"
    value: float
    source: Literal["manual", "recommendation", "manual_calibration", "microphone_calibration"] = "manual"
    recommendation_revision: str | None = None


class LatencyOut(BaseModel):
    field: str
    value: int


class PlayerBackendPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adapter: str | None = Field(default=None, description="Bluetooth adapter id or MAC for bluetooth_a2dp players.")
    sink: str | None = Field(default=None, description="PulseAudio/PipeWire sink name for pulse_sink players.")


class PlayerSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    enabled: StrictBool | None = None
    backend: PlayerBackendPatch | None = None
    listen_port: int | None = None
    listen_host: str | None = None
    preferred_format: str | None = None
    static_delay_ms: int | None = None
    required_lead_time_ms: int | None = None
    min_buffer_ms: int | None = None
    volume_controller: Literal["pa", "sendspin"] | None = None
    idle_mode: Literal["default", "power_save", "auto_disconnect", "keep_alive"] | None = None
    warm_hold_seconds: int | None = None
    start_in_standby: StrictBool | None = None
    power_save_delay_minutes: int | None = None
    idle_disconnect_minutes: int | None = None
    keepalive_interval: int | None = None
    keep_alive_method: Literal["infrasound", "silence", "none"] | None = None
    room_id: str | None = None
    room_name: str | None = None
    playout_sync_enabled: StrictBool | None = None
    allow_call_mode: StrictBool | None = None


class DevicePatchIn(BaseModel):
    enabled: bool | None = Field(default=None, description="Enable or disable the speaker.")
    playout_sync_enabled: StrictBool | None = Field(
        default=None,
        description="false runs this speaker the way it worked before playout sync; true follows the bridge setting.",
    )
    settings: PlayerSettingsPatch | None = Field(
        default=None,
        description="Partial update of this player's configuration entry; omitted fields stay untouched and null resets optional fields.",
    )

    @model_validator(mode="after")
    def _something_to_change(self) -> DevicePatchIn:
        has_settings = self.settings is not None and bool(self.settings.model_fields_set)
        if self.enabled is None and self.playout_sync_enabled is None and not has_settings:
            raise ValueError("send enabled, playout_sync_enabled, and/or non-empty settings")
        return self


class DevicePatchOut(BaseModel):
    """Only the parts that were changed are sent (a key is left out, never null)."""

    enabled: bool | None = Field(default=None, description="Sent when ``enabled`` was changed.")
    restart_required: bool | None = Field(default=None, description="Sent with ``enabled``.")
    playout_sync_enabled: bool | None = Field(default=None, description="Sent when the opt-out was changed.")
    player: Player | None = Field(
        default=None, description="Persisted player configuration entry after ``settings`` patch."
    )
    reconfig: dict[str, Any] | None = Field(default=None, description="Reconfiguration actions applied by the patch.")
    device: Device | None = Field(
        default=None, description="The updated speaker, a complete Device, when it is running."
    )


@router.patch(
    "/devices/{device_id}",
    response_model=DevicePatchOut,
    summary="Change a speaker's settings",
)
def patch_device(device_id: str, body: DevicePatchIn) -> JSONResponse:
    """Enable/disable, opt in/out of playout sync, or partially patch this player's settings."""
    result: dict[str, Any] = {}
    if body.settings is None:
        if body.enabled is not None:
            result.update(dev.set_enabled(device_id, body.enabled))
        if body.playout_sync_enabled is not None:
            result.update(dev.set_playout_sync(device_id, body.playout_sync_enabled))
    else:
        patch_dict: dict[str, Any] = {}
        for field_name in body.settings.model_fields_set:
            if field_name == "backend":
                backend_patch = body.settings.backend
                if backend_patch is None:
                    raise UseCaseError(422, "player_backend_immutable", "backend cannot be null")
                patch_dict["backend"] = {sub: getattr(backend_patch, sub) for sub in backend_patch.model_fields_set}
            else:
                patch_dict[field_name] = getattr(body.settings, field_name)
        if body.enabled is not None:
            if "enabled" in patch_dict:
                patch_dict["enabled"] = body.enabled
            else:
                result.update(dev.set_enabled(device_id, body.enabled))
        if body.playout_sync_enabled is not None and "playout_sync_enabled" not in patch_dict:
            patch_dict["playout_sync_enabled"] = body.playout_sync_enabled
        if patch_dict:
            result.update(cfg.patch_player_settings(device_id, patch_dict))

    # Built part by part: unchanged parts are left out, while ``device`` keeps
    # every key of a Device (its null values included).
    content: dict[str, Any] = {}
    for key in ("enabled", "restart_required", "playout_sync_enabled", "reconfig"):
        if result.get(key) is not None:
            content[key] = result[key]
    if result.get("player") is not None:
        content["player"] = Player.model_validate(result["player"]).model_dump(mode="json")
    device = result.get("device")
    if device is not None:
        content["device"] = Device.model_validate(device).model_dump(mode="json")
    return JSONResponse(content)


class RemovedOut(BaseModel):
    removed: bool
    reconfig: dict[str, Any] = Field(default_factory=dict)


@router.delete("/devices/{device_id}", response_model=RemovedOut, summary="Remove a speaker from the bridge")
def delete_device(device_id: str) -> RemovedOut:
    """Stops its player and removes its Bluetooth bond, as removing it from the settings does."""
    return RemovedOut(**dev.remove(device_id))


@router.put(
    "/devices/{device_id}/volume", response_model=VolumeOut, summary="Set volume", dependencies=[supports("volume")]
)
def put_volume(device_id: str, body: VolumeIn) -> VolumeOut:
    return VolumeOut(**playback.set_device_volume(device_id, body.level))


@router.put(
    "/devices/{device_id}/mute",
    response_model=MuteOut,
    summary="Mute, unmute or toggle",
    dependencies=[supports("volume")],
)
def put_mute(device_id: str, body: MuteIn) -> MuteOut:
    return MuteOut(**playback.set_device_mute(device_id, body.muted))


@router.post(
    "/devices/{device_id}/a2dp-retry",
    status_code=202,
    summary="Retry the A2DP profile for a Bluetooth player",
)
def post_a2dp_retry(device_id: str) -> dict[str, Any]:
    """Bounded A2DP recovery (#586); a host that only exposes HFP stays unavailable."""
    return dev.retry_a2dp(device_id)


@router.post("/devices/{device_id}/unmute-sink", status_code=204, summary="Recovery: unmute the audio sink itself")
def post_unmute_sink(device_id: str) -> Response:
    playback.unmute_sink(device_id)
    return Response(status_code=204)


@router.post(
    "/devices/{device_id}/playback", status_code=202, summary="Pause or play", dependencies=[supports("transport")]
)
def post_playback(device_id: str, body: PlaybackIn) -> Response:
    playback.device_playback(device_id, body.action)
    return Response(status_code=202)


@router.post(
    "/devices/{device_id}/transport",
    status_code=204,
    summary="Native Sendspin transport command",
    dependencies=[supports("transport")],
)
def post_transport(device_id: str, body: TransportIn) -> Response:
    playback.transport(device_id, body.command, body.value)
    return Response(status_code=204)


@router.get(
    "/devices/{device_id}/artwork",
    response_class=Response,
    responses={200: {"content": {"image/*": {}}, "description": "Track artwork image"}},
    summary="Native Sendspin track artwork",
)
def get_device_artwork(device_id: str, v: str | None = None) -> Response:
    body, content_type = playback.get_device_artwork(device_id)
    max_age = 3600 if v else 60
    headers = {
        "Cache-Control": f"private, max-age={max_age}",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "X-Content-Type-Options": "nosniff",
    }
    if content_type == "application/octet-stream":
        headers["Content-Disposition"] = "attachment"
    return Response(body, media_type=content_type, headers=headers)


@router.put("/devices/{device_id}/latency", response_model=LatencyOut, summary="Set a latency value")
def put_latency(device_id: str, body: LatencyIn) -> LatencyOut:
    return LatencyOut(
        **playback.set_latency(
            device_id,
            body.field,
            body.value,
            source=body.source,
            recommendation_revision=body.recommendation_revision,
        )
    )


@router.put("/devices/{device_id}/management", status_code=204, summary="Release or reclaim the speaker")
def put_management(device_id: str, body: ManagementIn) -> Response:
    dev.set_management(device_id, body.enabled)
    return Response(status_code=204)


@router.put(
    "/devices/{device_id}/power-save",
    status_code=204,
    summary="Suspend or resume the audio sink",
    dependencies=[supports("power_save")],
)
def put_power_save(device_id: str, body: PowerSaveIn) -> Response:
    dev.set_power_save(device_id, body.enabled)
    return Response(status_code=204)


@router.post(
    "/devices/{device_id}/standby",
    status_code=204,
    summary="Disconnect and park the player",
    dependencies=[supports("standby")],
)
def post_standby(device_id: str) -> Response:
    dev.standby(device_id)
    return Response(status_code=204)


@router.post(
    "/devices/{device_id}/wake", status_code=204, summary="Wake from standby", dependencies=[supports("standby")]
)
def post_wake(device_id: str) -> Response:
    dev.wake(device_id)
    return Response(status_code=204)


@router.post(
    "/devices/{device_id}/reconnect",
    status_code=202,
    response_model=Job,
    summary="Reconnect",
    dependencies=[supports("reconnect")],
)
def post_reconnect(device_id: str) -> Job:
    return dev.reconnect(device_id)


@router.post(
    "/devices/{device_id}/repair",
    status_code=202,
    response_model=Job,
    summary="Pair again and connect",
    dependencies=[supports("repair")],
)
def post_repair(device_id: str, body: RepairIn | None = None) -> Job:
    return dev.repair(device_id, quiesce_adapter=bool(body and body.quiesce_adapter))


@router.post(
    "/devices/{device_id}/claim",
    status_code=204,
    summary="Become the multipoint speaker's active source",
    dependencies=[supports("claim")],
)
def post_claim(device_id: str) -> Response:
    dev.claim_audio(device_id)
    return Response(status_code=204)


@router.post(
    "/devices/{device_id}/pairing-window",
    status_code=202,
    summary="Let Music Assistant pair (Sendspin)",
    dependencies=[supports("pairing_window")],
)
def post_pairing_window(device_id: str) -> Response:
    playback.open_pairing_window(device_id)
    return Response(status_code=202)


@router.delete(
    "/devices/{device_id}/pairing-window",
    status_code=204,
    summary="Close Sendspin pairing window",
    dependencies=[supports("pairing_window")],
)
def delete_pairing_window(device_id: str) -> Response:
    playback.close_pairing_window(device_id)
    return Response(status_code=204)


@router.put("/groups/{group_id}/volume", response_model=VolumeOut, summary="Set volume for every member")
def put_group_volume(group_id: str, body: VolumeIn) -> VolumeOut:
    return VolumeOut(**playback.set_group_volume(group_id, body.level))


@router.post("/groups/{group_id}/playback", response_model=dict[str, Any], summary="Pause or resume a group")
def post_group_playback(group_id: str, body: PlaybackIn) -> dict[str, Any]:
    return playback.group_playback(group_id, body.action)


@router.post("/playback", response_model=dict[str, Any], summary="Pause or resume everything")
def post_all_playback(body: PlaybackIn) -> dict[str, Any]:
    return playback.all_playback(body.action)
