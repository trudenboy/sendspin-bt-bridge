"""Single-source bridge configuration models, defaults, and reconfig scope metadata.

Every top-level setting, nested integration model, default value, and
reconfiguration scope lives here. JSON Schema (``config/schema.json``),
OpenAPI schema, ``DEFAULT_CONFIG``, ``config_diff`` scope sets, and UI field
constraints are all derived from these models.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from sendspin_bridge.config.players import BluetoothBackend, Player, PlayerState, PulseSinkBackend

# Player keys that exist in ``PLAYER_STATE`` or are computed on-the-fly by
# ``status_snapshot`` / ``config_diff`` rather than stored directly on ``Player``.
_SYNTHETIC_DEVICE_HOT_FIELDS: frozenset[str] = frozenset({"keepalive_enabled"})
_SYNTHETIC_DEVICE_WARM_FIELDS: frozenset[str] = frozenset()


class LOGLEVEL(StrEnum):
    """Root logger level."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class UPDATECHANNEL(StrEnum):
    """Software update channel."""

    stable = "stable"
    rc = "rc"
    beta = "beta"


class Mode(StrEnum):
    """Transport selector — pick exactly one.

    ``both`` was removed in v2.65.0-rc.3 because it caused duplicate HA entities;
    legacy stored values are normalised to ``mqtt`` on load.
    """

    off = "off"
    mqtt = "mqtt"
    rest = "rest"


def _default_mqtt() -> Mqtt | None:
    return Mqtt()


def _default_rest() -> Rest | None:
    return Rest()


class Mqtt(BaseModel):
    model_config = ConfigDict(extra="allow", use_attribute_docstrings=True)

    broker: str | None = Field(default="auto", json_schema_extra={"x-reconfig-scope": "ha_integration"})
    """Broker host or 'auto' (Supervisor MQTT add-on auto-detect)."""
    port: int | None = Field(default=1883, ge=1, le=65535, json_schema_extra={"x-reconfig-scope": "ha_integration"})
    username: str | None = Field(default="", json_schema_extra={"x-reconfig-scope": "ha_integration"})
    password: str | None = Field(default="", json_schema_extra={"x-reconfig-scope": "ha_integration"})
    discovery_prefix: str | None = Field(
        default="homeassistant", json_schema_extra={"x-reconfig-scope": "ha_integration"}
    )
    tls: bool | None = Field(default=False, json_schema_extra={"x-reconfig-scope": "ha_integration"})
    client_id: str | None = Field(default="", json_schema_extra={"x-reconfig-scope": "ha_integration"})
    """Optional MQTT client_id; empty = auto-derived from bridge_id."""


class Rest(BaseModel):
    model_config = ConfigDict(extra="allow", use_attribute_docstrings=True)

    advertise_mdns: bool | None = Field(default=True, json_schema_extra={"x-reconfig-scope": "ha_integration"})
    """Publish _sendspin-bridge._tcp.local. so HA's Zeroconf discovery offers our integration."""
    supervisor_pair: bool | None = Field(default=True, json_schema_extra={"x-reconfig-scope": "ha_integration"})
    """On HAOS, allow the custom_component to obtain a long-lived bearer token via the SUPERVISOR_TOKEN round-trip pairing endpoint."""
    advertise_host: str | None = Field(default="", json_schema_extra={"x-reconfig-scope": "ha_integration"})
    """Address announced to Home Assistant instead of the detected one (reverse proxy, NAT). Empty = detect."""
    advertise_port: int | None = Field(
        default=0, ge=0, le=65535, json_schema_extra={"x-reconfig-scope": "ha_integration"}
    )
    """Port announced to Home Assistant instead of the web port. 0 = the web port."""


class HAINTEGRATION(BaseModel):
    """Home Assistant integration: MQTT discovery (transport B) and/or mDNS-advertised REST surface for the custom_component (transport A1). Bridge-only entities — never duplicates Music Assistant's media_player.<name>."""

    model_config = ConfigDict(extra="allow", use_attribute_docstrings=True)

    enabled: bool | None = Field(default=False, json_schema_extra={"x-reconfig-scope": "ha_integration"})
    mode: Mode | None = Field(default=Mode.off, json_schema_extra={"x-reconfig-scope": "ha_integration"})
    """Transport selector — pick exactly one. ``both`` was removed in v2.65.0-rc.3 because it caused duplicate HA entities; legacy stored values are normalised to ``mqtt`` on load."""
    mqtt: Mqtt | None = Field(default_factory=_default_mqtt)
    rest: Rest | None = Field(default_factory=_default_rest)


class AdapterArea(BaseModel):
    model_config = ConfigDict(extra="allow", use_attribute_docstrings=True)

    area_id: str
    """Home Assistant area ID."""
    area_name: str | None = None
    """The area's name when it was chosen."""


class AUTHTOKEN(BaseModel):
    model_config = ConfigDict(extra="allow", use_attribute_docstrings=True)

    id: str | None = None
    label: str | None = None
    token_hash: str | None = None
    created: str | None = None
    last_used: str | None = None


class BluetoothAdapter(BaseModel):
    model_config = ConfigDict(extra="allow", use_attribute_docstrings=True)
    mac: str | None = Field(None, pattern="^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
    """Adapter MAC address."""
    name: str | None = None
    """Friendly name for the adapter."""
    hci: str | None = None
    """HCI device name (e.g. 'hci0')."""
    device_class: str | None = Field("", pattern="^(0x[0-9a-fA-F]{6}|)$")
    """Override the local Bluetooth Class of Device for this adapter (six-hex form, e.g. '0x00010c' for Computer/Laptop). Empty string leaves the kernel/bluetoothd default in place. Some peers — notably Samsung Q-series soundbars (bluez/bluez#1025) — reject incoming BR/EDR connections whose initiator CoD they don't recognise; setting this to '0x00010c' is the documented workaround."""


class SourceConfigEntry(BaseModel):
    """A saved local input that can feed the Sendspin source."""

    id: str
    kind: Literal["local"] = "local"
    node: str
    name: str = ""


class SourceInputState(BaseModel):
    """Volatile per-input gain and mute state for a Sendspin source input."""

    model_config = ConfigDict(extra="ignore")

    volume: int | None = Field(None, ge=0, le=100)
    muted: bool | None = None


def _extra_scope(field_info: Any) -> str | None:
    schema_extra = field_info.json_schema_extra
    if isinstance(schema_extra, dict):
        scope = schema_extra.get("x-reconfig-scope")
        return str(scope) if scope is not None else None
    return None


def _extra_diff_key(name: str, field_info: Any) -> str:
    schema_extra = field_info.json_schema_extra
    if isinstance(schema_extra, dict) and schema_extra.get("x-reconfig-diff-key"):
        return str(schema_extra["x-reconfig-diff-key"])
    return name


def _default_ha_integration() -> HAINTEGRATION | None:
    return HAINTEGRATION()


def _ha_default() -> dict[str, Any]:
    return HAINTEGRATION().model_dump(mode="json")


def _ha_schema_extra() -> dict[str, Any]:
    return {"x-reconfig-scope": "ha_integration", "default": _ha_default()}


class BridgeConfig(BaseModel):
    """Machine-readable schema for /config/config.json used by the Sendspin BT Bridge."""

    model_config = ConfigDict(extra="allow", use_attribute_docstrings=True)

    CONFIG_SCHEMA_VERSION: Literal[6] | None = Field(
        None,
        json_schema_extra={"x-reconfig-scope": "ignored"},
    )
    """Schema version; managed by the application — do not change."""
    SENDSPIN_SERVER: str | None = Field("auto", json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Music Assistant server hostname/IP. 'auto' uses mDNS discovery."""
    SENDSPIN_PORT: int | None = Field(8927, ge=1, le=65535, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Music Assistant WebSocket port."""
    SENDSPIN_PAIRING: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Require Music Assistant to pair with a PIN before playback. Off by default so speakers play as soon as Music Assistant finds them. Transport encryption still runs; this only gates pairing."""
    SENDSPIN_OWN_SERVER_ONLY: bool | None = Field(True, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Accept only this bridge's own Music Assistant. When another Music Assistant on the network dials a speaker first, the bridge turns it away so the speaker stays available to the right one. Has no effect until the bridge knows its Music Assistant (a server address or the Music Assistant API URL)."""
    WEB_HOST: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Web UI bind IP/host. null = use WEB_HOST env var or 0.0.0.0."""
    WEB_PORT: int | None = Field(None, ge=1, le=65535, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Web UI port. null = use WEB_PORT env var or 8080."""
    BASE_LISTEN_PORT: int | None = Field(
        None, ge=1024, le=65535, json_schema_extra={"x-reconfig-scope": "global_restart"}
    )
    """Override per-device Sendspin listener base port. null = auto-assign."""
    BRIDGE_NAME: str | None = Field("", json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Bridge instance name. Empty or 'auto' resolves to hostname."""
    players: list[Player] = Field(default_factory=list, json_schema_extra={"x-reconfig-scope": "players"})
    """Configured players. Each has a stable id and a backend: a Bluetooth speaker
    (bluetooth_a2dp) or a local audio output (pulse_sink)."""
    BLUETOOTH_ADAPTERS: list[BluetoothAdapter] | None = Field(
        default_factory=list, validate_default=True, json_schema_extra={"x-reconfig-scope": "ignored"}
    )
    """List of Bluetooth adapter configurations."""
    HA_AREA_NAME_ASSIST_ENABLED: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "broadcast"})
    """Enable automatic room name assist from Home Assistant areas."""
    HA_ADAPTER_AREA_MAP: dict[str, AdapterArea] | None = Field(
        default_factory=dict, json_schema_extra={"x-reconfig-scope": "broadcast"}
    )
    """Manual mapping of adapter MAC → Home Assistant area."""
    TZ: str | None = Field("Australia/Melbourne", json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Timezone (IANA format)."""
    PULSE_LATENCY_MSEC: int | None = Field(600, ge=1, le=5000, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """PulseAudio latency in milliseconds."""
    PLAYOUT_SYNC: Literal["off", "measure", "loop"] | None = Field(
        "off", json_schema_extra={"x-reconfig-scope": "global_restart"}
    )
    """Bluetooth playout sync engine: off keeps the plain output, measure only measures the playout error, loop also corrects it."""
    EXPERIMENTAL_AIR_SENSOR: StrictBool | None = Field(
        False, json_schema_extra={"x-reconfig-scope": "restart_required"}
    )
    """Experimental: measure when audio leaves over the air (SBC, needs PLAYOUT_SYNC=measure or loop and CAP_NET_RAW). Measures in measure mode; corrects placement in loop mode."""
    PREFER_SBC_CODEC: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Prefer SBC codec over AAC/aptX for Bluetooth audio."""
    BT_CHECK_INTERVAL: int | None = Field(10, ge=1, le=300, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Bluetooth connection check interval in seconds."""
    BT_MAX_RECONNECT_FAILS: int | None = Field(5, ge=0, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Max consecutive reconnect failures before giving up. 0 = unlimited."""
    BT_CHURN_THRESHOLD: int | None = Field(0, ge=0, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Number of rapid connect/disconnect cycles triggering churn isolation. 0 = disabled."""
    BT_CHURN_WINDOW: float | None = Field(300.0, ge=0.0, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Window in seconds for churn threshold counting."""
    AUTH_ENABLED: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Enable web UI password authentication."""
    SESSION_TIMEOUT_HOURS: int | None = Field(24, ge=1, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Authenticated session lifetime in hours."""
    BRUTE_FORCE_PROTECTION: bool | None = Field(True, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Enable brute-force login protection."""
    BRUTE_FORCE_MAX_ATTEMPTS: int | None = Field(5, ge=1, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Max failed login attempts before lockout."""
    BRUTE_FORCE_WINDOW_MINUTES: int | None = Field(1, ge=1, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Time window for counting failed login attempts."""
    BRUTE_FORCE_LOCKOUT_MINUTES: int | None = Field(5, ge=1, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Lockout duration after exceeding max attempts."""
    STARTUP_BANNER_GRACE_SECONDS: int | None = Field(5, ge=0, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Grace period before showing startup guidance banners."""
    RECOVERY_BANNER_GRACE_SECONDS: int | None = Field(15, ge=0, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Grace period before showing recovery guidance banners."""
    AUTH_PASSWORD_HASH: str | None = Field("", json_schema_extra={"x-reconfig-scope": "restart_required"})
    """PBKDF2-SHA256 password hash. Managed by the application — do not edit manually."""
    SECRET_KEY: str | None = Field("", json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Flask session secret key. Auto-generated on first startup — do not edit."""
    LOG_LEVEL: LOGLEVEL | None = Field(LOGLEVEL.INFO, json_schema_extra={"x-reconfig-scope": "broadcast"})
    """Root logger level."""
    MA_API_URL: str | None = Field("", json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Music Assistant REST API URL."""
    MA_API_TOKEN: str | None = Field("", json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Music Assistant API token."""
    MA_AUTH_PROVIDER: str | None = Field("", json_schema_extra={"x-reconfig-scope": "ignored"})
    """MA authentication provider identifier."""
    MA_USERNAME: str | None = Field("", json_schema_extra={"x-reconfig-scope": "ignored"})
    """Music Assistant username."""
    MA_TOKEN_INSTANCE_HOSTNAME: str | None = Field("", json_schema_extra={"x-reconfig-scope": "ignored"})
    """Hostname of the MA instance the token was issued for."""
    MA_TOKEN_LABEL: str | None = Field("", json_schema_extra={"x-reconfig-scope": "ignored"})
    """Label for the MA API token."""
    MA_ACCESS_TOKEN: str | None = Field("", json_schema_extra={"x-reconfig-scope": "ignored"})
    """MA OAuth access token. Managed by the application."""
    MA_REFRESH_TOKEN: str | None = Field("", json_schema_extra={"x-reconfig-scope": "ignored"})
    """MA OAuth refresh token. Managed by the application."""
    MA_AUTO_SILENT_AUTH: bool | None = Field(True, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Automatically attempt silent MA re-authentication."""
    MA_ADDON_SLUG: str | None = Field("", json_schema_extra={"x-reconfig-scope": "ignored"})
    """HA add-on mode: slug of a Music Assistant add-on from a custom repository the bridge may sign in through (official and local add-ons need no entry)."""
    SMOOTH_RESTART: bool | None = Field(True, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Enable smooth daemon restart (reconnect IPC instead of full restart)."""
    UPDATE_CHANNEL: UPDATECHANNEL | None = Field(
        UPDATECHANNEL.stable, json_schema_extra={"x-reconfig-scope": "ignored"}
    )
    """Software update channel."""
    AUTO_UPDATE: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Automatically apply available updates."""
    CHECK_UPDATES: bool | None = Field(True, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Periodically check for new versions."""
    DISABLE_PA_RESCUE_STREAMS: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Disable PulseAudio module-rescue-streams correction on BT reconnect."""
    COMPENSATE_OUTPUT_LATENCY: bool | None = Field(True, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Take the PulseAudio buffer's latency out of the playback schedule, so audio leaves the audio server at its scheduled time whatever PULSE_LATENCY_MSEC is. Off restores the timing before 3.1.0-beta.7, where speakers played behind by that latency. The SENDSPIN_COMPENSATE_OUTPUT_LATENCY environment variable overrides it."""
    PLAYOUT_DIAG: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "global_restart"})
    """Playback clock diagnostics: let the audio sink provide its own clock so the log's Clock diag line also reports the sink's audio clock rate. Playback timing is unchanged. The SENDSPIN_PLAYOUT_DIAG environment variable overrides it."""
    PULSE_SINK_RESET_ON_START: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "restart_required"})
    """Suspend and resume each local audio output once before its player first starts, to wake an output that came up stuck."""
    DUPLICATE_DEVICE_CHECK: bool | None = Field(True, json_schema_extra={"x-reconfig-scope": "broadcast"})
    """Check MA API for duplicate device registrations across bridges."""
    TRUSTED_PROXIES: list[str] | None = Field(
        default_factory=list, json_schema_extra={"x-reconfig-scope": "restart_required"}
    )
    """Additional trusted proxy IP addresses for X-Forwarded-For."""
    SENDSPIN_SOURCE: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Offer audio a phone streams into the bridge over Bluetooth as a Sendspin source in Music Assistant (#563). Uses the host's audio server to capture the phone. Off by default."""
    SENDSPIN_SOURCE_TARGET: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Music Assistant player or group that should play the Bluetooth source automatically. Empty leaves the target choice to Music Assistant."""
    SENDSPIN_SOURCES: list[SourceConfigEntry] | None = Field(
        default_factory=list, json_schema_extra={"x-reconfig-scope": "ignored"}
    )
    """Saved local audio inputs that can feed the source. Bluetooth source bonds come from BlueZ and are not stored here."""
    SENDSPIN_SOURCE_ACTIVE: str | None = Field(None, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Selected source id (bluetooth:<MAC> or local:<node>); empty keeps the automatic Bluetooth policy."""
    EXPERIMENTAL_A2DP_SINK_RECOVERY_DANCE: bool | None = Field(
        True, json_schema_extra={"x-reconfig-scope": "restart_required"}
    )
    """Ask for the speaker's A2DP sink profile first when the sink is missing after connect, and disconnect→reconnect once if that does not help. A speaker that is also an audio source (an Amazon Echo, bluez/bluez#1898) otherwise lands on the a2dp_source profile and exposes no sink. On by default since 3.1.0-beta.25; may cause extra churn on some devices, turn it off for those."""
    EXPERIMENTAL_PA_MODULE_RELOAD: bool | None = Field(
        False, json_schema_extra={"x-reconfig-scope": "restart_required"}
    )
    """Experimental: reload PulseAudio module-bluez5-discover as a last resort when bluez_card.* fails to appear. Disrupts all active BT audio on the bridge."""
    EXPERIMENTAL_ADAPTER_AUTO_RECOVERY: bool | None = Field(
        False, json_schema_extra={"x-reconfig-scope": "restart_required"}
    )
    """Experimental: after BT_MAX_RECONNECT_FAILS consecutive failed reconnects, power-cycle the adapter through Bluetooth MGMT/HCI and optionally issue a USB reset if the power cycle fails. Disruptive to every device on that controller. Requires Linux Bluetooth capabilities; USB escalation additionally requires /dev/bus/usb access."""
    RSSI_BADGE: bool | None = Field(True, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Poll live RSSI for connected BR/EDR speakers via the kernel mgmt socket (opcode 0x0031) every 5 s and surface it in the device card / scan results as a coloured signal-strength chip. BR/EDR returns delta from the controller's Golden Receive Power Range (0 = good, negative = weak), LE returns absolute dBm. Adds one mgmt round-trip per connected device per tick, gated by the shared bt_operation_lock. Legacy key ``EXPERIMENTAL_RSSI_BADGE`` is migrated automatically."""
    SHOW_TECHNICAL_DETAILS: bool | None = Field(False, json_schema_extra={"x-reconfig-scope": "ignored"})
    """Web UI default for showing technical chips and rows (signal Δ dB, re-anchor counts, Playout, server ID, sync diagnostics, advanced settings). Each browser can override it from the preferences menu. Off for a new install, on for an install that already had speakers when this setting first appeared."""
    HA_INTEGRATION: HAINTEGRATION | None = Field(
        default_factory=_default_ha_integration,
        validate_default=True,
        json_schema_extra=_ha_schema_extra(),
    )
    """Home Assistant integration: MQTT discovery (transport B) and/or mDNS-advertised REST surface for the custom_component (transport A1). Bridge-only entities — never duplicates Music Assistant's media_player.<name>."""
    AUTH_TOKENS: list[AUTHTOKEN] | None = Field(
        default_factory=list, validate_default=True, json_schema_extra={"x-reconfig-scope": "ignored"}
    )
    """Long-lived API bearer tokens used by the HA custom_component. Plaintext tokens are returned only at issuance — the persisted form stores PBKDF2-SHA256 hashes."""


class ConfigFile(BridgeConfig):
    """Full on-disk configuration document including runtime-owned state maps."""

    CONFIG_SCHEMA_VERSION: Literal[6] | None = Field(
        default=6,
        json_schema_extra={"x-reconfig-scope": "ignored", "const": 6},
    )
    PLAYER_STATE: dict[str, PlayerState] = Field(
        default_factory=dict, json_schema_extra={"x-reconfig-scope": "ignored"}
    )
    SENDSPIN_SOURCE_INPUT_STATE: dict[str, SourceInputState] = Field(
        default_factory=dict, json_schema_extra={"x-reconfig-scope": "ignored"}
    )


def default_config_dict(*, update_channel: str = "stable", schema_version: int = 6) -> dict[str, Any]:
    """Return the canonical ``DEFAULT_CONFIG`` mapping derived from ``ConfigFile``."""
    data = ConfigFile.model_validate(
        {"CONFIG_SCHEMA_VERSION": schema_version, "UPDATE_CHANNEL": UPDATECHANNEL(update_channel)}
    ).model_dump(mode="json")
    return data


def bridge_fields_by_scope(scope: str) -> frozenset[str]:
    """Return all top-level ``ConfigFile`` field names annotated with *scope*."""
    return frozenset(name for name, info in ConfigFile.model_fields.items() if _extra_scope(info) == scope)


def player_fields_by_scope(scope: str) -> frozenset[str]:
    """Return all ``Player`` (plus backend) field names annotated with *scope*."""
    fields = {_extra_diff_key(name, info) for name, info in Player.model_fields.items() if _extra_scope(info) == scope}
    for backend_cls in (BluetoothBackend, PulseSinkBackend):
        for name, info in backend_cls.model_fields.items():
            if _extra_scope(info) == scope:
                fields.add(_extra_diff_key(name, info))
    if scope == "hot":
        fields |= _SYNTHETIC_DEVICE_HOT_FIELDS
    elif scope == "warm":
        fields |= _SYNTHETIC_DEVICE_WARM_FIELDS
    return frozenset(fields)
