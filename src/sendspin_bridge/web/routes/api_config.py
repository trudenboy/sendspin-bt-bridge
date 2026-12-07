"""
Configuration and settings API Blueprint for sendspin-bt-bridge.

Routes for reading/writing config, password management, log level,
service logs, and version info.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import os
import re
import subprocess
import threading
import uuid
from datetime import datetime, timezone

from flask import Blueprint, Response, jsonify, request

from sendspin_bridge.config import (
    BUILD_DATE,
    CONFIG_ALLOWED_KEYS,
    CONFIG_FILE,
    CONFIG_SCHEMA_VERSION,
    DEFAULT_UPDATE_CHANNEL,
    RUNTIME_STATE_CONFIG_KEYS,
    SENSITIVE_CONFIG_KEYS,
    _player_id_from_mac,
    config_lock,
    detect_ha_addon_channel,
    get_runtime_version,
    load_config,
    normalize_update_channel,
    resolve_base_listen_port,
    resolve_web_port,
    update_config,
    write_config_file,
)
from sendspin_bridge.config.logging_setup import apply_log_level
from sendspin_bridge.services import (
    bt_remove_device as _bt_remove_device,
)
from sendspin_bridge.services.bluetooth import _MAC_RE
from sendspin_bridge.services.bluetooth.adapter_names import refresh_adapter_name_cache
from sendspin_bridge.services.bluetooth.device_registry import get_device_registry_snapshot
from sendspin_bridge.services.diagnostics.compatibility_capabilities import get_compatibility_capabilities
from sendspin_bridge.services.diagnostics.log_analysis import summarize_issue_logs
from sendspin_bridge.services.diagnostics.sendspin_compat import get_runtime_dependency_versions
from sendspin_bridge.services.diagnostics.update_checker import (
    _is_newer_version,
    _start_upgrade_job,
    channel_image_tag,
    check_latest_version,
)
from sendspin_bridge.services.ha.ha_addon import (
    detect_delivery_channel_from_slug,
    get_self_addon_info,
    get_self_delivery_channel,
)
from sendspin_bridge.services.ha.ha_core_api import HaCoreApiError, fetch_ha_area_catalog
from sendspin_bridge.services.infrastructure.config_diff import diff_configs
from sendspin_bridge.services.infrastructure.config_validation import validate_uploaded_config
from sendspin_bridge.services.ipc.commands import SetLogLevel
from sendspin_bridge.services.ipc.ipc_protocol import IPC_PROTOCOL_VERSION
from sendspin_bridge.services.lifecycle.async_job_state import (
    create_async_job,
    finish_async_job,
    get_async_job,
    get_update_available,
    set_update_available,
)
from sendspin_bridge.services.lifecycle.bridge_runtime_state import get_activation_context, get_main_loop
from sendspin_bridge.services.lifecycle.reconfig_orchestrator import ReconfigOrchestrator
from sendspin_bridge.services.lifecycle.status_snapshot import build_device_snapshot
from sendspin_bridge.services.music_assistant.ma_client import fetch_all_players_snapshot
from sendspin_bridge.web.routes.api_status import invalidate_preflight_probe

logger = logging.getLogger(__name__)

config_bp = Blueprint("api_config", __name__)

# Keys accepted via POST /api/config.  Sensitive keys (passwords, tokens,
# secrets) and internal runtime-state keys are intentionally excluded so
# they cannot be overwritten by the web form.
_ALLOWED_POST_CONFIG_KEYS = (
    CONFIG_ALLOWED_KEYS - SENSITIVE_CONFIG_KEYS - RUNTIME_STATE_CONFIG_KEYS - {"MA_AUTH_PROVIDER"}
) | {
    "LAST_VOLUMES",
    "MA_API_TOKEN",
    # ``HA_INTEGRATION`` round-trips through the Settings → Home Assistant
    # tab; it's in SENSITIVE_CONFIG_KEYS only because it nests an MQTT
    # password.  POSTing the block back is fine because the password
    # is redacted at download time (see ``_sanitize_download_config``).
    "HA_INTEGRATION",
    "_new_device_default_volume",
}


def _submit_loop_coroutine(loop, coro, *, description: str) -> bool:
    """Schedule work on the main loop without blocking the current request."""
    try:
        future = asyncio.run_coroutine_threadsafe(coro, loop)
    except Exception as exc:
        if asyncio.iscoroutine(coro):
            coro.close()
        logger.debug("Could not schedule %s: %s", description, exc)
        return False

    add_done_callback = getattr(future, "add_done_callback", None)
    if callable(add_done_callback):

        def _log_completion(done_future) -> None:
            result_getter = getattr(done_future, "result", None)
            if not callable(result_getter):
                return
            try:
                result_getter()
            except Exception as exc:
                logger.debug("%s failed asynchronously: %s", description, exc)

        add_done_callback(_log_completion)
    return True


_DOWNLOAD_REDACTED_KEYS = tuple(
    sorted((SENSITIVE_CONFIG_KEYS - {"HA_INTEGRATION"}) | {"MA_TOKEN_INSTANCE_HOSTNAME", "MA_TOKEN_LABEL"})
)
_HA_ADDON_BASE_SLUG = "sendspin_bt_bridge"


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


def _error_response(message: str, status: int = 400):
    """Return a consistent JSON error payload."""
    return jsonify({"error": message}), status


def _validation_error_response(
    errors: list[dict[str, str]], warnings: list[dict[str, str]] | None = None, status: int = 400
):
    """Return a structured validation error payload."""
    payload = {
        "error": errors[0]["message"] if errors else "Validation failed",
        "errors": errors,
    }
    if warnings:
        payload["warnings"] = warnings
    return jsonify(payload), status


def _parse_optional_int(
    raw, field_name: str, *, min_value: int | None = None, max_value: int | None = None
) -> int | None:
    """Parse an optional integer field and validate inclusive bounds."""
    if raw is None or raw == "":
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {field_name}: {raw}") from exc
    if min_value is not None and value < min_value:
        raise ValueError(f"Invalid {field_name}: {raw}")
    if max_value is not None and value > max_value:
        raise ValueError(f"Invalid {field_name}: {raw}")
    return value


def _build_config_get_response():
    """Return the current config payload for the web UI."""
    config = load_config()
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
        config["WEB_PORT"] = None
        config["_effective_web_port"] = resolve_web_port()
        config["_delivery_channel"] = detect_ha_addon_channel()
    config["_effective_base_listen_port"] = resolve_base_listen_port()
    config["_compatibility_capabilities"] = get_compatibility_capabilities()

    # Enrich BLUETOOTH_DEVICES with resolved listen_port / listen_host from running clients
    registry = get_device_registry_snapshot()
    client_map = registry.client_map_by_player_name()
    mac_map = registry.client_map_by_mac()
    for dev in config.get("BLUETOOTH_DEVICES", []):
        client = client_map.get(dev.get("player_name")) or mac_map.get(dev.get("mac"))
        if client:
            device = build_device_snapshot(client)
            if "listen_port" not in dev or not dev["listen_port"]:
                dev["listen_port"] = getattr(client, "listen_port", None)
            if "listen_host" not in dev or not dev["listen_host"]:
                dev["listen_host"] = getattr(client, "listen_host", None) or device.extra.get("ip_address")

    return jsonify(config)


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


def _sanitize_last_volumes(last_volumes, valid_macs: set[str]) -> dict[str, int]:
    """Keep saved per-device volumes only for currently configured devices."""
    if not isinstance(last_volumes, dict):
        return {}
    return {
        mac: volume
        for mac, volume in last_volumes.items()
        if mac in valid_macs and isinstance(volume, int) and 0 <= volume <= 100
    }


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
    if not CONFIG_FILE.exists():
        return {}
    try:
        with config_lock, open(CONFIG_FILE) as f:
            data = json.load(f)
    except Exception as exc:
        logger.debug("Could not read existing config for validation warnings: %s", exc)
        return {}
    return data if isinstance(data, dict) else {}


def _append_ma_duplicate_device_warnings(
    config: dict, warnings: list[dict[str, str]], *, existing_config: dict | None = None
) -> list[dict[str, str]]:
    """Warn when newly added MACs already appear in MA under the same player_id."""
    ma_url = str(config.get("MA_API_URL") or "").strip()
    ma_token = str(config.get("MA_API_TOKEN") or "").strip()
    if not ma_url or not ma_token:
        return warnings

    existing = existing_config if isinstance(existing_config, dict) else _load_existing_config_for_validation()
    existing_macs = {
        _normalize_device_mac(dev.get("mac"))
        for dev in existing.get("BLUETOOTH_DEVICES", [])
        if isinstance(dev, dict) and dev.get("mac")
    }
    candidates = [
        (index, _normalize_device_mac(dev.get("mac")))
        for index, dev in enumerate(config.get("BLUETOOTH_DEVICES", []))
        if isinstance(dev, dict)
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
                "field": f"BLUETOOTH_DEVICES[{index}].mac",
                "message": (
                    f"This device already appears in Music Assistant as '{existing_name}' and may belong "
                    "to another bridge. Disconnect or remove it there first to avoid conflicts."
                ),
            }
        )
    return warnings


def _update_channel_warning(channel: str) -> str | None:
    if channel == "beta":
        return "Beta channel tracks preview builds from the beta branch and may contain unfinished or unstable changes."
    if channel == "rc":
        return "RC channel tracks release candidates from main before stable publication and may still contain regressions."
    return None


def _docker_update_command(channel: str) -> str:
    return "docker compose pull && docker compose up -d"


def _docker_update_instructions(channel: str) -> tuple[str, str]:
    image_tag = channel_image_tag(channel)
    image = f"ghcr.io/trudenboy/sendspin-bt-bridge:{image_tag}"
    return (
        "Make sure your docker-compose.yml uses this image, then run the command below in the same directory.",
        image,
    )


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


def _detect_ha_addon_delivery_channel_from_slug(slug: str) -> str | None:
    return detect_delivery_channel_from_slug(slug)


def _get_ha_addon_delivery_details() -> dict[str, str] | None:
    if _detect_runtime() != "ha_addon":
        return None
    token = os.environ.get("SUPERVISOR_TOKEN", "").strip()
    if not token:
        return None

    try:
        data = get_self_addon_info(timeout=10)
    except OSError as exc:
        logger.warning("Failed to query HA addon self info: %s", exc)
        return None

    if not isinstance(data, dict):
        return None

    slug = str(data.get("slug") or "")
    return {
        "slug": slug,
        "name": str(data.get("name") or ""),
        "channel": _detect_ha_addon_delivery_channel_from_slug(slug) or "",
    }


def _ha_addon_update_instructions(channel: str, delivery: dict[str, str] | None) -> str:
    delivery_channel = (delivery or {}).get("channel", "")
    addon_name = (delivery or {}).get("name") or "Sendspin Bluetooth Bridge"
    if delivery_channel:
        if channel != delivery_channel:
            return (
                f"Selected update channel is `{channel}`, but the installed Home Assistant addon track is "
                f"`{delivery_channel}` ({addon_name}). To actually switch tracks, install the matching addon "
                "variant from the Home Assistant store; saving the setting only changes prerelease preference "
                "inside the app."
            )
        return f"Update via Home Assistant → Add-ons → {addon_name} → Update."

    if channel == "stable":
        return "Update via Home Assistant → Add-ons → Sendspin Bluetooth Bridge → Update."
    return (
        "Install the matching prerelease addon variant from the Home Assistant store. Saving `update_channel` "
        "alone does not switch the installed addon track."
    )


def _sync_ha_options(config: dict) -> None:
    """Push current config to HA Supervisor options (no-op outside HA addon)."""
    if _detect_runtime() != "ha_addon":
        return
    try:
        import urllib.request as _ur

        token = os.environ.get("SUPERVISOR_TOKEN", "")
        if not token:
            return
        sup_devices = []
        for d in config.get("BLUETOOTH_DEVICES", []):
            entry = {"mac": d.get("mac", ""), "player_name": d.get("player_name", "")}
            if d.get("adapter"):
                entry["adapter"] = d["adapter"]
            if d.get("static_delay_ms"):
                entry["static_delay_ms"] = int(d["static_delay_ms"])
            for latency_key in ("required_lead_time_ms", "min_buffer_ms"):
                if d.get(latency_key) is not None:
                    entry[latency_key] = int(d[latency_key])
            for metadata_key in ("static_delay_source", "static_delay_calibrated_at", "static_delay_codec"):
                if d.get(metadata_key):
                    entry[metadata_key] = d[metadata_key]
            if d.get("listen_host"):
                entry["listen_host"] = d["listen_host"]
            if d.get("listen_port"):
                entry["listen_port"] = int(d["listen_port"])
            if "enabled" in d:
                entry["enabled"] = bool(d["enabled"])
            if d.get("preferred_format"):
                entry["preferred_format"] = d["preferred_format"]
            if d.get("room_id"):
                entry["room_id"] = d["room_id"]
            if d.get("room_name"):
                entry["room_name"] = d["room_name"]
            sup_devices.append(entry)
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
            "ha_area_name_assist_enabled": bool(config.get("HA_AREA_NAME_ASSIST_ENABLED", True)),
            "tz": config.get("TZ", ""),
            "pulse_latency_msec": int(config.get("PULSE_LATENCY_MSEC") or 600),
            "startup_banner_grace_seconds": int(config.get("STARTUP_BANNER_GRACE_SECONDS", 5)),
            "recovery_banner_grace_seconds": int(config.get("RECOVERY_BANNER_GRACE_SECONDS", 15)),
            "prefer_sbc_codec": bool(config.get("PREFER_SBC_CODEC", False)),
            "disable_pa_rescue_streams": bool(config.get("DISABLE_PA_RESCUE_STREAMS", False)),
            "bt_check_interval": int(config.get("BT_CHECK_INTERVAL") or 10),
            "bt_max_reconnect_fails": int(config.get("BT_MAX_RECONNECT_FAILS") or 0),
            "auth_enabled": bool(config.get("AUTH_ENABLED", False)),
            "ma_auto_silent_auth": bool(config.get("MA_AUTO_SILENT_AUTH", True)),
            "bluetooth_devices": sup_devices,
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


@config_bp.route("/api/config/download")
def api_config_download():
    """Download a share-safe config export with sensitive tokens removed."""
    if not CONFIG_FILE.exists():
        return _error_response("No config file found", 404)
    try:
        with config_lock, open(CONFIG_FILE) as f:
            config = json.load(f)
    except (OSError, json.JSONDecodeError, ValueError):
        logger.exception("Could not read config for download")
        return _error_response("Could not read config file", 500)
    raw = json.dumps(_sanitize_download_config(config), indent=2)
    bridge_name = config.get("BRIDGE_NAME", "").strip() or "Bridge"
    bridge_name = re.sub(r"[^A-Za-z0-9._-]+", "_", bridge_name).strip("._") or "Bridge"
    ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"{bridge_name}_SBB_Config_{ts}.json"
    return Response(
        raw,
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


_PRESERVED_KEYS = tuple(sorted(SENSITIVE_CONFIG_KEYS | {"MA_TOKEN_INSTANCE_HOSTNAME", "MA_TOKEN_LABEL"}))


@config_bp.route("/api/config/upload", methods=["POST"])
def api_config_upload():
    """Upload a config.json file to replace the current configuration.

    Preserves security-sensitive keys from the existing config.
    """
    f = request.files.get("file")
    if not f:
        return _error_response("No file uploaded")

    _MAX_CONFIG_SIZE = 1_000_000  # 1 MB
    try:
        raw = f.read(_MAX_CONFIG_SIZE + 1)
        if len(raw) > _MAX_CONFIG_SIZE:
            return _error_response("Config file too large (max 1 MB)", 413)
        uploaded = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return _error_response(f"Invalid JSON: {exc}")

    if not isinstance(uploaded, dict):
        return _error_response("Config must be a JSON object")
    validation = validate_uploaded_config(uploaded, default_base_listen_port=resolve_base_listen_port())
    warnings = [{"field": issue.field, "message": issue.message} for issue in validation.warnings]
    if not validation.is_valid:
        errors = [{"field": issue.field, "message": issue.message} for issue in validation.errors]
        return _validation_error_response(errors, warnings)
    uploaded = validation.normalized_config
    warnings = _append_ma_duplicate_device_warnings(uploaded, warnings)

    # The sensitive keys belong to the file, not to the upload: they are
    # taken from what is stored, and a value the uploaded file carries for one
    # of them is dropped.  The store refuses rather than writing when the
    # existing file cannot be read — this used to swallow that read and
    # answer 200 having replaced the operator's credentials with nothing.
    from sendspin_bridge.config.store import ConfigStore

    try:
        ConfigStore(CONFIG_FILE).replace(uploaded, preserve=(), owned=_PRESERVED_KEYS)
    except ValueError as exc:
        logger.error("Refusing to save uploaded config: %s is unreadable (%s)", CONFIG_FILE, exc)
        return _error_response("The existing configuration is corrupted; refusing to overwrite it", 500)
    except OSError as exc:
        from sendspin_bridge.web.routes._helpers import config_write_error_response

        return config_write_error_response(exc, context="Cannot save uploaded config")

    payload: dict[str, object] = {"success": True}
    if warnings:
        payload["validation"] = {"warnings": warnings}
    return jsonify(payload)


@config_bp.route("/api/sendspin/test", methods=["POST"])
def api_sendspin_test():
    """Probe the Sendspin endpoint for the supplied (or current) SENDSPIN_SERVER/PORT.

    Powers the Test connection button on the Music Assistant settings card —
    surfaces malformed values, unreachable hosts, and port mismatches before
    the user persists the config and watches the daemon die silently
    (the issue #291 follow-up).
    """
    from sendspin_bridge.services.diagnostics.operator_check_runner import run_safe_check

    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return _error_response("Invalid JSON body")

    server_raw = payload.get("SENDSPIN_SERVER")
    port_raw = payload.get("SENDSPIN_PORT")
    if server_raw is None and port_raw is None:
        # No overrides — use the persisted config
        cfg = load_config()
        probe_cfg = {
            "SENDSPIN_SERVER": cfg.get("SENDSPIN_SERVER"),
            "SENDSPIN_PORT": cfg.get("SENDSPIN_PORT"),
        }
    else:
        probe_cfg = {"SENDSPIN_SERVER": server_raw, "SENDSPIN_PORT": port_raw}

    result = run_safe_check("sendspin_connection", config=probe_cfg)
    status_code = 400 if result.get("reason_code") == "config_invalid" else 200
    return jsonify(result), status_code


@config_bp.route("/api/config/validate", methods=["POST"])
def api_config_validate():
    """Validate a config payload without persisting it."""
    config = request.get_json()
    if not isinstance(config, dict):
        return _error_response("Invalid JSON body")

    validation = validate_uploaded_config(config, default_base_listen_port=resolve_base_listen_port())
    errors = [{"field": issue.field, "message": issue.message} for issue in validation.errors]
    warnings = [{"field": issue.field, "message": issue.message} for issue in validation.warnings]
    if validation.is_valid:
        warnings = _append_ma_duplicate_device_warnings(validation.normalized_config, warnings)
    status = 200 if validation.is_valid else 400
    return (
        jsonify(
            {
                "valid": validation.is_valid,
                "errors": errors,
                "warnings": warnings,
                "normalized_config": validation.normalized_config,
            }
        ),
        status,
    )


@config_bp.route("/api/config", methods=["GET", "POST"])
def api_config():
    """Read or write the service configuration."""
    if request.method == "GET":
        return _build_config_get_response()

    # POST
    config = request.get_json()
    if not isinstance(config, dict):
        return _error_response("Invalid JSON body")

    # Preserve the caller's delay intent across schema normalization.  The
    # migration layer labels an explicit source-less static_delay_ms as
    # ``legacy``; for a newly registered device we need to distinguish that
    # explicit value from a device which omitted delay altogether.
    incoming_delay_intent = {
        _normalize_device_mac(device.get("mac")): {
            "has_delay": "static_delay_ms" in device,
            "has_source": bool(device.get("static_delay_source")),
        }
        for device in config.get("BLUETOOTH_DEVICES", [])
        if isinstance(device, dict) and _normalize_device_mac(device.get("mac"))
    }

    # The settings form submits a partial config that never includes
    # CONFIG_SCHEMA_VERSION.  Carry the on-disk schema version into the payload
    # so the one-shot schema migrations (e.g. the BT_MAX_RECONNECT_FAILS 0 → 5
    # default flip) don't re-fire on every save and silently overwrite the
    # operator's choice (#332).
    if "CONFIG_SCHEMA_VERSION" not in config and CONFIG_FILE.exists():
        try:
            with config_lock, open(CONFIG_FILE) as _schema_fh:
                existing_schema = json.load(_schema_fh).get("CONFIG_SCHEMA_VERSION")
            if existing_schema is not None:
                config["CONFIG_SCHEMA_VERSION"] = existing_schema
        except (json.JSONDecodeError, OSError):
            pass

    validation = validate_uploaded_config(config, default_base_listen_port=resolve_base_listen_port())
    warnings = [{"field": issue.field, "message": issue.message} for issue in validation.warnings]
    if not validation.is_valid:
        errors = [{"field": issue.field, "message": issue.message} for issue in validation.errors]
        return _validation_error_response(errors, warnings)
    config = validation.normalized_config
    config = {k: v for k, v in config.items() if k in _ALLOWED_POST_CONFIG_KEYS}
    warnings = _append_ma_duplicate_device_warnings(config, warnings)

    # Validate top-level string fields
    for str_key in ("SENDSPIN_SERVER", "BRIDGE_NAME", "TZ", "LOG_LEVEL", "UPDATE_CHANNEL"):
        val = config.get(str_key)
        if val is not None and not isinstance(val, str):
            return _error_response(f"{str_key} must be a string")
    if _detect_runtime() == "ha_addon":
        config["WEB_PORT"] = None
        config["UPDATE_CHANNEL"] = get_self_delivery_channel()
    else:
        config["UPDATE_CHANNEL"] = normalize_update_channel(config.get("UPDATE_CHANNEL", DEFAULT_UPDATE_CHANNEL))

    for bool_key in (
        "PREFER_SBC_CODEC",
        "DISABLE_PA_RESCUE_STREAMS",
        "AUTH_ENABLED",
        "BRUTE_FORCE_PROTECTION",
        "MA_AUTO_SILENT_AUTH",
        "MA_WEBSOCKET_MONITOR",
        "HA_AREA_NAME_ASSIST_ENABLED",
        "SMOOTH_RESTART",
        "AUTO_UPDATE",
        "CHECK_UPDATES",
    ):
        val = config.get(bool_key)
        if val is not None and not isinstance(val, bool):
            return _error_response(f"{bool_key} must be true or false")

    # Validate BLUETOOTH_DEVICES entries
    bt_devices = config.get("BLUETOOTH_DEVICES", [])
    if not isinstance(bt_devices, list):
        return _error_response("BLUETOOTH_DEVICES must be an array")
    for dev in bt_devices:
        if not isinstance(dev, dict):
            return _error_response("Each device must be an object")
        mac = _normalize_device_mac(dev.get("mac"))
        if mac:
            dev["mac"] = mac
        if mac and not _MAC_RE.match(mac):
            return _error_response(f"Invalid MAC address: {mac}")

    # Validate BLUETOOTH_ADAPTERS entries
    bt_adapters = config.get("BLUETOOTH_ADAPTERS", [])
    if not isinstance(bt_adapters, list):
        return _error_response("BLUETOOTH_ADAPTERS must be an array")
    for adp in bt_adapters:
        if not isinstance(adp, dict):
            return _error_response("Each adapter must be an object")
        amac = str(adp.get("mac", ""))
        if amac and not _MAC_RE.match(amac):
            return _error_response(f"Invalid adapter MAC address: {amac}")

    try:
        config["HA_ADAPTER_AREA_MAP"] = _normalize_ha_adapter_area_map(config.get("HA_ADAPTER_AREA_MAP", {}))
    except ValueError as exc:
        return _error_response(str(exc))

    # HA_INTEGRATION broker URL normalisation runs pre-lock because it has no
    # dependency on the existing config — operators paste broker URLs like
    # ``mqtt://host:1883`` / ``mqtts://broker.example.com`` and we strip the
    # scheme + promote port/TLS hints to dedicated fields.  Password merge
    # (which DOES depend on the existing on-disk value) is deferred until
    # after we read ``existing`` under ``config_lock`` so a parallel save
    # can't slip a different password in between our pre-lock read and write.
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
                # URL-derived signals always win — operators who paste a
                # full URI (``mqtts://broker:8883``) are giving the
                # strongest possible intent.  Frontend's blur handler
                # syncs the port / TLS form fields so the UI stays in
                # sync; backend defense-in-depth applies the same rule
                # for direct ``POST /api/config`` callers.  An explicit
                # operator-typed port in a non-URL broker string is
                # preserved (``normalised["port"]`` is None then).
                if normalised["port"] is not None:
                    incoming_mqtt["port"] = normalised["port"]
                if normalised["tls"] is not None:
                    incoming_mqtt["tls"] = normalised["tls"]

    try:
        sendspin_port = _parse_optional_int(config.get("SENDSPIN_PORT"), "SENDSPIN_PORT", min_value=1, max_value=65535)
        if sendspin_port is not None:
            config["SENDSPIN_PORT"] = sendspin_port
        pulse_latency = _parse_optional_int(
            config.get("PULSE_LATENCY_MSEC"), "PULSE_LATENCY_MSEC", min_value=1, max_value=5000
        )
        if pulse_latency is not None:
            config["PULSE_LATENCY_MSEC"] = pulse_latency
        bt_check_interval = _parse_optional_int(
            config.get("BT_CHECK_INTERVAL"), "BT_CHECK_INTERVAL", min_value=1, max_value=3600
        )
        if bt_check_interval is not None:
            config["BT_CHECK_INTERVAL"] = bt_check_interval
        bt_max_reconnect_fails = _parse_optional_int(
            config.get("BT_MAX_RECONNECT_FAILS"), "BT_MAX_RECONNECT_FAILS", min_value=0, max_value=1000
        )
        if bt_max_reconnect_fails is not None:
            config["BT_MAX_RECONNECT_FAILS"] = bt_max_reconnect_fails
        web_port = _parse_optional_int(config.get("WEB_PORT"), "WEB_PORT", min_value=1, max_value=65535)
        config["WEB_PORT"] = web_port
        base_listen_port = _parse_optional_int(
            config.get("BASE_LISTEN_PORT"), "BASE_LISTEN_PORT", min_value=1, max_value=65535
        )
        config["BASE_LISTEN_PORT"] = base_listen_port
        for int_key, min_val, max_val in (
            ("SESSION_TIMEOUT_HOURS", 1, 168),
            ("BRUTE_FORCE_MAX_ATTEMPTS", 1, 50),
            ("BRUTE_FORCE_WINDOW_MINUTES", 1, 1440),
            ("BRUTE_FORCE_LOCKOUT_MINUTES", 1, 1440),
            ("STARTUP_BANNER_GRACE_SECONDS", 0, 300),
            ("RECOVERY_BANNER_GRACE_SECONDS", 0, 300),
        ):
            value = _parse_optional_int(config.get(int_key), int_key, min_value=min_val, max_value=max_val)
            if value is not None:
                config[int_key] = value
    except ValueError as exc:
        return _error_response(str(exc))

    # Require password when enabling auth (except HA addon — uses HA login)
    if config.get("AUTH_ENABLED") and not os.environ.get("SUPERVISOR_TOKEN"):
        has_hash = False
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE) as f:
                    has_hash = bool(json.load(f).get("AUTH_PASSWORD_HASH"))
            except (json.JSONDecodeError, OSError):
                pass
        if not has_hash:
            return _error_response("Set a password before enabling authentication")

    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with config_lock:
        existing: dict = {}
        if CONFIG_FILE.exists():
            # The preserve loop below is the only thing carrying the password
            # hash, the session secret and the MA tokens across a settings
            # save, and ``write_config_file`` replaces the file wholesale.  A
            # swallowed read error therefore used to mean "silently erase the
            # operator's credentials and answer 200" — fail the request
            # instead and leave the file untouched.
            from sendspin_bridge.config.store import ConfigStore

            try:
                # Backed up before we refuse: the operator is left with a copy
                # of whatever their settings had become, rather than a file
                # they cannot save over and cannot read either.
                loaded = ConfigStore(CONFIG_FILE).read_stored(backup_corrupt=True)
            except OSError as exc:
                logger.error("Refusing to save config: %s is unreadable (%s)", CONFIG_FILE, exc)
                return _error_response("Cannot read the existing configuration; refusing to overwrite it", 500)
            except ValueError as exc:
                logger.error("Refusing to save config: %s is corrupted (%s)", CONFIG_FILE, exc)
                return _error_response("The existing configuration is corrupted; refusing to overwrite it", 500)
            existing = loaded or {}

            # Preserve runtime-tracked keys when omitted by the form
            for key in ("LAST_VOLUMES", "LAST_SINKS", "HA_ADAPTER_AREA_MAP"):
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

        # HA_INTEGRATION password round-trip semantics — under the lock so a
        # parallel ``POST /api/config`` from another Waitress thread can't
        # change the on-disk password between our existing-read and write.
        # The GET response surfaces an existing password as ``***REDACTED***``
        # and the UI puts that marker into the input field on load.  Three cases:
        #   * ``***REDACTED***`` (operator didn't touch the field) — keep existing
        #   * ``""`` (operator cleared the field) — explicit clear, broker no-auth
        #   * anything else — overwrite with the typed plaintext
        # ``None``/whitespace inherit "keep existing" so a clumsy client
        # submitting an unset field doesn't accidentally clear the password,
        # but explicit ``""`` is honoured.
        incoming_ha_locked = config.get("HA_INTEGRATION")
        if isinstance(incoming_ha_locked, dict):
            incoming_mqtt_locked = incoming_ha_locked.get("mqtt")
            if isinstance(incoming_mqtt_locked, dict):
                existing_ha = existing.get("HA_INTEGRATION") or {}
                existing_mqtt = existing_ha.get("mqtt") if isinstance(existing_ha.get("mqtt"), dict) else {}
                pw = incoming_mqtt_locked.get("password")
                if pw == "***REDACTED***" or pw is None:
                    incoming_mqtt_locked["password"] = existing_mqtt.get("password", "")
                elif isinstance(pw, str) and pw.strip() == "" and pw != "":
                    # Whitespace-only — treat as untouched / unset, not clear.
                    incoming_mqtt_locked["password"] = existing_mqtt.get("password", "")
                # else: explicit "" → preserved as "" (clear), or non-empty → overwrite

        # Normalize MA_API_URL: add http:// scheme if missing
        ma_url = config.get("MA_API_URL", "").strip()
        if ma_url and "://" not in ma_url:
            config["MA_API_URL"] = f"http://{ma_url}"

        old_devices = {d["mac"]: d for d in existing.get("BLUETOOTH_DEVICES", []) if d.get("mac")}
        new_devices = {d["mac"]: d for d in config.get("BLUETOOTH_DEVICES", []) if d.get("mac")}

        # A delay recommendation is a one-shot starting value, never an
        # ongoing policy.  Only brand-new devices without an explicit delay
        # enter auto_pending.  The telemetry loop consumes that marker after
        # its first usable BlueZ report or codec fallback.  An explicit value
        # supplied through the API is user intent and therefore manual.
        for mac, new_device in new_devices.items():
            if mac in old_devices:
                continue
            intent = incoming_delay_intent.get(mac, {})
            if intent.get("has_source"):
                continue
            if intent.get("has_delay"):
                new_device["static_delay_source"] = "manual"
            else:
                new_device["static_delay_ms"] = 0
                new_device["static_delay_source"] = "auto_pending"

        client_adapter = {
            mac: getattr(getattr(client, "bt_manager", None), "_adapter_select", "")
            for mac, client in get_device_registry_snapshot().client_map_by_mac().items()
        }

        # Which speakers this save orphans.  The unpairing itself waits until
        # the new config is on disk: it used to run first, so a failed write
        # answered 500 while the speaker had already been unpaired from its
        # controller — a change reported as failed that the operator then had
        # to undo by hand.
        macs_to_unpair = []
        for mac, old_dev in old_devices.items():
            new_dev = new_devices.get(mac)
            adapter_changed = (
                bool(new_dev)
                and new_dev is not None
                and _normalize_device_adapter(new_dev.get("adapter"))
                != _normalize_device_adapter(old_dev.get("adapter"))
            )
            deleted = new_dev is None
            if deleted or adapter_changed:
                macs_to_unpair.append((mac, client_adapter.get(mac) or ""))

        # What the bridge runs on now: the file plus the defaults it does not
        # spell out. Diffing against the raw file read every default as a
        # change and restarted every speaker on an untouched save.
        from sendspin_bridge.config.store import ConfigStore

        effective_before = ConfigStore(CONFIG_FILE).load() if existing else {}

        default_vol = config.pop("_new_device_default_volume", None)
        last_volumes = config.setdefault("LAST_VOLUMES", existing.get("LAST_VOLUMES", {}))
        if not isinstance(last_volumes, dict):
            last_volumes = {}
        if default_vol is not None:
            for mac in new_devices:
                if mac and mac not in last_volumes:
                    last_volumes[mac] = default_vol
        config["LAST_VOLUMES"] = _sanitize_last_volumes(last_volumes, set(new_devices))

        try:
            write_config_file(config, config_file=CONFIG_FILE, config_dir=CONFIG_FILE.parent)
        except OSError as exc:
            from sendspin_bridge.web.routes._helpers import config_write_error_response

            return config_write_error_response(exc, context="Cannot save bridge config")

        # Compute reconfig actions from the on-disk "before" snapshot to the
        # just-persisted "after" snapshot while the lock is still held.
        reconfig_actions = diff_configs(effective_before or existing, ConfigStore(CONFIG_FILE).load())

        # The save stands; now let the orphaned speakers go.
        for mac, adapter_mac in macs_to_unpair:
            _bt_remove_device(mac, adapter_mac)

    # Invalidate adapter name cache so next status poll picks up changes
    refresh_adapter_name_cache()
    # A saved setting can change what the host looks like to the bridge — a
    # different adapter, a different audio target.  The operator is watching
    # the screen they just saved from, so the next build measures rather than
    # reporting the sample taken before the save.
    invalidate_preflight_probe()

    _sync_ha_options(config)

    # Apply on-line reconfiguration: hot-update fields via IPC, warm-restart
    # subprocesses where needed, record fields that still require a full
    # bridge restart.
    reconfig_summary_dict: dict[str, object] = {}
    if reconfig_actions:
        orchestrator = ReconfigOrchestrator(
            get_main_loop(),
            get_device_registry_snapshot(),
            activation_context=get_activation_context(),
        )
        reconfig_summary_dict = orchestrator.apply(reconfig_actions).to_dict()

    payload: dict[str, object] = {"success": True}
    if warnings:
        payload["validation"] = {"warnings": warnings}
    if reconfig_summary_dict:
        payload["reconfig"] = reconfig_summary_dict
    return jsonify(payload)


@config_bp.route("/api/ha/areas", methods=["POST"])
def api_ha_areas():
    """Fetch HA area suggestions using a transient Home Assistant token."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error_response("Invalid JSON body")

    ha_token = str(data.get("ha_token") or "").strip()
    if not ha_token:
        return _error_response("ha_token is required")

    adapters = data.get("adapters") or []
    if not isinstance(adapters, list):
        return _error_response("adapters must be an array")

    try:
        payload = fetch_ha_area_catalog(
            ha_token,
            include_devices=bool(data.get("include_devices")),
            adapters=adapters,
        )
    except HaCoreApiError as exc:
        return jsonify({"success": False, "error": str(exc), "areas": [], "bridge_name_suggestions": []}), 502

    payload["success"] = True
    return jsonify(payload)


@config_bp.route("/api/set-password", methods=["POST"])
def api_set_password():
    """Set (or change) the standalone web UI password.

    Only available in non-HA-addon mode.  Requires the request body to contain
    a JSON object with a 'password' key (string, ≥8 characters).
    """
    from flask import g as _g

    if getattr(_g, "bearer_principal", None):
        return jsonify({"error": "Interactive session required to change password"}), 403
    if os.environ.get("SUPERVISOR_TOKEN"):
        return jsonify({"error": "Use HA user management in HA addon mode"}), 400

    data = request.get_json(silent=True) or {}
    password = data.get("password", "")
    if not password:
        return jsonify({"error": "password is required"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    from sendspin_bridge.config import hash_password as _hash_pw

    pw_hash = _hash_pw(password)

    try:
        update_config(lambda cfg: cfg.__setitem__("AUTH_PASSWORD_HASH", pw_hash))
    except OSError as exc:
        from sendspin_bridge.web.routes._helpers import config_write_error_response

        return config_write_error_response(exc, context="Cannot save password")
    except (json.JSONDecodeError, ValueError):
        logger.exception("Could not persist auth password hash")
        return jsonify({"success": False, "error": "Could not save password"}), 500

    return jsonify({"success": True})


@config_bp.route("/api/settings/log_level", methods=["POST"])
def api_set_log_level():
    """Apply log level immediately (INFO or DEBUG) and persist to config.json."""
    data = request.get_json(silent=True) or {}
    level = str(data.get("level", "")).upper()
    if level not in ("INFO", "DEBUG"):
        return jsonify({"error": "level must be 'info' or 'debug'"}), 400

    # Persist to config.json
    try:
        update_config(lambda cfg: cfg.__setitem__("LOG_LEVEL", level))
    except OSError as exc:
        from sendspin_bridge.web.routes._helpers import config_write_error_response

        return config_write_error_response(exc, context=f"Cannot save log level {level}")
    except (json.JSONDecodeError, ValueError):
        logger.exception("Could not persist log level %s", level)
        return jsonify({"success": False, "error": "Could not persist log level"}), 500

    # Apply to main process root logger immediately after persistence succeeds
    apply_log_level(level)

    # Propagate to all running subprocesses via stdin IPC
    loop = get_main_loop()
    if loop is not None:
        cmd = SetLogLevel(level=level)
        for client in get_device_registry_snapshot().active_clients:
            if client.is_running():
                _submit_loop_coroutine(
                    loop,
                    client._send_subprocess_command(cmd),
                    description=f"set_log_level for {client.player_name}",
                )

    return jsonify({"success": True, "level": level})


def _read_log_lines(runtime: str, lines: int) -> list[str]:
    """Read service log lines for the given runtime."""
    if runtime == "systemd":
        result = subprocess.run(
            [
                "journalctl",
                "-u",
                "sendspin-client",
                "-n",
                str(lines),
                "--no-pager",
                "--output=short-iso",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        log_lines = result.stdout.splitlines()
        if not log_lines and result.stderr:
            log_lines = result.stderr.splitlines()
    elif runtime == "ha_addon":
        import urllib.request as _ur

        token = os.environ.get("SUPERVISOR_TOKEN", "")
        if token:
            req = _ur.Request(
                "http://supervisor/addons/self/logs",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "text/plain",
                },
            )
            with _ur.urlopen(req, timeout=10) as resp:
                text = resp.read().decode("utf-8", errors="replace")
            log_lines = text.splitlines()[-lines:]
        else:
            log_lines = ["(SUPERVISOR_TOKEN not available — check addon permissions)"]
    else:
        # Inside a Docker container the docker CLI is typically not
        # available. Read straight from the in-memory ring buffer the
        # bridge attaches to the root logger at startup — same source
        # the SSE log stream uses, so `/api/logs` and the live stream
        # show the same lines. The docker CLI is only attempted as a
        # last resort for hosts that bind-mount /var/run/docker.sock.
        log_lines = []
        try:
            from sendspin_bridge.bridge.client import _ring_log_handler

            log_lines = list(_ring_log_handler.records)[-lines:]
        except Exception:
            log_lines = []
        if not log_lines:
            try:
                result = subprocess.run(
                    ["docker", "logs", "--tail", str(lines), "sendspin-client"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                log_lines = (result.stdout + result.stderr).splitlines()
            except FileNotFoundError:
                pass
        if not log_lines:
            log_lines = ["(no log lines yet — bridge just started)"]

    return log_lines or ["(No logs available)"]


@config_bp.route("/api/logs")
def api_logs():
    """Return real service logs (journalctl, Supervisor, or docker logs)."""
    from sendspin_bridge.web.redaction import redact

    lines = max(1, min(request.args.get("lines", 150, type=int), 500))
    try:
        runtime = _detect_runtime()
        log_lines = [redact(line) for line in _read_log_lines(runtime, lines)]
        issue_summary = summarize_issue_logs(log_lines, tail_lines=20)
        return jsonify(
            {
                "logs": log_lines,
                "runtime": runtime,
                "has_recent_issues": issue_summary["has_issues"],
                "recent_issue_count": issue_summary["issue_count"],
                "recent_issue_level": issue_summary["highest_level"],
            }
        )
    except Exception:
        logger.exception("Error reading logs")
        return jsonify({"logs": ["Error reading logs"]}), 500


@config_bp.route("/api/logs/download")
def api_logs_download():
    """Download full service logs as a text file."""
    from datetime import datetime, timezone

    from flask import Response

    from sendspin_bridge.web.redaction import redact

    try:
        lines = 500
        runtime = _detect_runtime()
        log_lines = [redact(line) for line in _read_log_lines(runtime, lines)]

        text = "\n".join(log_lines)
        ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d-%H%M%S")
        return Response(
            text,
            mimetype="text/plain",
            headers={"Content-Disposition": f'attachment; filename="sendspin-logs-{ts}.txt"'},
        )
    except Exception:
        logger.exception("Error downloading logs")
        return Response("Error downloading logs", mimetype="text/plain", status=500)


@config_bp.route("/api/version")
def api_version():
    """Return git version information."""
    cwd = os.path.dirname(os.path.abspath(__file__))
    dependencies = get_runtime_dependency_versions()
    try:
        git_sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=3,
            cwd=cwd,
        ).stdout.strip()
        git_desc = subprocess.run(
            ["git", "describe", "--tags", "--always"],
            capture_output=True,
            text=True,
            timeout=3,
            cwd=cwd,
        ).stdout.strip()
        git_date = subprocess.run(
            ["git", "log", "-1", "--format=%ci"],
            capture_output=True,
            text=True,
            timeout=3,
            cwd=cwd,
        ).stdout.strip()
        return jsonify(
            {
                "version": git_desc or get_runtime_version(),
                "git_sha": git_sha or "unknown",
                "built_at": (git_date.split(" ")[0] if git_date else BUILD_DATE),
                "config_schema_version": CONFIG_SCHEMA_VERSION,
                "ipc_protocol_version": IPC_PROTOCOL_VERSION,
                "dependencies": dependencies,
            }
        )
    except Exception:
        return jsonify(
            {
                "version": get_runtime_version(),
                "git_sha": "unknown",
                "built_at": BUILD_DATE,
                "config_schema_version": CONFIG_SCHEMA_VERSION,
                "ipc_protocol_version": IPC_PROTOCOL_VERSION,
                "dependencies": dependencies,
            }
        )


# ---------------------------------------------------------------------------
# Update check & apply
# ---------------------------------------------------------------------------


def _run_update_check_job(job_id: str, channel: str, loop) -> None:
    """Resolve update availability in a background thread and store the result."""
    try:
        fut = asyncio.run_coroutine_threadsafe(check_latest_version(channel), loop)
        latest = fut.result(timeout=20)
        runtime_version = get_runtime_version()
        if not latest:
            finish_async_job(job_id, {"success": False, "error": "Could not reach GitHub API"})
            return
        if _is_newer_version(latest["tag"], runtime_version):
            latest["current_version"] = runtime_version
            set_update_available(latest)
            finish_async_job(job_id, {"success": True, "update_available": True, **latest})
            return
        set_update_available(None)
        finish_async_job(
            job_id,
            {
                "success": True,
                "update_available": False,
                "latest": latest["version"],
                "channel": channel,
            },
        )
    except Exception:
        logger.exception("Update check failed")
        finish_async_job(job_id, {"success": False, "error": "Internal error"})


@config_bp.route("/api/update/check", methods=["POST"])
def api_update_check():
    """Start an async version check against GitHub releases."""
    loop = get_main_loop()
    if not loop:
        return jsonify({"success": False, "error": "Event loop not available"}), 503
    payload = request.get_json(silent=True) or {}
    requested_channel = payload.get("channel") or request.args.get("channel")
    channel = normalize_update_channel(requested_channel or load_config().get("UPDATE_CHANNEL"))
    job_id = str(uuid.uuid4())
    create_async_job(job_id, "update-check")
    threading.Thread(
        target=_run_update_check_job,
        args=(job_id, channel, loop),
        daemon=True,
        name=f"update-check-{job_id[:8]}",
    ).start()
    return jsonify({"job_id": job_id, "status": "running", "channel": channel}), 202


@config_bp.route("/api/update/check/result/<job_id>", methods=["GET"])
def api_update_check_result(job_id: str):
    """Poll for async update-check result by job_id."""
    job = get_async_job(job_id)
    if job is None or job.get("job_type") != "update-check":
        return jsonify({"error": "Job not found"}), 404
    if job.get("status") == "running":
        return jsonify({"status": "running", "channel": job.get("channel")})
    return jsonify(job)


@config_bp.route("/api/update/info")
def api_update_info():
    """Return cached update availability information."""
    info = get_update_available()
    runtime = _detect_runtime()
    cfg = load_config()
    channel = normalize_update_channel(cfg.get("UPDATE_CHANNEL"))
    delivery = _get_ha_addon_delivery_details() if runtime == "ha_addon" else None
    result: dict = {
        "update_available": info is not None,
        "runtime": runtime,
        "auto_update": cfg.get("AUTO_UPDATE", False),
        "channel": channel,
        "channel_warning": _update_channel_warning(channel),
    }
    if delivery:
        result["delivery_channel"] = delivery.get("channel") or None
        result["delivery_slug"] = delivery.get("slug") or None
        result["delivery_name"] = delivery.get("name") or None
        result["channel_switch_required"] = bool(delivery.get("channel")) and delivery.get("channel") != channel
    if info:
        result.update(info)
    if runtime == "systemd":
        result["update_method"] = "one_click"
        result["instructions"] = "Click 'Update Now' to install the latest selected channel build automatically."
    elif runtime == "ha_addon":
        result["update_method"] = "ha_store"
        result["instructions"] = _ha_addon_update_instructions(channel, delivery)
    else:
        result["update_method"] = "manual"
        result["command"] = _docker_update_command(channel)
        instructions_text, docker_image = _docker_update_instructions(channel)
        result["instructions"] = instructions_text
        result["docker_image"] = docker_image
    return jsonify(result)


@config_bp.route("/api/update/apply", methods=["POST"])
def api_update_apply():
    """Start upgrade.sh in a transient systemd unit (LXC/systemd only)."""
    runtime = _detect_runtime()
    channel = normalize_update_channel(
        (request.get_json(silent=True) or {}).get("channel") or load_config().get("UPDATE_CHANNEL")
    )
    if runtime != "systemd":
        methods = {
            "ha_addon": _ha_addon_update_instructions(channel, _get_ha_addon_delivery_details()),
            "docker": _docker_update_instructions(channel),
        }
        return jsonify({"success": False, "error": methods.get(runtime, "Unsupported runtime")}), 400

    try:
        payload = request.get_json(silent=True) or {}
        requested_ref = payload.get("tag") or payload.get("version")
        result = _start_upgrade_job(requested_ref)
        if result.get("success"):
            if result.get("already_running"):
                result["message"] = "Upgrade already in progress."
            else:
                result["message"] = "Upgrade started."
            return jsonify(result)
        if result.get("error") == "upgrade.sh not found":
            return jsonify(result), 404
        return jsonify(result), 500
    except Exception:
        logger.exception("Upgrade failed")
        return jsonify({"success": False, "error": "Internal error"}), 500
