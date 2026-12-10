"""Helpers for explicit config payload validation backed by Pydantic models."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from sendspin_bridge.config import (
    CONFIG_SCHEMA_VERSION,
    DEFAULT_LISTEN_PORT_BASE,
    DEFAULT_UPDATE_CHANNEL,
    UPDATE_CHANNELS,
    migrate_config_payload,
    normalize_update_channel,
)
from sendspin_bridge.config.migration import normalize_device_settings
from sendspin_bridge.config.model import BridgeConfig
from sendspin_bridge.config.players import BLUETOOTH, PULSE_SINK, Player, normalize_mac
from sendspin_bridge.services.bluetooth import _MAC_RE


@dataclass(frozen=True)
class ConfigValidationIssue:
    field: str
    message: str


# ---------------------------------------------------------------------------
# SENDSPIN_SERVER format validation
# ---------------------------------------------------------------------------

# Root-cause guard for the issue #291 class of bug — users pasting the full MA
# WebSocket URL (`http://192.168.1.11:8095`) into `SENDSPIN_SERVER`, which the
# bridge then mashed into `ws://http://192.168.1.11:8095:8927/sendspin`.

_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+\-.]*://", re.IGNORECASE)
_PORT_SUFFIX_RE = re.compile(r":\d+$")
_SLASH_RE = re.compile(r"/")
_WHITESPACE_RE = re.compile(r"\s")
_AUTO_VALUES: frozenset[str] = frozenset({"auto", "discover"})


def validate_sendspin_server_format(value: object) -> ConfigValidationIssue | None:
    """Return a ConfigValidationIssue if value is not a bare hostname/IP, else None.

    Empty / ``auto`` / ``discover`` are accepted. The bridge auto-discovers via
    mDNS in those modes.
    """
    if value is None or value == "":
        return None
    raw = str(value).strip()
    if not raw or raw.lower() in _AUTO_VALUES:
        return None
    if _SCHEME_RE.search(raw):
        return ConfigValidationIssue(
            field="SENDSPIN_SERVER",
            message=(
                f"SENDSPIN_SERVER must be a bare hostname or IP — remove the scheme prefix "
                f"from {raw!r} (e.g. use '192.168.1.11', not 'http://192.168.1.11')."
            ),
        )
    if _PORT_SUFFIX_RE.search(raw):
        return ConfigValidationIssue(
            field="SENDSPIN_SERVER",
            message=(
                f"SENDSPIN_SERVER must not include a port — remove the ':<port>' suffix from "
                f"{raw!r} and set SENDSPIN_PORT separately."
            ),
        )
    if _SLASH_RE.search(raw):
        return ConfigValidationIssue(
            field="SENDSPIN_SERVER",
            message=(f"SENDSPIN_SERVER must not contain a path/slash — got {raw!r}; enter just the hostname or IP."),
        )
    if _WHITESPACE_RE.search(raw):
        return ConfigValidationIssue(
            field="SENDSPIN_SERVER",
            message=f"SENDSPIN_SERVER must not contain whitespace (got {raw!r}).",
        )
    return None


def is_valid_sendspin_host(value: object) -> bool:
    """Pure-bool wrapper around :func:`validate_sendspin_server_format` for runtime gates."""
    return validate_sendspin_server_format(value) is None


def resolve_sendspin_url(host: object, port: int) -> str | None:
    """Build the canonical ``ws://host:port/sendspin`` URL the daemon dials.

    Returns ``None`` when *host* is empty / ``auto`` / ``discover`` — those modes
    delegate target resolution to the sendspin library's own mDNS discovery.
    """
    if host is None:
        return None
    raw = str(host).strip()
    if not raw or raw.lower() in _AUTO_VALUES:
        return None
    return f"ws://{raw}:{int(port)}/sendspin"


@dataclass
class ConfigValidationResult:
    normalized_config: dict[str, Any]
    errors: list[ConfigValidationIssue] = field(default_factory=list)
    warnings: list[ConfigValidationIssue] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors


def _coerce_optional_int(
    mapping: dict[str, Any],
    result: ConfigValidationResult,
    key: str,
    *,
    issue_field: str,
    pop_when_empty: bool = False,
) -> bool:
    """Coerce empty string to None/absent and reject booleans before Pydantic validates."""
    if key not in mapping:
        return True
    raw = mapping[key]
    if raw in (None, ""):
        if pop_when_empty:
            mapping.pop(key, None)
        else:
            mapping[key] = None
        return True
    if isinstance(raw, bool):
        result.errors.append(ConfigValidationIssue(field=issue_field, message=f"Invalid {key}: {raw}"))
        return False
    if isinstance(raw, str):
        try:
            mapping[key] = int(raw.strip())
        except ValueError:
            result.errors.append(ConfigValidationIssue(field=issue_field, message=f"Invalid {key}: {raw}"))
            return False
    return True


def _pydantic_field_path(loc: tuple[Any, ...], prefix: str = "") -> str:
    parts = [str(part) for part in loc]
    # Discriminated unions insert the backend discriminator tag into error locs.
    for idx in range(len(parts) - 2):
        if parts[idx] == "backend" and parts[idx + 1] in (BLUETOOTH, PULSE_SINK):
            del parts[idx + 1]
            break
    if parts and prefix:
        parts = [prefix, *parts]
    elif prefix:
        parts = [prefix]
    path = ""
    for part in parts:
        if part.isdigit() and path:
            path = f"{path}[{part}]"
        elif path:
            path = f"{path}.{part}"
        else:
            path = part
    return path


def _record_validation_errors(
    exc: ValidationError,
    result: ConfigValidationResult,
    *,
    prefix: str = "",
    skip_fields: set[str] | None = None,
) -> None:
    skip = skip_fields or set()
    for error in exc.errors(include_url=False):
        field_path = _pydantic_field_path(error["loc"], prefix=prefix)
        if field_path in skip:
            continue
        raw_val = error.get("input")
        # Keep clear user-facing messages on well-known top-level fields.
        if field_path in ("SENDSPIN_PORT", "WEB_PORT", "BASE_LISTEN_PORT"):
            msg = f"Invalid {field_path}: {raw_val}"
        else:
            msg = error["msg"]
        result.errors.append(ConfigValidationIssue(field=field_path, message=msg))


def _validate_effective_listen_ports(
    normalized: dict[str, Any],
    result: ConfigValidationResult,
    *,
    default_base_listen_port: int,
) -> None:
    players = normalized.get("players", [])
    if not isinstance(players, list) or len(players) <= 1:
        return

    base_listen_port_raw = normalized.get("BASE_LISTEN_PORT")
    try:
        if isinstance(base_listen_port_raw, bool):
            base_listen_port = int(default_base_listen_port)
        elif isinstance(base_listen_port_raw, (int, str)) and base_listen_port_raw != "":
            base_listen_port = int(base_listen_port_raw)
        else:
            base_listen_port = int(default_base_listen_port)
    except (ValueError, TypeError):
        base_listen_port = int(default_base_listen_port)

    seen_ports: dict[int, str] = {}
    # The ``base + index`` fallback uses a Bluetooth player's position among
    # the Bluetooth players (what ``device_entries`` yields, and what the
    # orchestrator and ``activate_device`` enumerate), not its index in
    # ``players``: that is the index stage 1 used, so effective ports do not
    # move for existing users. Other backends have no runtime port fallback
    # yet, so only an explicit ``listen_port`` of theirs is checked.
    bluetooth_position = 0
    for index, player in enumerate(players):
        if not isinstance(player, dict):
            continue
        fallback_port: int | None = None
        backend = player.get("backend")
        if isinstance(backend, dict) and backend.get("type") == BLUETOOTH and normalize_mac(backend.get("mac")):
            fallback_port = base_listen_port + bluetooth_position
            bluetooth_position += 1
        if player.get("enabled", True) is False:
            continue

        raw_listen_port = player.get("listen_port")
        if raw_listen_port in (None, ""):
            if fallback_port is None:
                continue
            effective_port = fallback_port
        else:
            try:
                if isinstance(raw_listen_port, (int, str)) and not isinstance(raw_listen_port, bool):
                    effective_port = int(raw_listen_port)
                else:
                    continue
            except (ValueError, TypeError):
                continue

        if not (1 <= effective_port <= 65535):
            continue

        owner = str(player.get("name") or f"player {index + 1}")
        if effective_port in seen_ports:
            result.errors.append(
                ConfigValidationIssue(
                    field=f"players[{index}].listen_port",
                    message=f"Duplicate effective listen_port {effective_port}: also used by {seen_ports[effective_port]}",
                )
            )
            continue
        seen_ports[effective_port] = owner


def _prepare_and_validate_player(
    player: dict[str, Any],
    result: ConfigValidationResult,
    field_prefix: str,
    seen_macs: set[str],
    failed_fields: set[str],
) -> None:
    """Normalise legacy inputs on one player dict and validate it against ``Player``."""
    backend = player.get("backend")
    if isinstance(backend, dict) and backend.get("type") == BLUETOOTH:
        mac = str(backend.get("mac") or "").strip().upper()
        if not mac:
            path = f"{field_prefix}.backend.mac"
            result.errors.append(ConfigValidationIssue(field=path, message="A Bluetooth player needs a MAC address"))
            failed_fields.add(path)
        else:
            backend["mac"] = mac
            if not _MAC_RE.match(mac):
                path = f"{field_prefix}.backend.mac"
                result.errors.append(ConfigValidationIssue(field=path, message=f"Invalid MAC address: {mac}"))
                failed_fields.add(path)
            elif mac in seen_macs:
                path = f"{field_prefix}.backend.mac"
                result.errors.append(ConfigValidationIssue(field=path, message=f"Duplicate MAC address: {mac}"))
                failed_fields.add(path)
            else:
                seen_macs.add(mac)
        backend["adapter"] = str(backend.get("adapter") or "").strip()

        for opt_key in ("room_id", "room_name"):
            cleaned = str(player.get(opt_key) or "").strip()
            if cleaned:
                player[opt_key] = cleaned
            else:
                player.pop(opt_key, None)
        player.pop("handoff_mode", None)

        # Strict-check ports/intervals for booleans or bogus strings before
        # normalize_device_settings cleans up soft legacy fields.
        for int_key in ("keepalive_interval", "listen_port", "static_delay_ms"):
            if not _coerce_optional_int(
                player, result, int_key, issue_field=f"{field_prefix}.{int_key}", pop_when_empty=True
            ):
                failed_fields.add(f"{field_prefix}.{int_key}")

        # Save explicit bounded values so out-of-range user entries aren't silently
        # stripped by normalize_device_settings before Pydantic flags them.
        saved_listen_port = player.get("listen_port")
        saved_keepalive = player.get("keepalive_interval")
        saved_static_delay = player.get("static_delay_ms")
        normalize_device_settings(player)
        if saved_listen_port is not None:
            player["listen_port"] = saved_listen_port
        if saved_keepalive is not None:
            player["keepalive_interval"] = saved_keepalive
        if saved_static_delay is not None:
            player["static_delay_ms"] = saved_static_delay

    else:
        _coerce_optional_int(
            player, result, "listen_port", issue_field=f"{field_prefix}.listen_port", pop_when_empty=True
        )

    if any(f.startswith(field_prefix) for f in failed_fields):
        return

    # A new player has no id yet (the save assigns one), so validate it with a stand-in.
    missing_id = player.get("id") is None
    candidate = {**player, "id": "new-player"} if missing_id else player
    try:
        validated = Player.model_validate(candidate)
    except ValidationError as exc:
        _record_validation_errors(exc, result, prefix=field_prefix)
        return
    player.update(validated.model_dump(mode="json", exclude_unset=True))
    if missing_id:
        player.pop("id", None)


def _check_legacy_device_list(uploaded: dict[str, Any]) -> list[ConfigValidationIssue]:
    """Errors in a v5 upload's ``BLUETOOTH_DEVICES``, in the uploaded shape.

    The v6 conversion skips a bad or duplicate MAC with only a warning, so
    without this an imported v5 file would silently lose speakers. When the
    upload also has ``players`` the device list is ignored, so it is not checked.
    """
    if "BLUETOOTH_DEVICES" not in uploaded or "players" in uploaded:
        return []
    devices = uploaded["BLUETOOTH_DEVICES"]
    if not isinstance(devices, list):
        return [ConfigValidationIssue(field="BLUETOOTH_DEVICES", message="BLUETOOTH_DEVICES must be an array")]
    issues: list[ConfigValidationIssue] = []
    seen_macs: set[str] = set()
    for index, device in enumerate(devices):
        field_prefix = f"BLUETOOTH_DEVICES[{index}]"
        if not isinstance(device, dict):
            issues.append(ConfigValidationIssue(field=field_prefix, message="Each device must be an object"))
            continue
        mac = str(device.get("mac", "")).strip().upper()
        if not mac:
            continue
        if not _MAC_RE.match(mac):
            issues.append(ConfigValidationIssue(field=f"{field_prefix}.mac", message=f"Invalid MAC address: {mac}"))
        elif mac in seen_macs:
            issues.append(ConfigValidationIssue(field=f"{field_prefix}.mac", message=f"Duplicate MAC address: {mac}"))
        else:
            seen_macs.add(mac)
    return issues


def validate_uploaded_config(
    uploaded: dict[str, Any], *, default_base_listen_port: int = DEFAULT_LISTEN_PORT_BASE
) -> ConfigValidationResult:
    """Validate an uploaded config payload and normalize additive defaults.

    The result is schema v6 (``players``); a v5 upload (``BLUETOOTH_DEVICES``)
    is converted first, which is how import keeps accepting v5 files. Player
    issues are reported as ``players[<index in players>].<key>``, backend keys
    as ``players[<i>].backend.<key>``.
    """
    legacy_issues = _check_legacy_device_list(uploaded)
    migration = migrate_config_payload(uploaded)
    normalized = migration.normalized_config
    result = ConfigValidationResult(normalized_config=normalized)
    result.errors.extend(legacy_issues)
    result.warnings.extend(
        ConfigValidationIssue(field=issue.field, message=issue.message) for issue in migration.warnings
    )
    skip_pydantic: set[str] = set()

    # 1. Schema version handling (migrate older versions with a warning, reject future ones).
    schema_version: object = normalized.get("CONFIG_SCHEMA_VERSION")
    try:
        normalized["CONFIG_SCHEMA_VERSION"] = int(str(schema_version))
    except (TypeError, ValueError):
        result.errors.append(
            ConfigValidationIssue(
                field="CONFIG_SCHEMA_VERSION",
                message=f"Invalid CONFIG_SCHEMA_VERSION: {schema_version}",
            )
        )
        skip_pydantic.add("CONFIG_SCHEMA_VERSION")
    else:
        if normalized["CONFIG_SCHEMA_VERSION"] > CONFIG_SCHEMA_VERSION:
            result.errors.append(
                ConfigValidationIssue(
                    field="CONFIG_SCHEMA_VERSION",
                    message=(
                        f"Unsupported CONFIG_SCHEMA_VERSION: {normalized['CONFIG_SCHEMA_VERSION']} "
                        f"(max supported {CONFIG_SCHEMA_VERSION})"
                    ),
                )
            )
            skip_pydantic.add("CONFIG_SCHEMA_VERSION")
        elif normalized["CONFIG_SCHEMA_VERSION"] < CONFIG_SCHEMA_VERSION:
            result.warnings.append(
                ConfigValidationIssue(
                    field="CONFIG_SCHEMA_VERSION",
                    message=(
                        f"CONFIG_SCHEMA_VERSION {normalized['CONFIG_SCHEMA_VERSION']} will be migrated "
                        f"to {CONFIG_SCHEMA_VERSION}"
                    ),
                )
            )
            normalized["CONFIG_SCHEMA_VERSION"] = CONFIG_SCHEMA_VERSION

    # 2. Update channel normalization & explicit check.
    update_channel = normalized.get("UPDATE_CHANNEL")
    if update_channel in (None, ""):
        normalized["UPDATE_CHANNEL"] = DEFAULT_UPDATE_CHANNEL
    elif not isinstance(update_channel, str) or update_channel.strip().lower() not in UPDATE_CHANNELS:
        result.errors.append(
            ConfigValidationIssue(field="UPDATE_CHANNEL", message=f"Invalid UPDATE_CHANNEL: {update_channel}")
        )
        skip_pydantic.add("UPDATE_CHANNEL")
    else:
        normalized["UPDATE_CHANNEL"] = normalize_update_channel(update_channel)

    # 3. Players normalization & Pydantic validation.
    if "players" in normalized:
        players = normalized["players"]
        if not isinstance(players, list):
            result.errors.append(ConfigValidationIssue(field="players", message="players must be an array"))
            skip_pydantic.add("players")
        else:
            seen_macs: set[str] = set()
            for index, player in enumerate(players):
                field_prefix = f"players[{index}]"
                if not isinstance(player, dict):
                    result.errors.append(
                        ConfigValidationIssue(field=field_prefix, message="Each player must be an object")
                    )
                    skip_pydantic.add(field_prefix)
                    continue
                _prepare_and_validate_player(player, result, field_prefix, seen_macs, skip_pydantic)

    # 4. Adapter MAC uppercase normalization before BridgeConfig pattern check.
    bt_adapters = normalized.get("BLUETOOTH_ADAPTERS")
    if isinstance(bt_adapters, list):
        for _index, adapter in enumerate(bt_adapters):
            if not isinstance(adapter, dict):
                continue
            adapter_mac = str(adapter.get("mac") or "").strip().upper()
            if adapter_mac:
                adapter["mac"] = adapter_mac

    # 5. Semantic SENDSPIN_SERVER host validation + top-level port boolean guard.
    server_issue = validate_sendspin_server_format(normalized.get("SENDSPIN_SERVER"))
    if server_issue is not None:
        result.errors.append(server_issue)

    for port_field in ("SENDSPIN_PORT", "WEB_PORT", "BASE_LISTEN_PORT"):
        if not _coerce_optional_int(normalized, result, port_field, issue_field=port_field):
            skip_pydantic.add(port_field)

    # 6. Top-level Pydantic validation (skip fields already reported with custom errors/players).
    top_candidate = {
        k: v
        for k, v in normalized.items()
        if k not in ("players", "PLAYER_STATE", "SENDSPIN_SOURCE_INPUT_STATE") and k not in skip_pydantic
    }
    try:
        validated_top = BridgeConfig.model_validate(top_candidate)
    except ValidationError as exc:
        _record_validation_errors(exc, result, skip_fields=skip_pydantic)
    else:
        normalized.update(validated_top.model_dump(mode="json", exclude_unset=True))

    # 7. Cross-player effective listen_port uniqueness.
    _validate_effective_listen_ports(
        normalized,
        result,
        default_base_listen_port=default_base_listen_port,
    )

    return result
