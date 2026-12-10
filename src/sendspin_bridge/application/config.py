"""Bridge configuration get, validate, import, export, and save use cases."""

from __future__ import annotations

import copy
import functools
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from sendspin_bridge.application.diagnostics import invalidate_preflight_probe
from sendspin_bridge.application.errors import UseCaseError, config_write_error
from sendspin_bridge.config import (
    CONFIG_ALLOWED_KEYS,
    CONFIG_FILE,
    DEFAULT_UPDATE_CHANNEL,
    RUNTIME_STATE_CONFIG_KEYS,
    SENSITIVE_CONFIG_KEYS,
    _player_id_from_mac,
    config_lock,
    detect_ha_addon_channel,
    is_valid_web_host,
    load_config,
    normalize_update_channel,
    resolve_base_listen_port,
    resolve_web_port,
)
from sendspin_bridge.config.store import ConfigStore
from sendspin_bridge.services import (
    bt_remove_device as _bt_remove_device,
)
from sendspin_bridge.services.bluetooth import _MAC_RE
from sendspin_bridge.services.bluetooth.adapter_names import refresh_adapter_name_cache
from sendspin_bridge.services.bluetooth.device_registry import get_device_registry_snapshot
from sendspin_bridge.services.diagnostics.compatibility_capabilities import get_compatibility_capabilities
from sendspin_bridge.services.ha.ha_addon import (
    get_self_delivery_channel,
    reset_ma_addon_cache,
)
from sendspin_bridge.services.infrastructure.config_diff import diff_configs
from sendspin_bridge.services.infrastructure.config_validation import validate_uploaded_config
from sendspin_bridge.services.lifecycle.bridge_runtime_state import get_activation_context, get_main_loop
from sendspin_bridge.services.lifecycle.reconfig_orchestrator import ReconfigOrchestrator
from sendspin_bridge.services.lifecycle.status_snapshot import build_device_snapshot
from sendspin_bridge.services.music_assistant.ma_client import fetch_all_players_snapshot

logger = logging.getLogger(__name__)


# Keys accepted via POST/PUT /api/config.  Sensitive keys (passwords, tokens,
# secrets) and internal runtime-state keys are intentionally excluded so
# they cannot be overwritten by the web form.
_ALLOWED_POST_CONFIG_KEYS = (
    CONFIG_ALLOWED_KEYS - SENSITIVE_CONFIG_KEYS - RUNTIME_STATE_CONFIG_KEYS - {"MA_AUTH_PROVIDER"}
) | {
    "MA_API_TOKEN",
    # ``HA_INTEGRATION`` round-trips through the Settings → Home Assistant
    # tab; it's in SENSITIVE_CONFIG_KEYS only because it nests an MQTT
    # password.  POSTing the block back is fine because the password
    # is redacted at download time (see ``_sanitize_download_config``).
    "HA_INTEGRATION",
}


_DOWNLOAD_REDACTED_KEYS = tuple(
    sorted((SENSITIVE_CONFIG_KEYS - {"HA_INTEGRATION"}) | {"MA_TOKEN_INSTANCE_HOSTNAME", "MA_TOKEN_LABEL"})
)


def _sanitize_download_config(config: dict) -> dict:
    """Return a copy of config safe for export/download sharing."""
    sanitized = dict(config)
    for key in _DOWNLOAD_REDACTED_KEYS:
        sanitized.pop(key, None)
    # HA_INTEGRATION nests an MQTT password — redact only that leaf so the
    # rest of the block survives a config-share/diagnostic dump.
    ha_integration = sanitized.get("HA_INTEGRATION")
    if isinstance(ha_integration, dict):
        cloned = {k: (dict(v) if isinstance(v, dict) else v) for k, v in ha_integration.items()}
        mqtt = cloned.get("mqtt")
        if isinstance(mqtt, dict) and mqtt.get("password"):
            mqtt["password"] = "***REDACTED***"
        sanitized["HA_INTEGRATION"] = cloned
    return sanitized


def _as_v6(file_config: dict) -> dict:
    """A deep copy of *file_config* with any v5 device keys moved into ``players``."""
    from sendspin_bridge.config.migration import migrate_v5_to_v6

    converted = copy.deepcopy(file_config)
    migrate_v5_to_v6(converted)
    return converted


def _read_sinks_for(payload_players: list) -> list:
    """The local sink inventory when a payload player needs it, else nothing.

    Read before ``config_lock`` is taken: the read runs on the bridge loop,
    and code there takes the lock.
    """
    needs = any(
        isinstance(p, dict)
        and isinstance(p.get("backend"), dict)
        and p["backend"].get("type") == "pulse_sink"
        and p["backend"].get("sink")
        for p in payload_players
    )
    if not needs:
        return []
    from sendspin_bridge.application.audio import read_local_sinks

    return read_local_sinks()


def _bt_adapters_by_mac(players_list: list[Any]) -> dict[str, str]:
    """Return ``{MAC: adapter}`` for every Bluetooth player entry in *players_list*."""
    from sendspin_bridge.config.players import BLUETOOTH, normalize_mac

    result: dict[str, str] = {}
    for player in players_list:
        if not isinstance(player, dict):
            continue
        backend = player.get("backend")
        if not isinstance(backend, dict) or backend.get("type") != BLUETOOTH:
            continue
        mac = normalize_mac(backend.get("mac"))
        if mac:
            result[mac] = str(backend.get("adapter") or "")
    return result


def _resolve_players_for_save(
    payload_players: list[Any],
    existing_file: dict[str, Any],
    sinks_now: list[Any] | None = None,
    *,
    incoming_delay_intent: dict[str, dict[str, bool]] | None = None,
) -> list[dict[str, Any]]:
    """Resolve and normalize v6 ``players`` to write, in payload order.

    A Bluetooth player keeps the ``id`` its MAC already has in *existing_file*,
    else ``player_id_for_mac(mac)`` (a client ``id`` is never trusted). For
    brand-new Bluetooth players when *incoming_delay_intent* is supplied, an
    omitted ``static_delay_ms`` enters ``auto_pending`` while an explicit value
    is recorded as ``manual``.

    Any other backend player (e.g. ``pulse_sink``) keeps a client ``id`` only
    when an existing player of that backend type owns it, else gets a new
    ``uuid4``; ``pulse_sink`` preserves stored ``backend.match`` while its sink
    is unchanged, else populates it from *sinks_now*.
    """
    from sendspin_bridge.config.players import (
        BLUETOOTH,
        LEGACY_DEVICE_STATE_KEYS,
        PULSE_SINK,
        normalize_mac,
        player_id_for_mac,
    )

    existing = _as_v6(existing_file) if existing_file else {}
    existing_players = [p for p in existing.get("players") or [] if isinstance(p, dict)]
    existing_by_id = {p["id"]: p for p in existing_players if isinstance(p.get("id"), str) and p["id"]}
    ids_by_mac = {
        mac: p["id"]
        for p in existing_by_id.values()
        if isinstance(stored_bt := p.get("backend"), dict)
        and stored_bt.get("type") == BLUETOOTH
        and (mac := normalize_mac(stored_bt.get("mac")))
    }
    players: list[dict[str, Any]] = []
    sinks_inventory = sinks_now or []
    for player in payload_players:
        if not isinstance(player, dict):
            continue
        built = copy.deepcopy(player)
        raw_backend = built.get("backend")
        backend = dict(raw_backend) if isinstance(raw_backend, dict) else {}
        if backend.get("type") == BLUETOOTH:
            mac = normalize_mac(backend.get("mac"))
            if not mac:
                continue
            built["id"] = ids_by_mac.get(mac) or player_id_for_mac(mac)
            built["name"] = str(built.get("name") or "").strip() or mac
            for state_key in LEGACY_DEVICE_STATE_KEYS:
                built.pop(state_key, None)
            backend["mac"] = mac
            backend["adapter"] = str(backend.get("adapter") or "").strip()
            built["backend"] = backend
            if incoming_delay_intent is not None and mac not in ids_by_mac:
                intent = incoming_delay_intent.get(mac, {})
                if not intent.get("has_source"):
                    if intent.get("has_delay"):
                        built["static_delay_source"] = "manual"
                    else:
                        built["static_delay_ms"] = 0
                        built["static_delay_source"] = "auto_pending"
            players.append(built)
            continue

        client_id = built.get("id")
        stored_by_client_id = existing_by_id.get(client_id) if isinstance(client_id, str) else None
        stored_by_client_backend = stored_by_client_id.get("backend") if stored_by_client_id else None
        keeps_id = isinstance(stored_by_client_backend, dict) and stored_by_client_backend.get("type") == backend.get(
            "type"
        )
        built["id"] = client_id if keeps_id else str(uuid.uuid4())
        stored = existing_by_id.get(built["id"]) or {}
        raw_stored_backend = stored.get("backend")
        stored_backend: dict[str, Any] = raw_stored_backend if isinstance(raw_stored_backend, dict) else {}
        backend.pop("match", None)
        if stored_backend.get("match") and stored_backend.get("sink") == backend.get("sink"):
            backend["match"] = copy.deepcopy(stored_backend["match"])
        elif backend.get("type") == PULSE_SINK and backend.get("sink"):
            present = next((s for s in sinks_inventory if s.name == backend["sink"]), None)
            backend["match"] = dict(present.identifiers) if present else {}
        built["backend"] = backend
        players.append(built)
    return players


def _kept_player_state(existing_file: dict, players: list[dict]) -> dict[str, Any]:
    """The stored ``PLAYER_STATE`` of the players still there (a client never supplies it)."""
    existing = _as_v6(existing_file) if existing_file else {}
    raw_state = existing.get("PLAYER_STATE")
    state: dict[str, Any] = raw_state if isinstance(raw_state, dict) else {}
    kept = {p.get("id") for p in players}
    return {pid: copy.deepcopy(entry) for pid, entry in state.items() if pid in kept and isinstance(entry, dict)}


def _kept_source_input_state(existing_file: dict) -> dict[str, Any]:
    """The stored per-input gain/mute (runtime state a client never supplies)."""
    raw = existing_file.get("SENDSPIN_SOURCE_INPUT_STATE") if isinstance(existing_file, dict) else None
    return copy.deepcopy(raw) if isinstance(raw, dict) else {}


def _without_private_player_keys(payload: dict) -> dict:
    """*payload* without ``PLAYER_STATE`` and without the read-only ``_`` keys of its players."""
    cleaned = {k: v for k, v in payload.items() if k != "PLAYER_STATE"}
    if isinstance(payload.get("players"), list):
        cleaned["players"] = [
            {k: copy.deepcopy(v) for k, v in player.items() if not str(k).startswith("_")}
            if isinstance(player, dict)
            else player
            for player in payload["players"]
        ]
    return cleaned


class PlayerPayloadError(UseCaseError):
    """A refused ``players`` payload, with the position of the offending player."""

    def __init__(self, index: int, status: int, code: str, detail: str) -> None:
        super().__init__(status, code, detail)
        self.player_index = index


def _check_payload_players(players: list, existing: dict) -> None:
    """The spec rules on a save's ``players``, checked before field validation.

    An existing player's backend type and Bluetooth MAC cannot change; two
    players cannot share a MAC or a sink; Bluetooth-only options on a
    ``pulse_sink`` player are refused with their own code. Raises
    :class:`PlayerPayloadError`.
    """
    from pydantic import ValidationError

    from sendspin_bridge.config.players import BLUETOOTH, PULSE_SINK, Player, normalize_mac

    existing_by_id = {
        p["id"]: p for p in existing.get("players") or [] if isinstance(p, dict) and isinstance(p.get("id"), str)
    }
    backends = [
        (index, player, player["backend"])
        for index, player in enumerate(players)
        if isinstance(player, dict) and isinstance(player.get("backend"), dict)
    ]

    seen_ids: set[str] = set()
    for index, player, _backend in backends:
        raw_id = player.get("id")
        if isinstance(raw_id, str) and raw_id:
            if raw_id in seen_ids:
                raise PlayerPayloadError(index, 422, "duplicate_player", f"Two players share the id {raw_id}")
            seen_ids.add(raw_id)

    for index, player, backend in backends:
        player_id = player.get("id")
        stored = existing_by_id.get(player_id) if isinstance(player_id, str) else None
        stored_backend = stored.get("backend") if isinstance(stored, dict) else None
        if not isinstance(stored_backend, dict):
            continue
        if backend.get("type") != stored_backend.get("type") or (
            stored_backend.get("type") == BLUETOOTH
            and normalize_mac(backend.get("mac")) != normalize_mac(stored_backend.get("mac"))
        ):
            raise PlayerPayloadError(
                index,
                422,
                "player_backend_immutable",
                f"Player {player_id} cannot change what it plays to; remove it and add a new player instead",
            )

    seen: set[tuple[str, str]] = set()
    for index, _player, backend in backends:
        if backend.get("type") == BLUETOOTH:
            key = (BLUETOOTH, normalize_mac(backend.get("mac")))
        elif backend.get("type") == PULSE_SINK:
            key = (PULSE_SINK, str(backend.get("sink") or "").strip())
        else:
            continue
        if not key[1]:
            continue
        if key in seen:
            raise PlayerPayloadError(index, 422, "duplicate_player", f"Two players use {key[1]}")
        seen.add(key)

    for index, player, backend in backends:
        if backend.get("type") != PULSE_SINK:
            continue
        try:
            Player.model_validate({**player, "id": player.get("id") or "new-player"})
        except ValidationError as exc:
            for error in exc.errors(include_url=False):
                # The model-level check is the one about backend-specific options.
                if not error["loc"] and error["type"] == "value_error":
                    reason = (error.get("ctx") or {}).get("error")
                    raise PlayerPayloadError(
                        index, 422, "option_not_supported_for_backend", str(reason) if reason else error["msg"]
                    ) from exc


def _error(message: str, status: int = 400, code: str = "invalid_config") -> UseCaseError:
    return UseCaseError(status, code, message)


def _validation_error(errors: list[dict[str, str]], warnings: list[dict[str, str]] | None = None) -> UseCaseError:
    """400 with every field error, and warnings alongside."""
    return UseCaseError(
        400,
        "invalid_config",
        errors[0]["message"] if errors else "Validation failed",
        errors=errors,
        extra={"warnings": warnings} if warnings else None,
    )


def get_config() -> dict:
    """The config for the settings screen: secrets removed, effective ports and live device facts added."""
    config = load_config()
    from sendspin_bridge.config.player_revisions import players_revision

    config["_players_revision"] = players_revision(config)
    config.pop("PLAYER_STATE", None)
    config.pop("SENDSPIN_SOURCE_INPUT_STATE", None)
    runtime = _detect_runtime()

    # Never expose secrets to the browser — but indicate whether password is set
    has_password = bool(config.get("AUTH_PASSWORD_HASH"))
    config.pop("AUTH_PASSWORD_HASH", None)
    config.pop("SECRET_KEY", None)
    config.pop("MA_ACCESS_TOKEN", None)
    config.pop("MA_REFRESH_TOKEN", None)
    config.pop("MA_TOKEN_INSTANCE_HOSTNAME", None)
    config.pop("MA_TOKEN_LABEL", None)
    config["MA_API_TOKEN"] = "***REDACTED***" if config.get("MA_API_TOKEN") else ""
    # HA_INTEGRATION carries an MQTT password — surface its presence
    # without leaking the value.  Mirrors the MA_API_TOKEN pattern.
    ha_integration = config.get("HA_INTEGRATION")
    if isinstance(ha_integration, dict):
        cloned = {k: (dict(v) if isinstance(v, dict) else v) for k, v in ha_integration.items()}
        mqtt = cloned.get("mqtt")
        if isinstance(mqtt, dict):
            mqtt["password"] = "***REDACTED***" if mqtt.get("password") else ""
        config["HA_INTEGRATION"] = cloned
    # AUTH_TOKENS is sensitive — never include in GET response (the
    # /api/auth/tokens endpoint returns the public form separately).
    config.pop("AUTH_TOKENS", None)
    config["_password_set"] = has_password
    if runtime == "ha_addon":
        config["WEB_HOST"] = None
        config["WEB_PORT"] = None
        config["_effective_web_port"] = resolve_web_port()
        config["_delivery_channel"] = detect_ha_addon_channel()
    config["_effective_base_listen_port"] = resolve_base_listen_port()
    config["_compatibility_capabilities"] = get_compatibility_capabilities()

    # The running client's port and host, reported read-only: writing them
    # into the speaker made an unchanged save restart every speaker.
    config["players"] = _with_effective_listen_values(config.get("players"))

    return config


def _with_effective_listen_values(players: object) -> list:
    """*players* with ``_effective_listen_port``/``_host`` on each Bluetooth player whose client runs."""
    from sendspin_bridge.config.players import BLUETOOTH, normalize_mac

    if not isinstance(players, list):
        return []
    registry = get_device_registry_snapshot()
    by_mac = {normalize_mac(mac): client for mac, client in registry.client_map_by_mac().items()}
    by_name = registry.client_map_by_player_name()
    enriched: list = []
    for player in players:
        backend = player.get("backend") if isinstance(player, dict) else None
        if not isinstance(backend, dict) or backend.get("type") != BLUETOOTH:
            enriched.append(player)
            continue
        client = by_mac.get(normalize_mac(backend.get("mac"))) or by_name.get(str(player.get("name") or ""))
        if client is None:
            enriched.append(player)
            continue
        player = dict(player)
        player["_effective_listen_port"] = getattr(client, "listen_port", None)
        player["_effective_listen_host"] = getattr(client, "listen_host", None) or build_device_snapshot(
            client
        ).extra.get("ip_address")
        enriched.append(player)
    return enriched


def _normalize_device_mac(raw_mac) -> str:
    """Return a canonical MAC string for config payload validation."""
    return str(raw_mac or "").strip().upper()


def _normalize_device_adapter(raw_adapter) -> str:
    """Return a canonical adapter identity for config comparisons.

    Empty, missing, or explicit ``default`` adapter values are equivalent.
    """
    adapter = str(raw_adapter or "").strip()
    if not adapter or adapter.lower() == "default":
        return ""
    return adapter.upper() if ":" in adapter else adapter.lower()


def _normalize_ha_adapter_area_map(raw_mapping) -> dict[str, dict[str, str]]:
    if raw_mapping in (None, ""):
        return {}
    if not isinstance(raw_mapping, dict):
        raise ValueError("HA_ADAPTER_AREA_MAP must be an object")

    normalized: dict[str, dict[str, str]] = {}
    for raw_mac, raw_entry in raw_mapping.items():
        mac = _normalize_device_mac(raw_mac)
        if not mac or not _MAC_RE.match(mac):
            raise ValueError(f"Invalid adapter MAC address in HA_ADAPTER_AREA_MAP: {raw_mac}")
        if not isinstance(raw_entry, dict):
            raise ValueError(f"Invalid HA_ADAPTER_AREA_MAP entry for {mac}")
        area_id = str(raw_entry.get("area_id") or "").strip()
        area_name = str(raw_entry.get("area_name") or "").strip()
        if not area_id:
            raise ValueError(f"HA_ADAPTER_AREA_MAP entry for {mac} must include area_id")
        normalized[mac] = {"area_id": area_id}
        if area_name:
            normalized[mac]["area_name"] = area_name
    return normalized


def _load_existing_config_for_validation() -> dict:
    """Read the current config file for compare-against-existing warnings."""
    try:
        data = ConfigStore(CONFIG_FILE).read_stored()
    except Exception as exc:
        logger.debug("Could not read existing config for validation warnings: %s", exc)
        return {}
    return _as_v6(data) if isinstance(data, dict) else {}


def _append_ma_duplicate_device_warnings(
    config: dict, warnings: list[dict[str, str]], *, existing_config: dict | None = None
) -> list[dict[str, str]]:
    """Warn when newly added Bluetooth players already appear in MA under the same player_id."""
    ma_url = str(config.get("MA_API_URL") or "").strip()
    ma_token = str(config.get("MA_API_TOKEN") or "").strip()
    if not ma_url or not ma_token:
        return warnings

    from sendspin_bridge.config.players import BLUETOOTH, device_entries, normalize_mac

    existing = existing_config if isinstance(existing_config, dict) else _load_existing_config_for_validation()
    existing_macs = {entry["mac"] for entry in device_entries(_as_v6(existing))}
    candidates = [
        (index, normalize_mac(player["backend"].get("mac")))
        for index, player in enumerate(config.get("players") or [])
        if isinstance(player, dict)
        and isinstance(player.get("backend"), dict)
        and player["backend"].get("type") == BLUETOOTH
    ]
    if not any(mac and mac not in existing_macs for _, mac in candidates):
        return warnings

    try:
        players = fetch_all_players_snapshot(ma_url, ma_token)
    except Exception as exc:
        logger.debug("Skipping MA duplicate-device warnings: %s", exc)
        return warnings

    players_by_id = {
        str(player.get("player_id") or "").strip(): str(player.get("display_name") or player.get("name") or "").strip()
        for player in players
        if isinstance(player, dict)
    }
    for index, mac in candidates:
        if not mac or mac in existing_macs:
            continue
        player_id = _player_id_from_mac(mac)
        existing_name = players_by_id.get(player_id)
        if not existing_name:
            continue
        warnings.append(
            {
                "field": f"players[{index}].backend.mac",
                "message": (
                    f"This device already appears in Music Assistant as '{existing_name}' and may belong "
                    "to another bridge. Disconnect or remove it there first to avoid conflicts."
                ),
            }
        )
    return warnings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@functools.lru_cache(maxsize=1)
def _detect_runtime() -> str:
    """Detect whether running under systemd, HA addon, or Docker. Result is cached."""
    if os.path.exists("/etc/systemd/system/sendspin-client.service") or os.path.exists(
        "/run/systemd/system/sendspin-client.service"
    ):
        return "systemd"
    elif os.path.exists("/data/options.json"):
        return "ha_addon"
    else:
        return "docker"


def _sync_ha_options(config: dict) -> None:
    """Push current config to HA Supervisor options (no-op outside HA addon)."""
    if _detect_runtime() != "ha_addon":
        return
    try:
        import urllib.request as _ur

        token = os.environ.get("SUPERVISOR_TOKEN", "")
        if not token:
            return
        sup_adapters = [
            dict(
                {"id": a["id"], "mac": a.get("mac", "")},
                **({"name": a["name"]} if a.get("name") else {}),
            )
            for a in config.get("BLUETOOTH_ADAPTERS", [])
            if a.get("id")
        ]
        options = {
            "sendspin_server": config.get("SENDSPIN_SERVER", "auto"),
            "sendspin_port": int(config.get("SENDSPIN_PORT") or 8927),
            "bridge_name": config.get("BRIDGE_NAME", ""),
            "tz": config.get("TZ", ""),
            "ha_area_name_assist_enabled": bool(config.get("HA_AREA_NAME_ASSIST_ENABLED", True)),
            "bt_max_reconnect_fails": int(config.get("BT_MAX_RECONNECT_FAILS") or 0),
            "auth_enabled": bool(config.get("AUTH_ENABLED", False)),
            "bluetooth_adapters": sup_adapters,
        }
        if config.get("BASE_LISTEN_PORT") is not None:
            options["base_listen_port"] = int(config["BASE_LISTEN_PORT"])

        # Mirror the HA_INTEGRATION block back to Supervisor in the flat
        # shape the addon options schema expects (translate_ha_config does
        # the inverse on addon startup).  Without this the HAOS
        # Configuration tab keeps showing stale values after operators
        # change them in the bridge web UI, and the next addon restart
        # writes those stale values back over the live config.
        ha_integration = config.get("HA_INTEGRATION") or {}
        if isinstance(ha_integration, dict):
            raw_mqtt = ha_integration.get("mqtt")
            mqtt_block: dict = raw_mqtt if isinstance(raw_mqtt, dict) else {}
            raw_rest = ha_integration.get("rest")
            rest_block: dict = raw_rest if isinstance(raw_rest, dict) else {}
            options["ha_integration"] = {
                "enabled": bool(ha_integration.get("enabled", False)),
                "mode": str(ha_integration.get("mode") or "off"),
                "mqtt_broker": str(mqtt_block.get("broker") or "auto"),
                "mqtt_port": int(mqtt_block.get("port") or 1883),
                "mqtt_username": str(mqtt_block.get("username") or ""),
                "mqtt_password": str(mqtt_block.get("password") or ""),
                "mqtt_discovery_prefix": str(mqtt_block.get("discovery_prefix") or "homeassistant"),
                "mqtt_tls": bool(mqtt_block.get("tls", False)),
                "advertise_mdns": bool(rest_block.get("advertise_mdns", True)),
                "supervisor_pair": bool(rest_block.get("supervisor_pair", True)),
            }

        sup_opts = {"options": options}
        body = json.dumps(sup_opts).encode()
        req = _ur.Request(
            "http://supervisor/addons/self/options",
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        _ur.urlopen(req, timeout=10)
    except Exception as e:
        logger.warning("Failed to sync Supervisor options: %s", e)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


def export_config() -> tuple[str, str]:
    """A share-safe export (tokens and secrets removed) and its file name."""
    if not CONFIG_FILE.exists():
        raise _error("No config file found", 404, "not_found")
    try:
        loaded = ConfigStore(CONFIG_FILE).read_stored()
    except (OSError, ValueError) as exc:
        logger.exception("Could not read config for download")
        raise _error("Could not read config file", 500, "config_unreadable") from exc
    # The v6 file as it is, without the volatile per-player and per-input state.
    config = _as_v6(loaded) if isinstance(loaded, dict) else {}
    config.pop("PLAYER_STATE", None)
    config.pop("SENDSPIN_SOURCE_INPUT_STATE", None)
    raw = json.dumps(_sanitize_download_config(config), indent=2)
    bridge_name = config.get("BRIDGE_NAME", "").strip() or "Bridge"
    bridge_name = re.sub(r"[^A-Za-z0-9._-]+", "_", bridge_name).strip("._") or "Bridge"
    ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
    return raw, f"{bridge_name}_SBB_Config_{ts}.json"


_PRESERVED_KEYS = tuple(sorted(SENSITIVE_CONFIG_KEYS | {"MA_TOKEN_INSTANCE_HOSTNAME", "MA_TOKEN_LABEL"}))


MAX_CONFIG_UPLOAD_BYTES = 1_000_000


def _require_password_for_auth(config: dict) -> None:
    """Turning authentication on without a password would lock everyone out
    (in the HA add-on Home Assistant signs people in instead)."""
    if not config.get("AUTH_ENABLED") or os.environ.get("SUPERVISOR_TOKEN"):
        return
    try:
        stored = ConfigStore(CONFIG_FILE).read_stored() or {}
    except (OSError, ValueError):
        stored = {}
    if not (isinstance(stored, dict) and stored.get("AUTH_PASSWORD_HASH")):
        raise _error("Set a password before enabling authentication")


def import_config(raw: bytes) -> dict:
    """Replace the configuration with an uploaded file; secrets stay as stored.

    Returns validation warnings, if any.
    """
    if len(raw) > MAX_CONFIG_UPLOAD_BYTES:
        raise _error("Config file too large (max 1 MB)", 413, "payload_too_large")
    try:
        uploaded = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise _error(f"Invalid JSON: {exc}") from exc
    if not isinstance(uploaded, dict):
        raise _error("Config must be a JSON object")
    # A v5 file (BLUETOOTH_DEVICES) or a v6 one (an export); validation
    # brings both to v6. The per-player state is the bridge's, never the file's.
    is_v6_upload = isinstance(uploaded.get("players"), list)
    uploaded.pop("_players_revision", None)  # read-only GET metadata, not part of a backup
    uploaded.pop("PLAYER_STATE", None)
    uploaded.pop("SENDSPIN_SOURCE_INPUT_STATE", None)
    validation = validate_uploaded_config(uploaded, default_base_listen_port=resolve_base_listen_port())
    warnings = [{"field": issue.field, "message": issue.message} for issue in validation.warnings]
    if not validation.is_valid:
        errors = [{"field": issue.field, "message": issue.message} for issue in validation.errors]
        raise _validation_error(errors, warnings)
    uploaded = validation.normalized_config
    uploaded.pop("PLAYER_STATE", None)
    uploaded.pop("SENDSPIN_SOURCE_INPUT_STATE", None)
    warnings = _append_ma_duplicate_device_warnings(uploaded, warnings)
    _require_password_for_auth(uploaded)
    uploaded_players = [p for p in uploaded.get("players") or [] if isinstance(p, dict)]
    if not is_v6_upload:
        # A v5 speaker keeps the id its MAC already has here, not the converted one.
        uploaded_players = [{k: v for k, v in p.items() if k != "id"} for p in uploaded_players]

    # The sensitive keys belong to the stored file, not the upload. The store
    # refuses rather than writes when the existing file cannot be read.
    store = ConfigStore(CONFIG_FILE)
    sinks_now = _read_sinks_for(uploaded_players)
    try:
        with config_lock:
            stored = store.read_stored() or {}
            players = _resolve_players_for_save(uploaded_players, stored, sinks_now)
            from sendspin_bridge.services.audio.speaker_timing import refuse_config_timing_changes

            timing_owners = refuse_config_timing_changes(_as_v6(stored).get("players") or [], players)
            new_config = {**uploaded, "players": players, "PLAYER_STATE": _kept_player_state(stored, players)}
            new_config["SENDSPIN_SOURCE_INPUT_STATE"] = _kept_source_input_state(stored)
            store.replace(new_config, preserve=(), owned=_PRESERVED_KEYS)
            for owner in timing_owners:
                owner.invalidate_pending_writes()
    except ValueError as exc:
        logger.error("Refusing to save uploaded config: %s is unreadable (%s)", CONFIG_FILE, exc)
        raise _error(
            "The existing configuration is corrupted; refusing to overwrite it", 500, "config_corrupted"
        ) from exc
    except OSError as exc:
        raise config_write_error(exc, context="Cannot save uploaded config") from exc
    return {"warnings": warnings}


def sendspin_test(server: str | None = None, port: int | str | None = None) -> dict:
    """Probe the Sendspin endpoint (given values, or the saved ones) before saving them (#291)."""
    from sendspin_bridge.services.diagnostics.operator_check_runner import run_safe_check

    if server is None and port is None:
        cfg = load_config()
        probe_cfg = {"SENDSPIN_SERVER": cfg.get("SENDSPIN_SERVER"), "SENDSPIN_PORT": cfg.get("SENDSPIN_PORT")}
    else:
        probe_cfg = {"SENDSPIN_SERVER": server, "SENDSPIN_PORT": port}
    result = run_safe_check("sendspin_connection", config=probe_cfg)
    if result.get("reason_code") == "config_invalid":
        raise UseCaseError(
            400, "config_invalid", result.get("summary") or "Invalid Sendspin server settings", extra={"check": result}
        )
    return result


def validate_config(config: dict) -> dict:
    """Validate without saving: errors, warnings and the normalized config (v6, no ``PLAYER_STATE``)."""
    validation = validate_uploaded_config(
        _without_private_player_keys(config), default_base_listen_port=resolve_base_listen_port()
    )
    normalized = validation.normalized_config
    normalized.pop("PLAYER_STATE", None)
    normalized.pop("SENDSPIN_SOURCE_INPUT_STATE", None)
    errors = [{"field": issue.field, "message": issue.message} for issue in validation.errors]
    warnings = [{"field": issue.field, "message": issue.message} for issue in validation.warnings]
    payload_players = config.get("players")
    if isinstance(payload_players, list):
        try:
            _check_payload_players(payload_players, _load_existing_config_for_validation())
        except PlayerPayloadError as exc:
            errors.append({"field": f"players[{exc.player_index}]", "message": f"{exc.code}: {exc.detail}"})
    if validation.is_valid and not errors:
        warnings = _append_ma_duplicate_device_warnings(normalized, warnings)
    return {
        "valid": validation.is_valid and not errors,
        "errors": errors,
        "warnings": warnings,
        "normalized_config": normalized,
    }


def save_config(config: dict, *, expected_revision: str | None = None) -> dict:
    """Validate, persist and apply a config — hot where possible, restarts listed where not.

    Returns ``{"warnings": [...], "reconfig": {...}}``.
    """
    if not isinstance(config, dict):
        raise _error("Invalid JSON body")

    from sendspin_bridge.config.migration import LEGACY_V5_KEYS
    from sendspin_bridge.config.player_revisions import keep_player_timing, players_revision
    from sendspin_bridge.config.players import BLUETOOTH, normalize_mac

    config = dict(config)
    supplied_players = "players" in config
    body_revision = config.pop("_players_revision", None)
    revision = expected_revision if expected_revision is not None else body_revision
    if revision is not None and (not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{64}", revision)):
        raise _error("Invalid player configuration revision", 400, "invalid_revision")
    config = _without_private_player_keys(config)
    if "players" not in config:
        if any(key in config for key in LEGACY_V5_KEYS):
            # A page loaded before the upgrade: never read its list as "no speakers".
            raise _error("This bridge expects `players` (config schema 6); reload the page")
        # A partial save that does not mention the players leaves them as they are.
        config["players"] = copy.deepcopy(_load_existing_config_for_validation().get("players") or [])
    else:
        for key in LEGACY_V5_KEYS:
            config.pop(key, None)
    payload_players = config["players"]
    if isinstance(payload_players, list):
        _check_payload_players(payload_players, _load_existing_config_for_validation())

    # Preserve the caller's delay intent across schema normalization.  The
    # migration layer labels an explicit source-less static_delay_ms as
    # ``legacy``; for a newly registered speaker we need to distinguish that
    # explicit value from a speaker which omitted delay altogether.
    incoming_delay_intent = {
        normalize_mac(player["backend"].get("mac")): {
            "has_delay": "static_delay_ms" in player,
            "has_source": bool(player.get("static_delay_source")),
        }
        for player in (payload_players if isinstance(payload_players, list) else [])
        if isinstance(player, dict)
        and isinstance(player.get("backend"), dict)
        and player["backend"].get("type") == BLUETOOTH
        and normalize_mac(player["backend"].get("mac"))
    }

    # The settings form submits a partial config that never includes
    # CONFIG_SCHEMA_VERSION.  Carry the on-disk schema version into the payload
    # so the one-shot schema migrations (e.g. the BT_MAX_RECONNECT_FAILS 0 → 5
    # default flip) don't re-fire on every save and silently overwrite the
    # operator's choice (#332).
    if "CONFIG_SCHEMA_VERSION" not in config and CONFIG_FILE.exists():
        try:
            existing_stored = ConfigStore(CONFIG_FILE).read_stored()
            existing_schema = existing_stored.get("CONFIG_SCHEMA_VERSION") if existing_stored else None
            if existing_schema is not None:
                config["CONFIG_SCHEMA_VERSION"] = existing_schema
        except (OSError, ValueError):
            pass

    validation = validate_uploaded_config(config, default_base_listen_port=resolve_base_listen_port())
    warnings = [{"field": issue.field, "message": issue.message} for issue in validation.warnings]
    if not validation.is_valid:
        errors = [{"field": issue.field, "message": issue.message} for issue in validation.errors]
        raise _validation_error(errors, warnings)
    normalized = validation.normalized_config
    normalized.pop("PLAYER_STATE", None)
    normalized.pop("SENDSPIN_SOURCE_INPUT_STATE", None)
    warnings = _append_ma_duplicate_device_warnings(normalized, warnings)
    payload_players = [p for p in normalized.get("players") or [] if isinstance(p, dict)]
    config = {k: copy.deepcopy(v) for k, v in normalized.items() if k in _ALLOWED_POST_CONFIG_KEYS}

    if _detect_runtime() == "ha_addon":
        config["WEB_HOST"] = None
        config["WEB_PORT"] = None
        config["UPDATE_CHANNEL"] = get_self_delivery_channel()
    else:
        config["UPDATE_CHANNEL"] = normalize_update_channel(config.get("UPDATE_CHANNEL", DEFAULT_UPDATE_CHANNEL))

    try:
        config["HA_ADAPTER_AREA_MAP"] = _normalize_ha_adapter_area_map(config.get("HA_ADAPTER_AREA_MAP", {}))
    except ValueError as exc:
        raise _error(str(exc))

    # HA_INTEGRATION broker URL normalisation runs pre-lock because it has no
    # dependency on the existing config — operators paste broker URLs like
    # ``mqtt://host:1883`` / ``mqtts://broker.example.com`` and we strip the
    # scheme + promote port/TLS hints to dedicated fields.  Password merge
    # (which DOES depend on the existing on-disk value) is deferred until
    # after we read ``existing`` under ``config_lock``.
    incoming_ha = config.get("HA_INTEGRATION")
    if isinstance(incoming_ha, dict):
        incoming_mqtt = incoming_ha.get("mqtt")
        if isinstance(incoming_mqtt, dict):
            from sendspin_bridge.services.ha.ha_addon import normalise_broker_host

            broker_raw = incoming_mqtt.get("broker")
            if isinstance(broker_raw, str) and broker_raw.strip():
                normalised = normalise_broker_host(broker_raw)
                if normalised["host"]:
                    incoming_mqtt["broker"] = normalised["host"]
                if normalised["port"] is not None:
                    incoming_mqtt["port"] = normalised["port"]
                if normalised["tls"] is not None:
                    incoming_mqtt["tls"] = normalised["tls"]

    raw_web_host = config.get("WEB_HOST")
    if raw_web_host is None or (isinstance(raw_web_host, str) and not raw_web_host.strip()):
        config["WEB_HOST"] = None
    elif isinstance(raw_web_host, str) and is_valid_web_host(raw_web_host):
        config["WEB_HOST"] = raw_web_host.strip()
    else:
        raise _error("WEB_HOST must be a valid IP address or 'localhost'")

    # Require password when enabling auth (except HA addon — uses HA login)
    _require_password_for_auth(config)

    store = ConfigStore(CONFIG_FILE)
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    sinks_now = _read_sinks_for(payload_players)
    with config_lock:
        existing: dict = {}
        existing_file: dict = {}
        if CONFIG_FILE.exists():
            # Preserve credentials/tokens across settings saves; refuse with 500
            # (after backing up) if the existing config cannot be read.
            try:
                loaded = store.read_stored(backup_corrupt=True)
            except OSError as exc:
                logger.error("Refusing to save config: %s is unreadable (%s)", CONFIG_FILE, exc)
                raise _error(
                    "Cannot read the existing configuration; refusing to overwrite it", 500, "config_unreadable"
                ) from exc
            except ValueError as exc:
                logger.error("Refusing to save config: %s is corrupted (%s)", CONFIG_FILE, exc)
                raise _error(
                    "The existing configuration is corrupted; refusing to overwrite it", 500, "config_corrupted"
                ) from exc
            existing_file = loaded or {}
            existing = _as_v6(existing_file) if existing_file else {}

            # Preserve runtime-tracked keys when omitted by the form. The
            # per-player state comes across in ``_kept_player_state``.
            for key in ("HA_ADAPTER_AREA_MAP",):
                if key in existing and key not in config:
                    config[key] = existing[key]
            # Server-owned secret keys must never be overwritten via config save
            for key in (
                "AUTH_PASSWORD_HASH",
                "SECRET_KEY",
                "MA_AUTH_PROVIDER",
                "MA_TOKEN_INSTANCE_HOSTNAME",
                "MA_TOKEN_LABEL",
                "MA_ACCESS_TOKEN",
                "MA_REFRESH_TOKEN",
                "AUTH_TOKENS",
            ):
                config.pop(key, None)
                if key in existing:
                    config[key] = existing[key]
            # MA_API_TOKEN is redacted to "***REDACTED***" on GET; preserve the
            # stored token when the sentinel is sent back, allow empty string to clear.
            if config.get("MA_API_TOKEN") == "***REDACTED***":
                config["MA_API_TOKEN"] = existing.get("MA_API_TOKEN", "")
            # Preserve MA_USERNAME if not submitted
            if not config.get("MA_USERNAME") and existing.get("MA_USERNAME"):
                config["MA_USERNAME"] = existing["MA_USERNAME"]

        effective_before = store.load() if existing else {}
        if supplied_players and revision is not None and revision != players_revision(effective_before):
            raise _error("Player settings changed; reload the configuration before saving", 412, "config_conflict")
        stored_players = [p for p in existing.get("players") or [] if isinstance(p, dict)]
        if not supplied_players:
            # Validation copied the players before this lock. They may have changed since then;
            # a Settings-only save must not roll them back or orphan a newly added player.
            payload_players = copy.deepcopy(stored_players)

        # HA_INTEGRATION password round-trip semantics — under the lock.
        incoming_ha_locked = config.get("HA_INTEGRATION")
        if isinstance(incoming_ha_locked, dict):
            incoming_mqtt_locked = incoming_ha_locked.get("mqtt")
            if isinstance(incoming_mqtt_locked, dict):
                existing_ha = existing.get("HA_INTEGRATION") or {}
                stored_mqtt = existing_ha.get("mqtt")
                existing_mqtt: dict = stored_mqtt if isinstance(stored_mqtt, dict) else {}
                pw = incoming_mqtt_locked.get("password")
                if pw == "***REDACTED***" or pw is None:
                    incoming_mqtt_locked["password"] = existing_mqtt.get("password", "")
                elif isinstance(pw, str) and pw.strip() == "" and pw != "":
                    # Whitespace-only — treat as untouched / unset, not clear.
                    incoming_mqtt_locked["password"] = existing_mqtt.get("password", "")

        # Normalize MA_API_URL: add http:// scheme if missing
        ma_url = str(config.get("MA_API_URL") or "").strip()
        if ma_url and "://" not in ma_url:
            config["MA_API_URL"] = f"http://{ma_url}"

        players = (
            _resolve_players_for_save(
                payload_players, existing_file, sinks_now, incoming_delay_intent=incoming_delay_intent
            )
            if supplied_players
            else copy.deepcopy(stored_players)
        )
        if supplied_players and revision is None:
            keep_player_timing(players, stored_players)

        client_adapter = {
            mac: getattr(getattr(client, "bt_manager", None), "_adapter_select", "")
            for mac, client in get_device_registry_snapshot().client_map_by_mac().items()
        }

        # Which speakers this save orphans. The unpairing waits until the
        # new config is on disk so a failed write doesn't leave orphaned BT state.
        old_bt_adapters = _bt_adapters_by_mac(stored_players)
        new_bt_adapters = _bt_adapters_by_mac(players)
        macs_to_unpair: list[tuple[str, str]] = []
        for mac, old_adapter in old_bt_adapters.items():
            new_adapter = new_bt_adapters.get(mac)
            deleted = new_adapter is None
            adapter_changed = new_adapter is not None and _normalize_device_adapter(
                new_adapter
            ) != _normalize_device_adapter(old_adapter)
            if deleted or adapter_changed:
                macs_to_unpair.append((mac, client_adapter.get(mac) or ""))

        from sendspin_bridge.services.audio.speaker_timing import refuse_config_timing_changes

        timing_owners = refuse_config_timing_changes(stored_players, players)
        new_file = dict(config)
        new_file["players"] = players
        new_file["PLAYER_STATE"] = _kept_player_state(existing_file, players)
        new_file["SENDSPIN_SOURCE_INPUT_STATE"] = _kept_source_input_state(existing_file)

        try:
            store.write(new_file)
            for owner in timing_owners:
                owner.invalidate_pending_writes()
        except OSError as exc:
            raise config_write_error(exc, context="Cannot save bridge config") from exc

        # Compute reconfig actions from the on-disk "before" snapshot to the
        # just-persisted "after" snapshot while the lock is still held.
        saved_after = store.load()
        reconfig_actions = diff_configs(effective_before or existing, saved_after)
        before = effective_before or existing or {}
        if any(
            str(before.get(key) or "").strip().rstrip("/") != str(saved_after.get(key) or "").strip().rstrip("/")
            for key in ("MA_ADDON_SLUG", "MA_API_URL")
        ):
            # Which Music Assistant add-on is trusted depends on both.
            reset_ma_addon_cache()

        # The save stands; now let the orphaned speakers go.
        for mac, adapter_mac in macs_to_unpair:
            _bt_remove_device(mac, adapter_mac)

    reconfig_summary_dict = _apply_post_save_side_effects(config, reconfig_actions)
    return {"warnings": warnings, "reconfig": reconfig_summary_dict}


def _apply_post_save_side_effects(config_for_ha: dict[str, Any], reconfig_actions: list[Any]) -> dict[str, object]:
    """Refresh runtime caches, mirror HA options, and apply online reconfig actions."""
    refresh_adapter_name_cache()
    invalidate_preflight_probe()
    _sync_ha_options(config_for_ha)
    if not reconfig_actions:
        return {}
    orchestrator = ReconfigOrchestrator(
        get_main_loop(),
        get_device_registry_snapshot(),
        activation_context=get_activation_context(),
    )
    return orchestrator.apply(reconfig_actions).to_dict()


def _find_target_player_index(stored_players: list[dict[str, Any]], device_id: str) -> tuple[int, Any]:
    """Return ``(index_in_players, running_client_or_none)`` or raise 404."""
    from sendspin_bridge.config.players import BLUETOOTH, normalize_mac

    client = None
    registry = get_device_registry_snapshot()
    for active in registry.active_clients:
        if getattr(active, "device_id", None) == device_id or getattr(active, "config_id", None) == device_id:
            client = active
            break
    if client is None:
        by_name = registry.client_map_by_player_name()
        client = by_name.get(device_id)

    wanted_ids = [
        candidate
        for candidate in (getattr(client, "config_id", None), device_id)
        if isinstance(candidate, str) and candidate
    ]
    for wanted in wanted_ids:
        for index, player in enumerate(stored_players):
            if player.get("id") == wanted:
                return index, client

    client_mac = normalize_mac(getattr(getattr(client, "bt_manager", None), "mac_address", None))
    if client_mac:
        for index, player in enumerate(stored_players):
            backend = player.get("backend")
            if isinstance(backend, dict) and backend.get("type") == BLUETOOTH:
                if normalize_mac(backend.get("mac")) == client_mac:
                    return index, client

    raise UseCaseError(404, "unknown_device", f"Unknown device: {device_id}")


def patch_player_settings(device_id: str, settings: dict[str, Any]) -> dict[str, Any]:
    """Patch only the supplied fields on one player entry without overwriting sibling players or state."""
    from sendspin_bridge.application import status
    from sendspin_bridge.config.players import BLUETOOTH, PULSE_SINK, find_player_by_id, normalize_mac
    from sendspin_bridge.services.audio.speaker_timing import refuse_config_timing_changes
    from sendspin_bridge.services.infrastructure.config_validation import (
        ConfigValidationResult,
        _prepare_and_validate_player,
        _validate_effective_listen_ports,
    )

    if not isinstance(settings, dict) or not settings:
        raise UseCaseError(422, "invalid_config", "At least one player setting must be supplied")

    backend_patch_in = settings.get("backend")
    sinks_now = (
        _read_sinks_for([{"backend": {"type": PULSE_SINK, "sink": backend_patch_in.get("sink")}}])
        if isinstance(backend_patch_in, dict) and backend_patch_in.get("sink")
        else []
    )

    store = ConfigStore(CONFIG_FILE)
    with config_lock:
        if not CONFIG_FILE.exists():
            raise UseCaseError(404, "unknown_device", f"Unknown device: {device_id}")
        try:
            loaded = store.read_stored(backup_corrupt=True)
        except OSError as exc:
            logger.error("Refusing to patch player: %s is unreadable (%s)", CONFIG_FILE, exc)
            raise _error(
                "Cannot read the existing configuration; refusing to overwrite it", 500, "config_unreadable"
            ) from exc
        except ValueError as exc:
            logger.error("Refusing to patch player: %s is corrupted (%s)", CONFIG_FILE, exc)
            raise _error(
                "The existing configuration is corrupted; refusing to overwrite it", 500, "config_corrupted"
            ) from exc

        existing_file = loaded or {}
        existing = _as_v6(existing_file)
        effective_before = store.load()
        stored_players = [p for p in existing.get("players") or [] if isinstance(p, dict)]
        target_idx, client = _find_target_player_index(stored_players, device_id)

        before_player = copy.deepcopy(stored_players[target_idx])
        updated_player = copy.deepcopy(before_player)
        raw_before_backend = before_player.get("backend")
        before_backend: dict[str, Any] = raw_before_backend if isinstance(raw_before_backend, dict) else {}
        player_id = str(before_player.get("id") or "")
        btype = before_backend.get("type")

        unpair_info: tuple[str, str] | None = None
        for key, value in settings.items():
            if key == "id":
                raise UseCaseError(422, "invalid_config", "Player id cannot be modified")
            if key == "backend":
                if not isinstance(value, dict):
                    raise UseCaseError(422, "player_backend_immutable", "backend must be an object")
                if "type" in value and value["type"] != btype:
                    raise UseCaseError(422, "player_backend_immutable", "Player backend type cannot be changed")
                if "mac" in value and (
                    btype != BLUETOOTH or normalize_mac(value["mac"]) != normalize_mac(before_backend.get("mac"))
                ):
                    raise UseCaseError(422, "player_backend_immutable", "Bluetooth MAC address cannot be changed")
                cur_backend = dict(before_backend)
                if "adapter" in value:
                    if btype != BLUETOOTH:
                        raise UseCaseError(
                            422,
                            "option_not_supported_for_backend",
                            "backend.adapter is only valid for bluetooth_a2dp players",
                        )
                    new_adapter = str(value["adapter"] or "").strip()
                    old_adapter = str(before_backend.get("adapter") or "")
                    cur_backend["adapter"] = new_adapter
                    mac = normalize_mac(before_backend.get("mac"))
                    if mac and _normalize_device_adapter(new_adapter) != _normalize_device_adapter(old_adapter):
                        client_adapter = getattr(getattr(client, "bt_manager", None), "_adapter_select", "") or ""
                        unpair_info = (mac, client_adapter)
                if "sink" in value:
                    if btype != PULSE_SINK:
                        raise UseCaseError(
                            422,
                            "option_not_supported_for_backend",
                            "backend.sink is only valid for pulse_sink players",
                        )
                    raw_sink = value["sink"]
                    if raw_sink is None or (isinstance(raw_sink, str) and not raw_sink.strip()):
                        raise UseCaseError(422, "invalid_config", "backend.sink cannot be empty")
                    new_sink = str(raw_sink).strip()
                    if new_sink != before_backend.get("sink"):
                        cur_backend["sink"] = new_sink
                        present = next((s for s in sinks_now if s.name == new_sink), None)
                        cur_backend["match"] = dict(present.identifiers) if present else {}
                updated_player["backend"] = cur_backend
                continue

            if value is None:
                if key == "enabled":
                    raise UseCaseError(422, "invalid_config", "enabled cannot be null")
                if key == "name":
                    updated_player["name"] = ""
                else:
                    updated_player.pop(key, None)
            else:
                updated_player[key] = copy.deepcopy(value)

        if "static_delay_ms" in settings and "static_delay_source" not in settings:
            if settings["static_delay_ms"] is None:
                updated_player.pop("static_delay_source", None)
            else:
                updated_player["static_delay_source"] = "manual"

        candidate_players = copy.deepcopy(stored_players)
        candidate_players[target_idx] = updated_player
        _check_payload_players(candidate_players, existing)

        other_macs = {
            mac
            for idx, p in enumerate(candidate_players)
            if idx != target_idx
            and isinstance(b := p.get("backend"), dict)
            and b.get("type") == BLUETOOTH
            and (mac := normalize_mac(b.get("mac")))
        }
        validation_result = ConfigValidationResult(normalized_config={**effective_before, "players": candidate_players})
        _prepare_and_validate_player(
            updated_player,
            validation_result,
            f"players[{target_idx}]",
            other_macs,
            set(),
        )
        _validate_effective_listen_ports(
            validation_result.normalized_config,
            validation_result,
            default_base_listen_port=resolve_base_listen_port(),
        )
        if not validation_result.is_valid:
            errors = [{"field": issue.field, "message": issue.message} for issue in validation_result.errors]
            raise UseCaseError(
                422,
                "invalid_config",
                errors[0]["message"] if errors else "Validation failed",
                errors=errors,
            )

        timing_owners = refuse_config_timing_changes(stored_players, candidate_players)
        new_file = dict(existing)
        new_file["players"] = candidate_players
        new_file["PLAYER_STATE"] = _kept_player_state(existing_file, candidate_players)
        new_file["SENDSPIN_SOURCE_INPUT_STATE"] = _kept_source_input_state(existing_file)

        try:
            store.write(new_file)
            for owner in timing_owners:
                owner.invalidate_pending_writes()
        except OSError as exc:
            raise config_write_error(exc, context="Cannot save player settings") from exc

        saved_after = store.load()
        reconfig_actions = diff_configs(effective_before, saved_after)
        if unpair_info is not None:
            _bt_remove_device(*unpair_info)

    reconfig_summary_dict = _apply_post_save_side_effects(new_file, reconfig_actions)
    persisted_player = find_player_by_id(saved_after, player_id) or updated_player
    if client is None:
        _, client = _find_target_player_index(candidate_players, player_id)
    live_device = status._device(client, saved_after) if client is not None else None
    return {"player": persisted_player, "reconfig": reconfig_summary_dict, "device": live_device}


#: Public name for the Supervisor options mirror.
sync_ha_options = _sync_ha_options
