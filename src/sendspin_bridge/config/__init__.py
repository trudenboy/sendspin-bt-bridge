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
import shutil
import socket as _socket
import tempfile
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

VERSION = "3.2.0-beta.28"
BUILD_DATE = "2026-12-08"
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

DEFAULT_CONFIG = {
    "CONFIG_SCHEMA_VERSION": CONFIG_SCHEMA_VERSION,
    "SENDSPIN_SERVER": "auto",
    # 8927 matches Music Assistant's upstream Sendspin provider default
    # (`ws://<ma-host>:8927/sendspin`).  The bridge shipped 9000 historically
    # before MA settled on 8927; existing configs with `SENDSPIN_PORT: 9000`
    # are preserved and the port-probe auto-shifts to 8927 at runtime.
    "SENDSPIN_PORT": 8927,
    "SENDSPIN_PAIRING": False,
    "SENDSPIN_OWN_SERVER_ONLY": True,
    "WEB_HOST": None,
    "WEB_PORT": None,
    "BASE_LISTEN_PORT": None,
    "BRIDGE_NAME": "",
    "players": [],
    "PLAYER_STATE": {},
    "BLUETOOTH_ADAPTERS": [],
    "HA_AREA_NAME_ASSIST_ENABLED": False,
    "HA_ADAPTER_AREA_MAP": {},
    "TZ": "Australia/Melbourne",
    "PULSE_LATENCY_MSEC": 600,
    # BT playout sync engine (see the playout sync spec): off = 3.1.0-beta.5 behaviour.
    "PLAYOUT_SYNC": "off",
    # Air sensor (docs/plans/2026-10-28-air-sensor-design.md): measures when audio leaves over the air;
    # observes in measure mode, corrects placement in loop mode.  Needs PLAYOUT_SYNC=measure or loop; a change needs a bridge restart.
    "EXPERIMENTAL_AIR_SENSOR": False,
    "PREFER_SBC_CODEC": False,
    "BT_CHECK_INTERVAL": 10,
    # v2.70.0-rc.2 (#263) — was 0 (unlimited) prior; new default is 5 so
    # never-paired devices stop pinning the reconnect loop indefinitely.
    # `config/migration.py` upgrades existing configs that still carry 0
    # to 5 on first load. Operators who want unlimited can set this back
    # to 0 explicitly after upgrade.
    "BT_MAX_RECONNECT_FAILS": 5,
    "BT_CHURN_THRESHOLD": 0,
    "BT_CHURN_WINDOW": 300.0,
    "AUTH_ENABLED": False,
    "SESSION_TIMEOUT_HOURS": 24,
    "BRUTE_FORCE_PROTECTION": True,
    "BRUTE_FORCE_MAX_ATTEMPTS": 5,
    "BRUTE_FORCE_WINDOW_MINUTES": 1,
    "BRUTE_FORCE_LOCKOUT_MINUTES": 5,
    "STARTUP_BANNER_GRACE_SECONDS": 5,
    "RECOVERY_BANNER_GRACE_SECONDS": 15,
    "AUTH_PASSWORD_HASH": "",
    "SECRET_KEY": "",
    "LOG_LEVEL": "INFO",
    "MA_API_URL": "",
    "MA_API_TOKEN": "",
    "MA_AUTH_PROVIDER": "",
    "MA_USERNAME": "",
    "MA_TOKEN_INSTANCE_HOSTNAME": "",
    "MA_TOKEN_LABEL": "",
    "MA_ACCESS_TOKEN": "",
    "MA_REFRESH_TOKEN": "",
    "MA_AUTO_SILENT_AUTH": True,
    "MA_ADDON_SLUG": "",
    "MA_WEBSOCKET_MONITOR": True,
    "SMOOTH_RESTART": True,
    "UPDATE_CHANNEL": DEFAULT_UPDATE_CHANNEL,
    "AUTO_UPDATE": False,
    "CHECK_UPDATES": True,
    "DISABLE_PA_RESCUE_STREAMS": False,
    # Take the PulseAudio buffer's latency out of the schedule (3.1.0-beta.7).
    "COMPENSATE_OUTPUT_LATENCY": True,
    # Let the sink provide its audio clock so its rate is logged.
    "PLAYOUT_DIAG": False,
    # Experimental and off by default: a phone paired to the bridge becomes a
    # Sendspin source players can play (#563).
    "SENDSPIN_SOURCE": False,
    "SENDSPIN_SOURCE_TARGET": None,
    "SENDSPIN_SOURCES": [],
    "SENDSPIN_SOURCE_ACTIVE": None,
    # Per-input gain/mute for the source feed, keyed by source input id.
    "SENDSPIN_SOURCE_INPUT_STATE": {},
    "PULSE_SINK_RESET_ON_START": False,
    "DUPLICATE_DEVICE_CHECK": True,
    "TRUSTED_PROXIES": [],
    # #476: an Echo-style speaker lands on a2dp_source without this (bluez/bluez#1898).
    "EXPERIMENTAL_A2DP_SINK_RECOVERY_DANCE": True,
    "EXPERIMENTAL_PA_MODULE_RELOAD": False,
    "EXPERIMENTAL_ADAPTER_AUTO_RECOVERY": False,
    # Periodic live-RSSI refresh for connected speakers (mgmt opcode 0x0031).
    # On by default since v2.64.0 — feature has been stable since
    # 2.63.0-rc.8.  The refresh tick adds one mgmt round-trip per
    # connected device every 5 s gated by the shared bt_operation_lock;
    # value semantics are platform-specific (BR/EDR returns delta from
    # the controller's Golden Receive Power Range, LE returns absolute
    # dBm) — the device card normalises both to a single coloured chip.
    # Legacy key ``EXPERIMENTAL_RSSI_BADGE`` is migrated transparently.
    "RSSI_BADGE": True,
    # Web UI default for the technical chips and rows (Δ dB, re-anchors,
    # Playout, server ID, advanced fields). A browser's own choice wins.
    # Off for a new install, on for one that already had speakers: see
    # ``migrate_config_payload`` and ``update_config``.
    "SHOW_TECHNICAL_DETAILS": False,
    # v2.65.0 — Home Assistant integration.  Two transports share one
    # config namespace; ``mode`` selects which is active.  See
    # ``services/ha_mqtt_publisher.py`` (B-path) and the
    # ``custom_components/sendspin_bridge/`` HACS integration (A1-path).
    # ``mqtt.broker == "auto"`` triggers Supervisor-side auto-detect of
    # the Mosquitto add-on (see ``services.ha_addon.get_mqtt_addon_credentials``).
    "HA_INTEGRATION": {
        "enabled": False,
        "mode": "off",  # off | mqtt | rest  (rc.1/rc.2 "both" coerced to mqtt at load)
        "mqtt": {
            "broker": "auto",
            "port": 1883,
            "username": "",
            "password": "",
            "discovery_prefix": "homeassistant",
            "tls": False,
            "client_id": "",
        },
        "rest": {
            "advertise_mdns": True,
            "supervisor_pair": True,
            # Optional explicit overrides for setups behind a reverse proxy
            # or NAT — empty / 0 means "auto-resolve from hostname / web port".
            "advertise_host": "",
            "advertise_port": 0,
        },
    },
    # Long-lived API tokens (Bearer auth) used by the HA custom_component.
    # Each entry: {"id", "token_hash", "label", "created", "last_used"}.
    # Plain tokens are returned once at issuance and never persisted.
    "AUTH_TOKENS": [],
    # Named per-group delay profiles for the Sync screen (see sync_tuning).
    "SYNC_PROFILES": [],
}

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


def _backup_corrupt_config() -> Path | None:
    """Create a best-effort backup of a corrupt config file for later recovery."""
    if not CONFIG_FILE.exists():
        return None

    backup_path = CONFIG_DIR / f"{CONFIG_FILE.name}.corrupt-{int(time.time() * 1000)}"
    try:
        shutil.copy2(CONFIG_FILE, backup_path)
        return backup_path
    except OSError as exc:
        logger.error("Could not back up corrupt config %s: %s", CONFIG_FILE, exc)
        return None


def _read_raw_config_file() -> dict[str, Any]:
    with open(CONFIG_FILE) as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("Config file must contain a JSON object")
    return data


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
    # CRITICAL: Config persistence — atomic write via tempfile + os.replace().
    # fsync ensures data reaches disk before replacing the original file.
    target_file = CONFIG_FILE if config_file is None else config_file
    target_dir = CONFIG_DIR if config_dir is None else config_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    tmp_f = tempfile.NamedTemporaryFile(dir=str(target_dir), delete=False, mode="w", suffix=".tmp")  # noqa: SIM115
    try:
        json.dump(config, tmp_f, indent=2)
        tmp_f.flush()
        os.fsync(tmp_f.fileno())
        tmp_f.close()
        os.replace(tmp_f.name, str(target_file))
    except BaseException:
        tmp_f.close()
        try:
            os.unlink(tmp_f.name)
        except OSError:
            pass
        raise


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
        with config_lock, open(CONFIG_FILE) as f:
            cfg = json.load(f)
    except (OSError, json.JSONDecodeError, ValueError):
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
        with config_lock, open(CONFIG_FILE) as f:
            cfg = json.load(f)
    except (OSError, json.JSONDecodeError, ValueError):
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
        with config_lock, open(CONFIG_FILE) as f:
            cfg = json.load(f)
    except (OSError, json.JSONDecodeError, ValueError):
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


def resolve_air_latency(
    player_cfg: Mapping[str, Any], codec: str | None, rate: int | None, adapter: str | None
) -> float | None:
    """The player's air-to-sound latency (ms) for this codec, SBC rate and adapter MAC, or None (R-12)."""
    from sendspin_bridge.config.players import resolve_air_latency as _resolve

    return _resolve(player_cfg, codec, rate, adapter)


def upsert_air_latency(entries: list[dict], entry: dict, *, max_entries: int = 8) -> list[dict]:
    """*entries* with *entry* saved under its (codec, rate, adapter) key; the oldest beyond *max_entries* go."""
    from sendspin_bridge.config.players import upsert_air_latency as _upsert

    return _upsert(entries, entry, max_entries=max_entries)


def resolve_air_learned(
    player_cfg: Mapping[str, Any], codec: str | None, rate: int | None, adapter: str | None
) -> tuple[float, float, int] | None:
    """The player's learned ``(latency_ms, d_ref_ms, starts)`` for this key, or None below 2 samples."""
    from sendspin_bridge.config.players import resolve_air_learned as _resolve

    return _resolve(player_cfg, codec, rate, adapter)


def save_air_learned_sample(player_id: str | None, key: tuple[str, int, str], x_ms: float, d_out_ms: float) -> None:
    """Persist one learned (sample, delay) pair of a player under its ``air_learned_latency``."""
    if not player_id or not CONFIG_FILE.exists():
        return

    def _record(cfg: dict) -> None:
        from datetime import UTC, datetime

        from sendspin_bridge.config.players import find_player_by_id, record_air_learned_sample

        player = find_player_by_id(cfg, player_id)
        if player is None:
            logger.warning("Skipping learned air sample for unknown player %s", player_id)
            return
        player["air_learned_latency"] = record_air_learned_sample(
            player.get("air_learned_latency"), key, x_ms, d_out_ms, datetime.now(UTC).isoformat(timespec="seconds")
        )

    try:
        update_config(_record)
    except (OSError, json.JSONDecodeError, ValueError) as e:
        logger.warning("Could not save learned air sample for %s: %s", player_id, e)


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

    if CONFIG_FILE.exists():
        try:
            with config_lock:
                raw = CONFIG_FILE.read_bytes()
            saved_config = json.loads(raw)
            if not isinstance(saved_config, dict):
                raise ValueError("Config file must contain a JSON object")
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
        except json.JSONDecodeError as e:
            backup_path = _backup_corrupt_config()
            if backup_path is not None:
                logger.error(
                    "Config file %s is corrupted (%s); backup saved to %s; using defaults",
                    CONFIG_FILE,
                    e,
                    backup_path,
                )
            else:
                logger.error("Config file %s is corrupted (%s); using defaults", CONFIG_FILE, e)
            _needs_migration = False
        except ValueError as e:
            # A file that parses into something that is not an object — a
            # list, a string, ``null`` — is corruption just as much as one
            # that does not parse at all.  It used to be warned about and
            # dropped, so the next write replaced the operator's settings
            # with defaults and left nothing to recover from.
            backup_path = _backup_corrupt_config()
            if backup_path is not None:
                logger.error(
                    "Config file %s is unusable (%s); backup saved to %s; using defaults",
                    CONFIG_FILE,
                    e,
                    backup_path,
                )
            else:
                logger.error("Config file %s is unusable (%s); using defaults", CONFIG_FILE, e)
            _needs_migration = False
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
