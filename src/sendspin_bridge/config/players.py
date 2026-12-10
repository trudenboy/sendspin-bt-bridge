"""Schema v6 players: models and the conversions to and from the v5 device list.

A player is a Music Assistant player the bridge runs. ``backend`` says what it
plays to: a Bluetooth speaker today, a local PulseAudio/PipeWire sink later.
Volatile per-player state (volume, sink, released) lives in ``PLAYER_STATE``,
keyed by player id, so writing it does not look like a settings change.
"""

from __future__ import annotations

import logging
import math
import re
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from statistics import median
from typing import Annotated, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError, field_validator, model_validator

logger = logging.getLogger(__name__)

_MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")
BLUETOOTH: Final = "bluetooth_a2dp"
PULSE_SINK: Final = "pulse_sink"
SUPPORTED_ACTIONS: dict[str, tuple[str, ...]] = {
    BLUETOOTH: (
        "volume",
        "transport",
        "power_save",
        "reconnect",
        "repair",
        "standby",
        "claim",
        "pairing_window",
        "rssi",
        "battery",
    ),
    PULSE_SINK: ("volume", "transport", "power_save"),
}
LEGACY_DEVICE_STATE_KEYS = ("released", "released_by")
# v5 device keys that move into ``backend``.
_LEGACY_BACKEND_KEYS = ("mac", "adapter")


def normalize_mac(raw: object) -> str:
    """Upper-case, trimmed MAC, or "" when *raw* is not a MAC."""
    if not isinstance(raw, str):
        return ""
    mac = raw.strip().upper()
    return mac if _MAC_RE.match(mac) else ""


def player_id_for_mac(mac: str) -> str:
    """The player id Music Assistant knows a Bluetooth speaker by."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, mac.strip().lower()))


class BluetoothBackend(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["bluetooth_a2dp"] = BLUETOOTH
    mac: str
    adapter: str = Field("", json_schema_extra={"x-reconfig-scope": "warm"})

    @field_validator("mac", mode="before")
    @classmethod
    def _mac(cls, value: object) -> str:
        mac = normalize_mac(value)
        if not mac:
            raise ValueError(f"invalid MAC address {value!r}")
        return mac


class SinkMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    serial: str | None = None
    bus_path: str | None = None
    vendor_id: str | None = None
    product_id: str | None = None
    alsa_long_card_name: str | None = None


class PulseSinkBackend(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["pulse_sink"] = PULSE_SINK
    sink: str = Field(min_length=1, json_schema_extra={"x-reconfig-scope": "warm"})
    match: SinkMatch = Field(default_factory=SinkMatch)


Backend = Annotated[BluetoothBackend | PulseSinkBackend, Field(discriminator="type")]

# Host-offset cache in PLAYER_STATE: keyed by "<codec>:<rate>:<adapter>", at most 8 keys, 8 starts each.
AIR_HOST_OFFSET_MAX_ENTRIES: Final = 8
AIR_HOST_OFFSET_MAX_SAMPLES: Final = 8
AIR_HOST_OFFSET_MIN_SAMPLES: Final = 3
AIR_HOST_OFFSET_MAX_MAD_MS: Final = 15.0
AIR_HOST_OFFSET_CLAMP_MS: Final = 300.0
WARM_HOLD_DEFAULT_SECONDS: Final = 30
WARM_HOLD_MAX_SECONDS: Final = 300
PULSE_SINK_EXCLUDED_OPTIONS: Final[dict[str, tuple[str, ...]]] = {
    "idle_mode": ("auto_disconnect",),
    "keep_alive_method": ("infrasound",),
}
PULSE_SINK_DEFAULTS: Final[dict[str, str]] = {
    "volume_controller": "sendspin",
    "keep_alive_method": "silence",
}


class Player(BaseModel):
    # Extra keys survive (legacy keep-alive fields, future additions).
    model_config = ConfigDict(
        extra="allow",
        json_schema_extra={
            "x-backend-excluded": {k: list(v) for k, v in PULSE_SINK_EXCLUDED_OPTIONS.items()},
            "x-backend-defaults": dict(PULSE_SINK_DEFAULTS),
        },
    )

    id: str = Field(min_length=1, json_schema_extra={"x-reconfig-scope": "ignored"})
    name: str = Field("", json_schema_extra={"x-reconfig-scope": "warm", "x-reconfig-diff-key": "player_name"})
    enabled: bool = Field(True, json_schema_extra={"x-reconfig-scope": "lifecycle"})
    listen_port: int | None = Field(None, ge=1024, le=65535, json_schema_extra={"x-reconfig-scope": "warm"})
    listen_host: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "warm"})
    preferred_format: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "warm"})
    static_delay_ms: int | None = Field(None, ge=0, le=5000, json_schema_extra={"x-reconfig-scope": "hot"})
    static_delay_source: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "hot"})
    static_delay_calibrated_at: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "hot"})
    static_delay_codec: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "hot"})
    required_lead_time_ms: int | None = Field(None, ge=0, le=30000, json_schema_extra={"x-reconfig-scope": "hot"})
    min_buffer_ms: int | None = Field(None, ge=0, le=30000, json_schema_extra={"x-reconfig-scope": "hot"})
    volume_controller: Literal["pa", "sendspin"] | None = Field(None, json_schema_extra={"x-reconfig-scope": "warm"})
    idle_mode: Literal["default", "power_save", "auto_disconnect", "keep_alive"] | None = Field(
        None, json_schema_extra={"x-reconfig-scope": "hot"}
    )
    warm_hold_seconds: int | None = Field(
        WARM_HOLD_DEFAULT_SECONDS,
        ge=0,
        le=WARM_HOLD_MAX_SECONDS,
        json_schema_extra={"x-reconfig-scope": "hot"},
    )
    start_in_standby: StrictBool | None = Field(None, json_schema_extra={"x-reconfig-scope": "hot"})
    power_save_delay_minutes: int | None = Field(1, ge=0, le=60, json_schema_extra={"x-reconfig-scope": "hot"})
    idle_disconnect_minutes: int | None = Field(0, ge=0, json_schema_extra={"x-reconfig-scope": "hot"})
    # 0 switches keep-alive off; otherwise 30-3600 s. The schema advertises the
    # smallest value the UI lets a user enter (30); the validator also accepts 0.
    keepalive_interval: Annotated[int, Field(json_schema_extra={"minimum": 30, "x-reconfig-scope": "hot"})] | None = (
        Field(30, json_schema_extra={"x-reconfig-scope": "hot"})
    )
    keep_alive_method: Literal["infrasound", "silence", "none"] | None = None
    room_id: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "hot"})
    room_name: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "hot"})
    # false = this speaker runs the way it did before playout sync (legacy player,
    # not held warm, no automatic offset); null / true follow PLAYOUT_SYNC.
    playout_sync_enabled: StrictBool | None = Field(None, json_schema_extra={"x-reconfig-scope": "warm"})
    # Allow the coordinator to use this device's HFP/HSP profile for its
    # microphone or for an external call. None means "decide from the device
    # class": headsets yes, speakers with a microphone no.
    allow_call_mode: StrictBool | None = Field(None, json_schema_extra={"x-reconfig-scope": "hot"})
    backend: Backend

    @field_validator("keepalive_interval")
    @classmethod
    def _keepalive_interval_range(cls, value: int | None) -> int | None:
        if value is not None and value != 0 and not 30 <= value <= 3600:
            raise ValueError("keepalive_interval must be 0 (off) or between 30 and 3600")
        return value

    @model_validator(mode="after")
    def _backend_options(self) -> Player:
        if isinstance(self.backend, PulseSinkBackend):
            if self.idle_mode in PULSE_SINK_EXCLUDED_OPTIONS["idle_mode"]:
                raise ValueError("idle_mode 'auto_disconnect' is only for bluetooth_a2dp players")
            if self.start_in_standby:
                raise ValueError("start_in_standby is only for bluetooth_a2dp players")
            if self.keep_alive_method in PULSE_SINK_EXCLUDED_OPTIONS["keep_alive_method"]:
                raise ValueError("keep_alive_method 'infrasound' is only for bluetooth_a2dp players")
        return self


class PlayerState(BaseModel):
    model_config = ConfigDict(extra="ignore")

    volume: int | None = Field(None, ge=0, le=100)
    sink: str | None = None
    released: bool | None = None
    released_by: str | None = None
    air_host_offset: dict[str, Any] | None = None


def legacy_device_to_player(device: dict[str, Any], *, existing_id: str | None = None) -> dict[str, Any]:
    """Turn one v5 ``BLUETOOTH_DEVICES`` entry into a v6 player dict.

    Keys move as they are; ``player_name`` becomes ``name``, ``mac`` and
    ``adapter`` go into ``backend``, ``released``/``released_by`` are left out
    (they are state, see ``PLAYER_STATE``).
    """
    mac = normalize_mac(device.get("mac"))
    if not mac:
        raise ValueError(f"Bluetooth device without a valid MAC: {device.get('mac')!r}")
    player: dict[str, Any] = {"id": existing_id or player_id_for_mac(mac)}
    player["name"] = str(device.get("player_name") or "").strip() or mac
    for key, value in device.items():
        if key in ("player_name", "id", *_LEGACY_BACKEND_KEYS, *LEGACY_DEVICE_STATE_KEYS):
            continue
        player[key] = value
    player["backend"] = {"type": BLUETOOTH, "mac": mac, "adapter": str(device.get("adapter") or "").strip()}
    return player


def player_to_device_entry(player: dict[str, Any]) -> dict[str, Any] | None:
    """The v5-shaped view of a Bluetooth player (plus ``id``), or None."""
    backend = player.get("backend") if isinstance(player, dict) else None
    if not isinstance(backend, dict) or backend.get("type") != BLUETOOTH:
        return None
    mac = normalize_mac(backend.get("mac"))
    if not mac:
        return None
    entry: dict[str, Any] = {"mac": mac, "adapter": str(backend.get("adapter") or "")}
    entry["player_name"] = player.get("name") or mac
    for key, value in player.items():
        if key in ("name", "backend", "id"):
            continue
        entry[key] = value
    entry["id"] = str(player.get("id") or player_id_for_mac(mac))
    return entry


def device_entries(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Every Bluetooth player as a v5 device dict, ``released`` merged in from state."""
    players = config.get("players") if isinstance(config, dict) else None
    if not isinstance(players, list):
        return []
    raw_state = config.get("PLAYER_STATE")
    state: dict[str, Any] = raw_state if isinstance(raw_state, dict) else {}
    entries: list[dict[str, Any]] = []
    for player in players:
        entry = player_to_device_entry(player) if isinstance(player, dict) else None
        if entry is None:
            continue
        raw_entry_state = state.get(entry["id"])
        player_state_entry: dict[str, Any] = raw_entry_state if isinstance(raw_entry_state, dict) else {}
        for key in LEGACY_DEVICE_STATE_KEYS:
            if player_state_entry.get(key) is not None:
                entry[key] = player_state_entry[key]
        entries.append(entry)
    return entries


def get_players(config: dict[str, Any]) -> list[Player]:
    """Validated players; an invalid entry is skipped with a warning."""
    raw = config.get("players") if isinstance(config, dict) else None
    if not isinstance(raw, list):
        return []
    players: list[Player] = []
    for entry in raw:
        try:
            players.append(Player.model_validate(entry))
        except ValidationError as exc:
            logger.warning("Skipping invalid player %r: %s", entry, exc.errors(include_url=False))
    return players


def find_player_by_mac(config: dict[str, Any], mac: str) -> dict[str, Any] | None:
    """The live Bluetooth player dict for *mac* inside ``config["players"]``."""
    wanted = normalize_mac(mac)
    if not wanted:
        return None
    for player in config.get("players") or []:
        backend = player.get("backend") if isinstance(player, dict) else None
        if not isinstance(backend, dict) or backend.get("type") != BLUETOOTH:
            continue
        if normalize_mac(backend.get("mac")) == wanted:
            return player
    return None


def find_player_by_id(config: dict[str, Any], player_id: str) -> dict[str, Any] | None:
    """The live player dict with *player_id* inside ``config["players"]``."""
    for player in config.get("players") or []:
        if isinstance(player, dict) and player.get("id") == player_id:
            return player
    return None


def player_state(config: dict[str, Any], player_id: str) -> dict[str, Any]:
    """The live ``PLAYER_STATE[player_id]`` dict, created when missing."""
    state = config.get("PLAYER_STATE")
    if not isinstance(state, dict):
        state = config["PLAYER_STATE"] = {}
    entry = state.get(player_id)
    if not isinstance(entry, dict):
        entry = state[player_id] = {}
    return entry


def _air_host_key(codec: str | None, rate: int | None, adapter: str | None) -> str | None:
    if not isinstance(codec, str) or not isinstance(rate, int) or isinstance(rate, bool):
        return None
    clean_codec = codec.strip().lower()
    clean_adapter = normalize_mac(adapter)
    if not clean_codec or rate <= 0 or not clean_adapter:
        return None
    return f"{clean_codec}:{rate}:{clean_adapter}"


def _updated_at(entry: Mapping[str, Any]) -> datetime:
    try:
        when = datetime.fromisoformat(str(entry.get("updated_at")).replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=UTC)
    return when if when.tzinfo is not None else when.replace(tzinfo=UTC)


def valid_air_host_offset_map(raw: object) -> dict[str, dict[str, Any]]:
    """Validate volatile per-key host-offset cache entries stored in ``PLAYER_STATE``."""
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, dict[str, Any]] = {}
    for key, entry in raw.items():
        if not isinstance(key, str) or not isinstance(entry, dict):
            continue
        raw_samples = entry.get("samples_ms")
        if not isinstance(raw_samples, list):
            continue
        samples = [
            max(-AIR_HOST_OFFSET_CLAMP_MS, min(AIR_HOST_OFFSET_CLAMP_MS, float(v)))
            for v in raw_samples
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
        ][-AIR_HOST_OFFSET_MAX_SAMPLES:]
        if not samples:
            continue
        med = float(median(samples))
        cleaned[key] = {
            "samples_ms": samples,
            "offset_ms": round(med, 3),
            "updated_at": str(entry.get("updated_at") or ""),
        }
    if len(cleaned) > AIR_HOST_OFFSET_MAX_ENTRIES:
        newest = sorted(cleaned.keys(), key=lambda k: _updated_at(cleaned[k]), reverse=True)[
            :AIR_HOST_OFFSET_MAX_ENTRIES
        ]
        cleaned = {k: cleaned[k] for k in newest}
    return cleaned


def resolve_air_host_offset(
    state_entry: Mapping[str, Any] | None, codec: str | None, rate: int | None, adapter: str | None
) -> float | None:
    """Return cached host offset ``P`` (ms) when >= 3 consistent starts exist, else ``None``."""
    if not isinstance(state_entry, Mapping):
        return None
    key_str = _air_host_key(codec, rate, adapter)
    if key_str is None:
        return None
    entry = valid_air_host_offset_map(state_entry.get("air_host_offset")).get(key_str)
    if entry is None:
        return None
    samples = entry["samples_ms"]
    if len(samples) < AIR_HOST_OFFSET_MIN_SAMPLES:
        return None
    med = float(median(samples))
    mad = float(median([abs(s - med) for s in samples]))
    if mad > AIR_HOST_OFFSET_MAX_MAD_MS:
        return None
    return float(entry["offset_ms"])


def record_air_host_offset(
    raw_map: object, key: tuple[str, int, str], offset_ms: float, now_iso: str
) -> dict[str, dict[str, Any]]:
    """Record one clean-start host-offset observation in ``PLAYER_STATE.air_host_offset``."""
    codec, rate, adapter = key
    key_str = _air_host_key(codec, rate, adapter)
    if key_str is None:
        raise ValueError(f"Invalid air host offset key {key!r}")
    if isinstance(offset_ms, bool) or not math.isfinite(offset_ms):
        raise ValueError(f"Invalid host offset value {offset_ms!r}")
    clamped = round(max(-AIR_HOST_OFFSET_CLAMP_MS, min(AIR_HOST_OFFSET_CLAMP_MS, float(offset_ms))), 3)
    valid = valid_air_host_offset_map(raw_map)
    prev_samples = list(valid[key_str]["samples_ms"]) if key_str in valid else []
    samples = [*prev_samples, clamped][-AIR_HOST_OFFSET_MAX_SAMPLES:]
    valid[key_str] = {
        "samples_ms": samples,
        "offset_ms": round(float(median(samples)), 3),
        "updated_at": now_iso,
    }
    return valid_air_host_offset_map(valid)


def supported_actions_for(backend_type: str) -> list[str]:
    """What a player of this backend can do (``Device.supported_actions``)."""
    return list(SUPPORTED_ACTIONS.get(backend_type, ()))
