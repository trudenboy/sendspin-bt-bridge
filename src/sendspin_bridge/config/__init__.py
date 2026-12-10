"""
Configuration management for sendspin-bt-bridge.

Provides the config file path, a process-wide lock for atomic writes,
and helpers for loading/persisting configuration.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import secrets as _secrets
import socket as _socket
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping

# Backward-compatible re-exports — external code imports these from config.
from sendspin_bridge.config.auth import check_password, hash_password
from sendspin_bridge.config.migration import (
    CONFIG_SCHEMA_VERSION,
    DEFAULT_UPDATE_CHANNEL,
    UPDATE_CHANNELS,
    normalize_update_channel,
    resolve_device_room_context,
)
from sendspin_bridge.config.model import default_config_dict
from sendspin_bridge.config.network import (  # noqa: F401
    DEFAULT_LISTEN_PORT_BASE,
    DEFAULT_WEB_HOST,
    DEFAULT_WEB_PORT,
    HA_ADDON_CHANNEL_DEFAULTS,
    detect_ha_addon_channel,
    get_local_ip,
    is_ha_addon_runtime,
    is_valid_web_host,
    resolve_additional_web_port,
    resolve_base_listen_port,
    resolve_web_host,
    resolve_web_port,
)

VERSION = "3.3.1-beta.4"
BUILD_DATE = "2026-12-10"
_RUNTIME_VERSION_REF_RE = re.compile(r"^v?\d+\.\d+\.\d+(?:-(?:rc|beta)\.\d+)?$")

__all__ = [
    "BUILD_DATE",
    "CONFIG_ALLOWED_KEYS",
    "CONFIG_DIR",
    "CONFIG_FILE",
    "CONFIG_SCHEMA_VERSION",
    "DEFAULT_CONFIG",
    "DEFAULT_LISTEN_PORT_BASE",
    "DEFAULT_UPDATE_CHANNEL",
    "DEFAULT_WEB_HOST",
    "DEFAULT_WEB_PORT",
    "RUNTIME_STATE_CONFIG_KEYS",
    "SENSITIVE_CONFIG_KEYS",
    "UPDATE_CHANNELS",
    "VERSION",
    "ConfigMigrationIssue",
    "ConfigMigrationResult",
    "check_password",
    "config_lock",
    "detect_ha_addon_channel",
    "ensure_bridge_name",
    "ensure_secret_key",
    "get_installed_version_ref",
    "get_local_ip",
    "get_runtime_version",
    "hash_password",
    "is_ha_addon_runtime",
    "is_valid_web_host",
    "load_config",
    "load_player_volume",
    "load_source_input_state",
    "migrate_config_payload",
    "normalize_update_channel",
    "resolve_additional_web_port",
    "resolve_base_listen_port",
    "resolve_device_room_context",
    "resolve_web_host",
    "resolve_web_port",
    "save_device_buffer_setting",
    "save_device_sink",
    "save_device_static_delay",
    "save_device_volume",
    "save_player_static_delay",
    "save_player_volume",
    "save_source_input_state",
    "update_config",
    "write_config_file",
]

DEFAULT_CONFIG = default_config_dict(update_channel=DEFAULT_UPDATE_CHANNEL, schema_version=CONFIG_SCHEMA_VERSION)

logger = logging.getLogger(__name__)

CONFIG_DIR = Path(os.getenv("CONFIG_DIR", "/config"))
CONFIG_FILE = CONFIG_DIR / "config.json"
V5_BACKUP_NAME = "config.v5.bak.json"
_config_migration_error: str | None = None
config_lock = threading.RLock()  # serializes all config.json read-modify-write ops
_config_load_log_lock = threading.Lock()
_config_load_logged_once = False
CONFIG_ALLOWED_KEYS = frozenset(DEFAULT_CONFIG)
RUNTIME_STATE_CONFIG_KEYS = frozenset(("PLAYER_STATE", "SENDSPIN_SOURCE_INPUT_STATE"))
SENSITIVE_CONFIG_KEYS = frozenset(
    (
        "AUTH_PASSWORD_HASH",
        "SECRET_KEY",
        "MA_API_TOKEN",
        "MA_ACCESS_TOKEN",
        "MA_REFRESH_TOKEN",
        # AUTH_TOKENS persists hashes only, but the list as a whole is
        # security-sensitive — bug-report dumps must mask it.
        "AUTH_TOKENS",
        # HA_INTEGRATION carries an MQTT broker password.
        "HA_INTEGRATION",
    )
)


@dataclass(frozen=True)
class ConfigMigrationIssue:
    field: str
    message: str


@dataclass
class ConfigMigrationResult:
    normalized_config: dict[str, Any]
    warnings: list[ConfigMigrationIssue] = field(default_factory=list)
    needs_persist: bool = False


def _store(config_file: Path | None = None):
    from sendspin_bridge.config.store import ConfigStore

    return ConfigStore(CONFIG_FILE if config_file is None else config_file)


def _filter_allowed_config_keys(config: dict[str, Any]) -> dict[str, Any]:
    from sendspin_bridge.config.migration import _filter_allowed_config_keys as _mig_filter

    return _mig_filter(config, allowed_keys=CONFIG_ALLOWED_KEYS)


def _log_config_load(message: str, *args: Any) -> None:
    global _config_load_logged_once

    with _config_load_log_lock:
        level = logging.INFO if not _config_load_logged_once else logging.DEBUG
        _config_load_logged_once = True

    logger.log(level, message, *args)


def _changed_config_keys(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    return sorted(key for key in set(before) | set(after) if before.get(key) != after.get(key))


def _runtime_version_ref_path() -> Path:
    return Path(os.environ.get("SENDSPIN_VERSION_REF_FILE") or "/opt/sendspin-client/.release-ref")


def get_installed_version_ref() -> str | None:
    """Return the persisted install/update ref when it is an exact semver tag."""
    try:
        raw_ref = _runtime_version_ref_path().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not raw_ref or not _RUNTIME_VERSION_REF_RE.match(raw_ref):
        return None
    return raw_ref


def get_runtime_version() -> str:
    """Return the runtime version exposed to the UI and update checker."""
    installed_ref = get_installed_version_ref()
    if installed_ref:
        return installed_ref[1:] if installed_ref.startswith("v") else installed_ref
    return VERSION


def migrate_config_payload(config: dict[str, Any]) -> ConfigMigrationResult:
    """Run schema migration on a raw config dict.

    Delegates to config_migration, passing the allowed-keys set that lives
    in this module so the migration module stays decoupled from config.py.
    """
    from sendspin_bridge.config.migration import migrate_config_payload as _mig_migrate

    return _mig_migrate(config, allowed_keys=CONFIG_ALLOWED_KEYS)


def write_config_file(
    config: dict[str, Any], *, config_file: Path | None = None, config_dir: Path | None = None
) -> None:
    """Atomically write *config* through :class:`ConfigStore`."""
    _store(config_file).write(config)


def get_config_migration_error() -> str | None:
    """Why the last load could not move the config to the current schema, if it could not."""
    return _config_migration_error


def _backup_v5_config(raw: bytes) -> None:
    """Keep the pre-v6 file once, owner-only (it holds the secret key and tokens)."""
    backup = CONFIG_DIR / V5_BACKUP_NAME
    try:
        fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return
    except OSError as exc:
        logger.warning("Could not save %s: %s", backup, exc)
        return
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
        logger.info("Saved the pre-v6 config as %s", backup)
    except OSError as exc:
        logger.warning("Could not save %s: %s", backup, exc)


def update_config(mutator) -> None:
    """Atomically read-modify-write config.json under config_lock.

    ``mutator`` is called with the current config dict and should modify it
    in-place.  The result is written to a temp file and atomically renamed.
    """
    with config_lock:
        raw = CONFIG_FILE.read_bytes() if CONFIG_FILE.exists() else None
        existing: dict = {}
        if raw is not None:
            existing = json.loads(raw)
            if not isinstance(existing, dict):
                raise ValueError("Config file must contain a JSON object")
        before = copy.deepcopy(existing)
        from sendspin_bridge.config.migration import LEGACY_V5_KEYS, migrate_v5_to_v6

        global _config_migration_error
        had_legacy = raw is not None and any(key in before for key in LEGACY_V5_KEYS)
        try:
            migrate_v5_to_v6(existing)
        except Exception as exc:  # writers must keep working on a file we cannot migrate
            _config_migration_error = f"{type(exc).__name__}: {exc}"
            logger.exception("Config migration failed; applying the update to the unmigrated file")
            existing = copy.deepcopy(before)
            had_legacy = False
        mutator(existing)
        existing.setdefault("CONFIG_SCHEMA_VERSION", CONFIG_SCHEMA_VERSION)
        changed_keys = _changed_config_keys(before, existing)
        if not changed_keys:
            logger.debug("Config update made no changes for %s", CONFIG_FILE)
            return
        if had_legacy and raw is not None:
            _backup_v5_config(raw)
        # Stamped with a real write, not counted as a change of its own, and
        # decided from the file as it was before this write (see migrate_config_payload).
        existing.setdefault("SHOW_TECHNICAL_DETAILS", bool(before.get("players")))
        write_config_file(existing)
    changed_key_list = ", ".join(changed_keys)
    if set(changed_keys).issubset(RUNTIME_STATE_CONFIG_KEYS):
        logger.debug("Updated runtime config state in %s (%s)", CONFIG_FILE, changed_key_list)
    else:
        logger.info("Updated config at %s (%s)", CONFIG_FILE, changed_key_list)


def _player_id_from_mac(mac: str) -> str:
    """Stable, globally-unique player ID derived from BT MAC address."""
    from sendspin_bridge.config.players import player_id_for_mac

    return player_id_for_mac(mac)


def save_device_volume(mac: str | None, volume: int) -> None:
    """Persist a speaker's volume under PLAYER_STATE[<player id>].volume."""
    if not mac or not CONFIG_FILE.exists():
        return

    def _set_vol(cfg: dict) -> None:
        from sendspin_bridge.config.players import find_player_by_mac, player_state

        player = find_player_by_mac(cfg, mac)
        if player is None:
            logger.warning("Skipping saved volume for unknown Bluetooth device %s", mac.strip().upper())
            return
        player_state(cfg, player["id"])["volume"] = volume

    try:
        update_config(_set_vol)
    except (OSError, json.JSONDecodeError, ValueError) as e:
        logger.warning("Could not save volume for %s: %s", mac, e)


def save_player_volume(player_id: str | None, volume: int) -> None:
    """Persist a player's volume under PLAYER_STATE[<player id>].volume, by its id.

    The id-keyed twin of :func:`save_device_volume`, for players without a MAC
    (``pulse_sink``).
    """
    if not player_id or not CONFIG_FILE.exists():
        return

    def _set_vol(cfg: dict) -> None:
        from sendspin_bridge.config.players import find_player_by_id, player_state

        if find_player_by_id(cfg, player_id) is None:
            logger.warning("Skipping saved volume for unknown player %s", player_id)
            return
        player_state(cfg, player_id)["volume"] = volume

    try:
        update_config(_set_vol)
    except (OSError, json.JSONDecodeError, ValueError) as e:
        logger.warning("Could not save volume for player %s: %s", player_id, e)


def load_player_volume(player_id: str) -> int | None:
    """The saved volume (0–100) of the player with *player_id*, read from disk."""
    try:
        cfg = _store().read_stored()
    except (OSError, ValueError):
        return None
    all_state = cfg.get("PLAYER_STATE") if isinstance(cfg, dict) else None
    state = all_state.get(player_id) if isinstance(all_state, dict) else None
    volume = state.get("volume") if isinstance(state, dict) else None
    if isinstance(volume, int) and not isinstance(volume, bool) and 0 <= volume <= 100:
        return volume
    return None


def load_source_input_state(source_id: str) -> dict[str, Any]:
    """The saved ``{volume, muted}`` of one source input id, read from disk.

    Source inputs are not players: a phone bond, a line-in or a headset
    microphone has an input id but no ``PLAYER_STATE`` entry, so its gain
    lives in its own small map, keyed by that same id.
    """
    if not source_id:
        return {}
    try:
        cfg = _store().read_stored()
    except (OSError, ValueError):
        return {}
    entries = cfg.get("SENDSPIN_SOURCE_INPUT_STATE") if isinstance(cfg, dict) else None
    entry = entries.get(source_id) if isinstance(entries, dict) else None
    if not isinstance(entry, dict):
        return {}
    saved: dict[str, Any] = {}
    volume = entry.get("volume")
    if isinstance(volume, int) and not isinstance(volume, bool) and 0 <= volume <= 100:
        saved["volume"] = volume
    muted = entry.get("muted")
    if isinstance(muted, bool):
        saved["muted"] = muted
    return saved


def save_source_input_state(source_id: str, *, volume: int | None = None, muted: bool | None = None) -> None:
    """Persist one source input's gain and mute, merging into what was already saved."""
    if not source_id or (volume is None and muted is None):
        return
    if volume is not None and (isinstance(volume, bool) or not isinstance(volume, int) or not 0 <= volume <= 100):
        logger.warning("Skipping saved source gain %r for %s", volume, source_id)
        return
    if muted is not None and not isinstance(muted, bool):
        logger.warning("Skipping saved source mute %r for %s", muted, source_id)
        return

    def _set_state(cfg: dict) -> None:
        entries = cfg.get("SENDSPIN_SOURCE_INPUT_STATE")
        if not isinstance(entries, dict):
            entries = cfg["SENDSPIN_SOURCE_INPUT_STATE"] = {}
        entry = entries.get(source_id)
        if not isinstance(entry, dict):
            entry = entries[source_id] = {}
        if volume is not None:
            entry["volume"] = volume
        if muted is not None:
            entry["muted"] = muted

    try:
        update_config(_set_state)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        logger.warning("Could not save source input state for %s: %s", source_id, exc)


def save_device_sink(mac: str | None, sink_name: str) -> None:
    """Persist a speaker's PA sink name under PLAYER_STATE[<player id>].sink."""
    if not mac or not CONFIG_FILE.exists():
        return

    def _set_sink(cfg: dict) -> None:
        from sendspin_bridge.config.players import find_player_by_mac, player_state

        player = find_player_by_mac(cfg, mac)
        if player is not None:
            player_state(cfg, player["id"])["sink"] = sink_name.strip()

    try:
        update_config(_set_sink)
    except (OSError, json.JSONDecodeError, ValueError) as e:
        logger.warning("Could not save sink for %s: %s", mac, e)


def _set_player_static_delay(player: dict, clamped: int, source: str | None, codec: str | None) -> None:
    player["static_delay_ms"] = clamped
    if source:
        player["static_delay_source"] = source
        player["static_delay_calibrated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if codec:
        player["static_delay_codec"] = codec


def _clamp_static_delay(owner: str, delay_ms: object) -> int | None:
    try:
        return max(0, min(5000, int(delay_ms)))  # type: ignore[call-overload]
    except (TypeError, ValueError):
        logger.warning("Skipping static_delay_ms save for %s: invalid value %r", owner, delay_ms)
        return None


def save_device_static_delay(
    mac: str | None,
    delay_ms: int,
    *,
    source: str | None = None,
    codec: str | None = None,
    strict: bool = False,
) -> None:
    """Persist per-device static_delay_ms into the matching player.

    static_delay_ms is a per-device config field (not a LAST_* runtime
    cache), so it is mutated in-place on the player dict and survives a
    restart.  :func:`save_player_static_delay` is the id-keyed twin.
    """
    if not mac or not CONFIG_FILE.exists():
        if strict:
            raise FileNotFoundError("The configured Bluetooth player cannot be saved")
        return
    clamped = _clamp_static_delay(mac, delay_ms)
    if clamped is None:
        return

    def _set_delay(cfg: dict) -> None:
        from sendspin_bridge.config.players import find_player_by_mac

        player = find_player_by_mac(cfg, mac)
        if player is None:
            if strict:
                raise ValueError(f"Unknown Bluetooth player {mac}")
            logger.warning("Skipping static_delay_ms save for unknown Bluetooth device %s", mac.strip().upper())
            return
        _set_player_static_delay(player, clamped, source, codec)

    try:
        update_config(_set_delay)
    except (OSError, json.JSONDecodeError, ValueError) as e:
        logger.warning("Could not save static_delay_ms for %s: %s", mac, e)
        if strict:
            raise


def save_player_static_delay(
    player_id: str | None,
    delay_ms: int,
    *,
    source: str,
    set_at: str | None = None,
    codec: str | None = None,
    strict: bool = False,
) -> None:
    """Persist a player's static_delay_ms by its config id, for any backend.

    Used when Music Assistant changes a player's delay: the next daemon is
    spawned with the saved value, so the bridge and MA agree after a restart.
    The previous value's codec no longer applies and is dropped; *set_at*
    (default: now) is recorded as ``static_delay_calibrated_at``.
    """
    if not player_id or not CONFIG_FILE.exists():
        if strict:
            raise FileNotFoundError("The configured player cannot be saved")
        return
    clamped = _clamp_static_delay(player_id, delay_ms)
    if clamped is None:
        return

    def _set_delay(cfg: dict) -> None:
        from sendspin_bridge.config.players import find_player_by_id

        player = find_player_by_id(cfg, player_id)
        if player is None:
            if strict:
                raise ValueError(f"Unknown player {player_id}")
            logger.warning("Skipping static_delay_ms save for unknown player %s", player_id)
            return
        _set_player_static_delay(player, clamped, source, codec)
        if set_at:
            player["static_delay_calibrated_at"] = set_at
        if codec is None:
            player.pop("static_delay_codec", None)

    try:
        update_config(_set_delay)
    except (OSError, json.JSONDecodeError, ValueError) as e:
        logger.warning("Could not save static_delay_ms for player %s: %s", player_id, e)
        if strict:
            raise


def save_device_buffer_setting(
    mac: str | None, field: str, value_ms: int, *, player_id: str | None = None, strict: bool = False
) -> None:
    """Persist a confirmed per-device Sendspin buffer setting, by Bluetooth address or by config id."""
    if (
        (not mac and not player_id)
        or field not in {"required_lead_time_ms", "min_buffer_ms"}
        or not CONFIG_FILE.exists()
    ):
        if strict:
            raise ValueError("The configured player's buffer setting cannot be saved")
        return
    try:
        clamped = max(0, min(30000, int(value_ms)))
    except (TypeError, ValueError):
        return

    def _set_value(cfg: dict) -> None:
        from sendspin_bridge.config.players import find_player_by_id, find_player_by_mac

        player = find_player_by_mac(cfg, mac) if mac else find_player_by_id(cfg, str(player_id))
        if player is not None:
            player[field] = clamped
        elif strict:
            raise ValueError("Unknown configured player")

    try:
        update_config(_set_value)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        logger.warning("Could not save %s for %s: %s", field, mac, exc)
        if strict:
            raise


def load_player_state_for_mac(mac: str) -> dict:
    """The saved PLAYER_STATE entry of the speaker with *mac*, read from disk."""
    from sendspin_bridge.config.migration import migrate_v5_to_v6
    from sendspin_bridge.config.players import find_player_by_mac

    try:
        cfg = _store().read_stored()
    except (OSError, ValueError):
        return {}
    if not isinstance(cfg, dict):
        return {}
    try:
        migrate_v5_to_v6(cfg)
        player = find_player_by_mac(cfg, mac)
        all_state = cfg.get("PLAYER_STATE")
        state = all_state.get(player["id"]) if player and isinstance(all_state, dict) else None
    except Exception as exc:  # reader must degrade, never break device construction
        logger.debug("Could not read saved state for %s: %s", mac, exc)
        return {}
    return dict(state) if isinstance(state, dict) else {}


def resolve_air_host_offset(
    state_entry: Mapping[str, Any] | None, codec: str | None, rate: int | None, adapter: str | None
) -> float | None:
    """Cached host-side A2DP offset ``P`` (ms) for this key, or ``None`` until 3 consistent starts."""
    from sendspin_bridge.config.players import resolve_air_host_offset as _resolve

    return _resolve(state_entry, codec, rate, adapter)


def save_air_host_offset_sample(player_id: str | None, key: tuple[str, int, str], offset_ms: float) -> None:
    """Persist one clean-start host-offset sample in volatile ``PLAYER_STATE[player_id].air_host_offset``."""
    if not player_id or not CONFIG_FILE.exists():
        return

    def _record(cfg: dict) -> None:
        from datetime import UTC, datetime

        from sendspin_bridge.config.players import find_player_by_id, player_state, record_air_host_offset

        player = find_player_by_id(cfg, player_id)
        if player is None:
            logger.warning("Skipping air host offset sample for unknown player %s", player_id)
            return
        state = player_state(cfg, player_id)
        state["air_host_offset"] = record_air_host_offset(
            state.get("air_host_offset"),
            key,
            offset_ms,
            datetime.now(UTC).isoformat(timespec="seconds"),
        )

    try:
        update_config(_record)
    except (OSError, json.JSONDecodeError, ValueError) as e:
        logger.warning("Could not save air host offset sample for %s: %s", player_id, e)


def effective_playout_mode(player_cfg: Mapping[str, Any], cfg: Mapping[str, Any]) -> str:
    """The playout mode one player runs: ``off`` when it opted out, else ``PLAYOUT_SYNC``.

    ``playout_sync_enabled`` of ``None``, missing or ``True`` follows the global mode.
    """
    if player_cfg.get("playout_sync_enabled") is False:
        return "off"
    return str(cfg.get("PLAYOUT_SYNC", "off"))


def air_sensor_effective(player_cfg: Mapping[str, Any], cfg: Mapping[str, Any]) -> tuple[bool, str | None]:
    """Whether the air sensor runs for one player, and if not, why.

    ``(True, None)`` when ``EXPERIMENTAL_AIR_SENSOR`` is on, the player's effective playout mode is
    ``measure`` or ``loop`` and its backend type is ``bluetooth_a2dp``; otherwise ``(False, reason)`` with reason one of
    ``switch_off``, ``needs_measure``, ``not_bluetooth``.
    """
    from sendspin_bridge.config.players import BLUETOOTH

    if not cfg.get("EXPERIMENTAL_AIR_SENSOR", False):
        return False, "switch_off"
    mode = effective_playout_mode(player_cfg, cfg)
    if mode not in ("measure", "loop"):
        return False, "needs_measure"
    backend = player_cfg.get("backend")
    if not isinstance(backend, dict) or backend.get("type") != BLUETOOTH:
        return False, "not_bluetooth"
    return True, None


def load_config() -> dict:
    """Load configuration from file, falling back to defaults."""
    global _config_migration_error
    result = copy.deepcopy(DEFAULT_CONFIG)
    has_explicit_ha_area_name_assist = False
    store = _store()

    if CONFIG_FILE.exists():
        try:
            saved_config = store.read_stored(backup_corrupt=True)
            if saved_config is None:
                saved_config = {}
            try:
                migrated = migrate_config_payload(saved_config)
            except Exception as exc:  # a migration bug must not cost the operator their settings
                _config_migration_error = f"{type(exc).__name__}: {exc}"
                logger.exception("Config migration failed; leaving %s untouched", CONFIG_FILE)
                migrated = ConfigMigrationResult(
                    normalized_config={
                        k: v
                        for k, v in saved_config.items()
                        if k in CONFIG_ALLOWED_KEYS and k not in ("players", "PLAYER_STATE")
                    },
                    needs_persist=False,
                )
            else:
                _config_migration_error = None
            result.update(migrated.normalized_config)
            has_explicit_ha_area_name_assist = "HA_AREA_NAME_ASSIST_ENABLED" in migrated.normalized_config
            for issue in migrated.warnings:
                logger.info("%s", issue.message)
            _log_config_load("Loaded config from %s", CONFIG_FILE)
        except ValueError:
            pass
        except OSError as e:
            logger.warning("Error loading config: %s, using defaults", e)
        else:
            if migrated.needs_persist:
                try:

                    def _persist_migration(cfg: dict) -> None:
                        for key, value in migrated.normalized_config.items():
                            if key not in saved_config or saved_config.get(key) != value:
                                cfg[key] = copy.deepcopy(value)
                        # Remove legacy keys consumed by migration
                        for key in saved_config:
                            if key not in migrated.normalized_config:
                                cfg.pop(key, None)

                    update_config(_persist_migration)
                    logger.info("Migrated legacy config keys to current format")
                except (OSError, json.JSONDecodeError) as exc:
                    logger.warning("Could not persist config migration: %s", exc)
    else:
        _log_config_load("Config file not found at %s, using defaults", CONFIG_FILE)

    if is_ha_addon_runtime() and not has_explicit_ha_area_name_assist:
        result["HA_AREA_NAME_ASSIST_ENABLED"] = True

    from sendspin_bridge.config.migration import _normalize_loaded_config

    _normalize_loaded_config(result, defaults=DEFAULT_CONFIG)
    if result.get("CONFIG_SCHEMA_VERSION") != CONFIG_SCHEMA_VERSION:
        logger.warning(
            "Loaded config schema version %r differs from supported version %r",
            result.get("CONFIG_SCHEMA_VERSION"),
            CONFIG_SCHEMA_VERSION,
        )
    else:
        result["CONFIG_SCHEMA_VERSION"] = CONFIG_SCHEMA_VERSION
    return result


def ensure_bridge_name(config: dict | None = None) -> str:
    """Return BRIDGE_NAME, auto-populating it with the hostname if empty.

    On first startup the config will have ``BRIDGE_NAME: ""``.  This function
    writes the machine hostname into ``config.json`` so that the user can see
    and edit it in the Web UI *before* adding any Bluetooth devices.
    """
    if config is None:
        config = load_config()
    raw = config.get("BRIDGE_NAME", "") or os.getenv("BRIDGE_NAME", "")
    if raw.lower() in ("auto", "hostname"):
        raw = _socket.gethostname()
    if raw:
        return raw

    hostname = _socket.gethostname()
    try:
        update_config(lambda cfg: cfg.__setitem__("BRIDGE_NAME", hostname))
        logger.info("Auto-set BRIDGE_NAME to '%s' (hostname)", hostname)
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("Could not persist BRIDGE_NAME: %s", e)
    return hostname


def ensure_secret_key(config: dict) -> str:
    """Return SECRET_KEY from config, generating and persisting one if absent."""
    key = config.get("SECRET_KEY", "")
    if key:
        return key
    key = _secrets.token_hex(32)
    try:
        update_config(lambda cfg: cfg.__setitem__("SECRET_KEY", key))
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("Could not persist SECRET_KEY: %s", e)
    return key
