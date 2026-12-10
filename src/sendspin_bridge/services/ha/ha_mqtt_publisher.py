"""Home Assistant MQTT-discovery publisher.

Owns one asyncio task that:

* connects to an MQTT broker (auto-detected via Supervisor on HAOS, or
  configured manually),
* publishes Home Assistant *discovery* payloads under
  ``<discovery_prefix>/<component>/sendspin_<player_id>/<object_id>/config``,
* mirrors the bridge's read-side state to ``sendspin/<player_id>/state``
  topics whenever ``services/internal_events.py`` publishes a delta,
* subscribes to ``sendspin/<player_id>/cmd/<command>`` and dispatches via
  ``services/ha_command_dispatcher.py``.

The publisher must NEVER expose entities that Music Assistant's HA
integration already owns (``media_player`` and its volume / mute /
transport / queue / metadata fields) — that contract is enforced upstream
by ``services/ha_entity_model.py``.  Each discovery payload sets
``device.connections=[("bluetooth", mac)]`` so HA's device registry
merges our diagnostics into the same device card MA created.
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from sendspin_bridge.services.ha.ha_entity_model import (
    BRIDGE_ENTITIES,
    DEVICE_ENTITIES,
    EntityKind,
    EntitySpec,
    bridge_unique_id,
    device_unique_id,
)
from sendspin_bridge.services.ha.ha_state_projector import (
    HAStateProjection,
    StateDelta,
    compute_delta,
)

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


# Hard wall-clock bound on the initial connect phase.  ``aiomqtt.Client``'s
# own ``timeout=`` parameter only bounds CONNACK + per-operation acks; the
# underlying ``paho.connect()`` runs via ``loop.run_in_executor`` without a
# wait_for, so an unreachable broker that silently drops SYN packets can
# leave ``__aenter__`` hanging indefinitely.  We wrap the entry in an
# explicit ``asyncio.timeout`` so connect failures surface as a regular
# exception and the reconnect loop can back off and retry instead of
# leaving the publisher stuck in ``state="connecting"`` forever.
_CONNECT_TIMEOUT_S = 15.0


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MqttPublisherConfig:
    """Resolved MQTT settings the publisher actually connects with.

    Built from ``config["HA_INTEGRATION"]`` after broker auto-detect.  Auto
    mode (``broker == "auto"``) is resolved by ``ha_addon.get_mqtt_addon_credentials``
    before constructing this dataclass.
    """

    enabled: bool
    host: str
    port: int
    username: str
    # Keep the broker password out of the auto-generated ``repr`` so it can't
    # leak into logs / tracebacks that render the config object.
    password: str = field(repr=False)
    discovery_prefix: str
    tls: bool
    client_id: str
    bridge_id: str
    bridge_name: str

    @property
    def state_topic_root(self) -> str:
        return "sendspin"

    def availability_topic_bridge(self) -> str:
        return f"{self.state_topic_root}/bridge/availability"

    def availability_topic_device(self, player_id: str) -> str:
        """Legacy single-channel availability topic (rc.1–rc.3 callers)."""
        return f"{self.state_topic_root}/{player_id}/availability"

    def availability_topic_device_runtime(self, player_id: str) -> str:
        """Runtime availability — BT link up + daemon alive."""
        return f"{self.state_topic_root}/{player_id}/availability/runtime"

    def availability_topic_device_config(self, player_id: str) -> str:
        """Config availability — device is in fleet (active or disabled)."""
        return f"{self.state_topic_root}/{player_id}/availability/config"

    def availability_topic_for_class(self, player_id: str, availability_class: str) -> str:
        """Resolve the per-entity availability topic by class.

        ``cumulative`` shares the ``config`` topic — the value may be
        stale but HA should treat it as available so dashboards keep
        showing the last known reading through standby.
        """
        if availability_class == "runtime":
            return self.availability_topic_device_runtime(player_id)
        # config and cumulative both ride the config availability topic
        return self.availability_topic_device_config(player_id)

    def state_topic_device(self, player_id: str) -> str:
        return f"{self.state_topic_root}/{player_id}/state"

    def state_topic_bridge(self) -> str:
        return f"{self.state_topic_root}/bridge/state"

    def cmd_topic_device(self, player_id: str, command: str) -> str:
        return f"{self.state_topic_root}/{player_id}/cmd/{command}"

    def cmd_topic_bridge(self, command: str) -> str:
        return f"{self.state_topic_root}/bridge/cmd/{command}"

    def discovery_topic(self, component: str, unique_id: str) -> str:
        return f"{self.discovery_prefix}/{component}/{unique_id}/config"


def resolve_mqtt_config(
    ha_integration: dict[str, Any] | None,
    *,
    bridge_id: str,
    bridge_name: str,
    auto_lookup: Callable[[], dict[str, Any] | None] | None = None,
    ma_api_url: str = "",
) -> MqttPublisherConfig | None:
    """Translate a config block into a connect-ready ``MqttPublisherConfig``.

    Returns ``None`` when the integration is disabled, when ``mode`` is not
    ``mqtt``/``both``, or when ``broker == "auto"`` and Supervisor returns
    no MQTT add-on.  Callers should distinguish "disabled" from
    "broker missing" via ``log_resolution_diagnostic`` (added in path B
    follow-up); for now we just log and return None.
    """
    block = ha_integration or {}
    if not block.get("enabled"):
        return None
    mode = str(block.get("mode") or "off").lower()
    # ``both`` was removed in v2.65.0-rc.3 — treat any pre-existing value
    # from saved configs as ``mqtt`` so an upgrade doesn't silently stop
    # publishing.  ``config_migration._normalize_ha_integration`` rewrites
    # the stored value on the next save.
    if mode == "both":
        mode = "mqtt"
    if mode != "mqtt":
        return None
    mqtt_block = dict(block.get("mqtt") or {})

    broker = str(mqtt_block.get("broker") or "auto").strip()
    port = int(mqtt_block.get("port") or 1883)
    username = str(mqtt_block.get("username") or "")
    password = str(mqtt_block.get("password") or "")
    tls = bool(mqtt_block.get("tls"))
    client_id = str(mqtt_block.get("client_id") or "") or f"sendspin_{bridge_id}"
    discovery_prefix = str(mqtt_block.get("discovery_prefix") or "homeassistant").strip() or "homeassistant"

    if broker.lower() == "auto":
        creds = auto_lookup() if auto_lookup else None
        if not creds:
            # Standalone fallback: derive broker host from a configured
            # Music Assistant URL.  When MA runs as an HA add-on the
            # Mosquitto broker sits on the same host, so the MA host is
            # a strong default.  Credentials still come from the HA
            # panel (or are left empty for an anonymous broker).
            try:
                from sendspin_bridge.services.ha.ha_addon import derive_mqtt_broker_from_ma_url

                ma_creds = derive_mqtt_broker_from_ma_url(ma_api_url) if ma_api_url else None
            except Exception:  # pragma: no cover
                ma_creds = None
            if ma_creds is None:
                logger.info(
                    "HA MQTT: broker=auto but Supervisor unavailable and no MA URL "
                    "configured; publisher disabled.  Set Broker host on the HA "
                    "panel to your HA host's IP.",
                )
                return None
            logger.info(
                "HA MQTT: broker=auto resolved to MA host %s (Supervisor unavailable)",
                ma_creds["host"],
            )
            host = ma_creds["host"]
            port = int(ma_creds.get("port") or port or 1883)
            tls = tls or bool(ma_creds.get("ssl"))
            # Username / password stay as the operator entered them on
            # the form (possibly empty — Mosquitto can run anonymous).
            # The connection attempt itself will surface auth failures
            # via the publisher's last_error.
        else:
            host = creds["host"]
            port = int(creds.get("port") or port or 1883)
            username = username or creds.get("username", "")
            password = password or creds.get("password", "")
            tls = tls or bool(creds.get("ssl"))
    else:
        # ``broker`` may be a bare hostname or ``host:port``.
        if ":" in broker and not broker.startswith("["):  # IPv4 / hostname only — IPv6 needs brackets
            host_part, _, port_part = broker.rpartition(":")
            try:
                port = int(port_part)
            except ValueError:
                host_part = broker
            host = host_part or broker
        else:
            host = broker

    return MqttPublisherConfig(
        enabled=True,
        host=host,
        port=port,
        username=username,
        password=password,
        discovery_prefix=discovery_prefix,
        tls=tls,
        client_id=client_id,
        bridge_id=bridge_id,
        bridge_name=bridge_name,
    )


# ---------------------------------------------------------------------------
# Discovery payload builder
# ---------------------------------------------------------------------------


def _device_block(meta, bridge_meta) -> dict[str, Any]:
    """Build the ``device`` discovery block for a per-speaker entity.

    Critical: ``connections=[("bluetooth", mac)]`` is what makes HA merge
    our entities with MA's existing ``media_player.<name>`` device card.
    """
    block: dict[str, Any] = {
        "identifiers": [f"sendspin_{meta.player_id}"],
        "name": meta.player_name or meta.player_id,
        "manufacturer": "Sendspin",
        "model": "BT Speaker via Sendspin Bridge",
    }
    if meta.mac:
        block["connections"] = [["bluetooth", meta.mac]]
    if bridge_meta:
        block["via_device"] = f"sendspin_bridge_{bridge_meta.bridge_id}"
    if meta.adapter_name:
        block.setdefault("hw_version", meta.adapter_name)
    if meta.room_name:
        block["suggested_area"] = meta.room_name
    return block


def _bridge_device_block(bridge_meta) -> dict[str, Any]:
    if bridge_meta is None:
        return {}
    block: dict[str, Any] = {
        "identifiers": [f"sendspin_bridge_{bridge_meta.bridge_id}"],
        "name": f"Sendspin Bridge: {bridge_meta.bridge_name}".strip(": "),
        "manufacturer": "Sendspin",
        "model": "Music Assistant ↔ Bluetooth Bridge",
        "sw_version": bridge_meta.version or "",
    }
    if bridge_meta.web_url:
        block["configuration_url"] = bridge_meta.web_url
    return block


def _component_for_kind(kind: EntityKind) -> str:
    return kind.value


def _payload_for_device_spec(
    spec: EntitySpec,
    *,
    cfg: MqttPublisherConfig,
    meta,
    bridge_meta,
) -> tuple[str, dict[str, Any]]:
    """Build (discovery_topic, payload) for one per-device entity spec."""
    uid = device_unique_id(meta.player_id, spec)
    payload: dict[str, Any] = {
        "name": spec.name,
        "unique_id": uid,
        "object_id": uid,
        "device": _device_block(meta, bridge_meta),
    }
    if spec.entity_category:
        payload["entity_category"] = spec.entity_category
    if spec.icon:
        payload["icon"] = spec.icon

    state_topic = cfg.state_topic_device(meta.player_id)
    # Per-entity availability topic — config / runtime / cumulative
    # routes through ``availability_topic_for_class``.  Drives the
    # "fleet vs live" distinction so toggles + buttons stay reachable
    # while the device is in standby or disabled.
    availability_topic = cfg.availability_topic_for_class(meta.player_id, spec.availability_class)

    if spec.kind is EntityKind.BUTTON:
        # Buttons publish to a command topic only; no state.
        payload.update(
            {
                "command_topic": cfg.cmd_topic_device(meta.player_id, spec.command or spec.object_id),
                "payload_press": "PRESS",
                "availability_topic": availability_topic,
            }
        )
    else:
        # Stateful entities consume a single per-device JSON state topic.
        payload.update(
            {
                "state_topic": state_topic,
                "value_template": f"{{{{ value_json.{spec.object_id} }}}}",
                "availability_topic": availability_topic,
            }
        )
        if spec.device_class:
            payload["device_class"] = spec.device_class
        if spec.state_class:
            payload["state_class"] = spec.state_class
        if spec.unit:
            payload["unit_of_measurement"] = spec.unit

        if spec.kind is EntityKind.SWITCH:
            payload.update(
                {
                    "command_topic": cfg.cmd_topic_device(meta.player_id, spec.command or spec.object_id),
                    "payload_on": spec.payload_on,
                    "payload_off": spec.payload_off,
                }
            )
        elif spec.kind is EntityKind.SELECT:
            payload.update(
                {
                    "command_topic": cfg.cmd_topic_device(meta.player_id, spec.command or spec.object_id),
                    "options": list(spec.options),
                }
            )
        elif spec.kind is EntityKind.NUMBER:
            payload.update(
                {
                    "command_topic": cfg.cmd_topic_device(meta.player_id, spec.command or spec.object_id),
                    "min": spec.min_value,
                    "max": spec.max_value,
                    "step": spec.step,
                }
            )

    component = _component_for_kind(spec.kind)
    return cfg.discovery_topic(component, uid), payload


def _payload_for_bridge_spec(
    spec: EntitySpec,
    *,
    cfg: MqttPublisherConfig,
    bridge_meta,
) -> tuple[str, dict[str, Any]]:
    uid = bridge_unique_id(bridge_meta.bridge_id, spec)
    payload: dict[str, Any] = {
        "name": spec.name,
        "unique_id": uid,
        "object_id": uid,
        "device": _bridge_device_block(bridge_meta),
    }
    if spec.entity_category:
        payload["entity_category"] = spec.entity_category
    if spec.icon:
        payload["icon"] = spec.icon

    availability_topic = cfg.availability_topic_bridge()
    state_topic = cfg.state_topic_bridge()

    if spec.kind is EntityKind.BUTTON:
        payload.update(
            {
                "command_topic": cfg.cmd_topic_bridge(spec.command or spec.object_id),
                "payload_press": "PRESS",
                "availability_topic": availability_topic,
            }
        )
    elif spec.kind is EntityKind.UPDATE:
        # HA Update entity: needs latest_version_topic + installed_version_topic.
        payload.update(
            {
                "state_topic": state_topic,
                "value_template": "{{ value_json.update_available_state | default('off') }}",
                "latest_version_topic": state_topic,
                "latest_version_template": "{{ value_json.update_available_attrs.latest_version | default('') }}",
                "availability_topic": availability_topic,
            }
        )
    else:
        payload.update(
            {
                "state_topic": state_topic,
                "value_template": f"{{{{ value_json.{spec.object_id} }}}}",
                "availability_topic": availability_topic,
            }
        )
        if spec.device_class:
            payload["device_class"] = spec.device_class

    return cfg.discovery_topic(_component_for_kind(spec.kind), uid), payload


def build_discovery_payloads(
    cfg: MqttPublisherConfig, projection: HAStateProjection
) -> list[tuple[str, dict[str, Any]]]:
    """Compute every retained ``…/config`` payload for the given projection."""
    out: list[tuple[str, dict[str, Any]]] = []
    bridge_meta = projection.bridge_meta
    for _player_id, meta in projection.device_meta.items():
        for spec in DEVICE_ENTITIES:
            topic, payload = _payload_for_device_spec(spec, cfg=cfg, meta=meta, bridge_meta=bridge_meta)
            out.append((topic, payload))
    if bridge_meta is not None:
        for spec in BRIDGE_ENTITIES:
            topic, payload = _payload_for_bridge_spec(spec, cfg=cfg, bridge_meta=bridge_meta)
            out.append((topic, payload))
    return out


# ---------------------------------------------------------------------------
# State payload builder
# ---------------------------------------------------------------------------


def _state_value_for_publish(spec: EntitySpec, value: Any) -> Any:
    """Normalise an entity value to its HA wire form."""
    if spec.kind in (EntityKind.BINARY_SENSOR, EntityKind.SWITCH):
        if value is None:
            return spec.payload_off
        return spec.payload_on if bool(value) else spec.payload_off
    return value


def build_device_state_payload(projection: HAStateProjection, player_id: str) -> dict[str, Any]:
    """Consolidated JSON state for a per-device state topic."""
    entities = projection.devices.get(player_id, {})
    out: dict[str, Any] = {}
    spec_index = {s.object_id: s for s in DEVICE_ENTITIES}
    for object_id, state in entities.items():
        spec = spec_index.get(object_id)
        if spec is None:
            continue
        out[object_id] = _state_value_for_publish(spec, state.value)
    return out


def build_bridge_state_payload(projection: HAStateProjection) -> dict[str, Any]:
    out: dict[str, Any] = {}
    spec_index = {s.object_id: s for s in BRIDGE_ENTITIES}
    for object_id, state in projection.bridge.items():
        spec = spec_index.get(object_id)
        if spec is None:
            continue
        if spec.kind is EntityKind.UPDATE:
            # HA's update entity wants ON/OFF for "update available" plus
            # nested attrs for the latest_version template.
            out["update_available_state"] = "ON" if bool(state.value) else "OFF"
            out["update_available_attrs"] = dict(state.attrs)
            continue
        out[object_id] = _state_value_for_publish(spec, state.value)
    return out


# ---------------------------------------------------------------------------
# Publisher (asyncio)
# ---------------------------------------------------------------------------


class HaMqttPublisher:
    """Async publisher task; one instance per running bridge process.

    Construct with closures so the publisher can re-resolve config at
    every reconnect cycle without holding stale references.
    """

    def __init__(
        self,
        *,
        config_provider: Callable[[], MqttPublisherConfig | None],
        projection_provider: Callable[[], HAStateProjection],
        dispatcher,  # services.ha_command_dispatcher.HaCommandDispatcher
        event_subscribe: Callable[[Callable[[Any], None]], Callable[[], None]],
        heartbeat_seconds: float = 30.0,
        backoff_initial: float = 1.0,
        backoff_max: float = 60.0,
    ) -> None:
        self._config_provider = config_provider
        self._projection_provider = projection_provider
        self._dispatcher = dispatcher
        self._event_subscribe = event_subscribe
        self._heartbeat_seconds = heartbeat_seconds
        self._backoff_initial = backoff_initial
        self._backoff_max = backoff_max

        self._stop_event = asyncio.Event()
        self._dirty_event = asyncio.Event()
        self._unsubscribe: Callable[[], None] | None = None
        self._task: asyncio.Task | None = None
        self._client: Any = None  # aiomqtt.Client when connected
        self._last_projection: HAStateProjection | None = None

        # Diagnostics (read by the web UI status panel).
        self.state: str = "idle"
        self.last_error: str | None = None
        self.connected_broker: str | None = None
        self.discovery_payload_count: int = 0
        self.last_event_at: str | None = None
        self.published_messages: int = 0

    # -- lifecycle ----------------------------------------------------

    def start(self) -> asyncio.Task:
        if self._task is not None and not self._task.done():
            return self._task
        self._stop_event.clear()
        # Subscribe synchronously so we don't lose events between start()
        # and the first time the run loop reaches the await.
        self._unsubscribe = self._event_subscribe(self._on_internal_event)
        self._task = asyncio.create_task(self._run(), name="ha_mqtt_publisher")
        return self._task

    async def stop(self) -> None:
        self._stop_event.set()
        self._dirty_event.set()
        if self._unsubscribe is not None:
            try:
                self._unsubscribe()
            except Exception:  # pragma: no cover
                pass
            self._unsubscribe = None
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except (TimeoutError, asyncio.CancelledError):
                self._task.cancel()
        self._task = None
        self._client = None
        self.state = "stopped"

    # -- internal events bridge --------------------------------------

    def _on_internal_event(self, event: Any) -> None:
        """Sync callback from internal_events.publish — flag the loop dirty.

        Intentionally tiny: the publish loop owns asyncio context, this
        callback fires from arbitrary threads.  We flip an asyncio.Event
        through the running loop in a thread-safe way.
        """
        loop = self._loop_or_none()
        if loop is None:
            return
        try:
            loop.call_soon_threadsafe(self._dirty_event.set)
            self.last_event_at = getattr(event, "at", None)
        except RuntimeError:
            pass

    def _loop_or_none(self) -> asyncio.AbstractEventLoop | None:
        try:
            return asyncio.get_running_loop()
        except RuntimeError:
            try:
                # Fall back to the bridge's main loop.
                from sendspin_bridge.services.lifecycle import bridge_runtime_state

                return bridge_runtime_state.get_main_loop()
            except Exception:
                return None

    # -- main loop ---------------------------------------------------

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        backoff = self._backoff_initial
        while not self._stop_event.is_set():
            # ``_config_provider`` reads config.json and, in add-on mode with
            # broker=auto, does a blocking Supervisor HTTP call — run it off
            # the loop so it can't stall device IPC on every reconnect cycle.
            cfg = await loop.run_in_executor(None, self._config_provider)
            if cfg is None:
                self.state = "disabled"
                # Wait for either stop or a config change; the
                # orchestrator pokes us via stop()+start() on enable.
                await asyncio.sleep(2.0)
                continue
            try:
                self.state = "connecting"
                logger.info("HA MQTT: connecting to %s:%s", cfg.host, cfg.port)
                await self._serve(cfg)
                backoff = self._backoff_initial
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.state = "error"
                self.last_error = str(exc)
                logger.warning("HA MQTT publisher error: %s — reconnect in %.1fs", exc, backoff)
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=backoff)
                    if self._stop_event.is_set():
                        break
                except TimeoutError:
                    pass
                backoff = min(backoff * 2.0, self._backoff_max)
        self.state = "stopped"

    async def _serve(self, cfg: MqttPublisherConfig) -> None:
        try:
            import aiomqtt
        except ImportError as exc:
            raise RuntimeError("aiomqtt is required for the HA MQTT publisher") from exc

        will = aiomqtt.Will(
            topic=cfg.availability_topic_bridge(),
            payload="offline",
            qos=1,
            retain=True,
        )

        client = aiomqtt.Client(
            hostname=cfg.host,
            port=cfg.port,
            username=cfg.username or None,
            password=cfg.password or None,
            identifier=cfg.client_id,
            tls_params=aiomqtt.TLSParameters() if cfg.tls else None,
            will=will,
            timeout=10,
        )
        # Pre-flight TCP probe with asyncio-native sockets — paho's
        # ``client.connect()`` runs via ``loop.run_in_executor`` and
        # ignores task cancellation, so ``asyncio.timeout`` around
        # ``__aenter__`` would cancel the await but leave the executor
        # thread blocked in ``socket.connect()`` for the OS-level SYN
        # retry budget (~127 s on Linux).  Repeated retries against an
        # unreachable broker would slowly accumulate stuck executor
        # threads and starve the default threadpool.
        # ``asyncio.open_connection`` uses non-blocking sockets driven by
        # the event loop, so ``wait_for`` cancels it cleanly.  We probe,
        # close immediately, then hand off to aiomqtt — by which point
        # the broker is known reachable and paho's connect returns
        # quickly.  The ``asyncio.timeout`` around ``__aenter__`` is
        # kept as a defence in depth for slow CONNACK on a healthy TCP.
        try:
            _reader, _writer = await asyncio.wait_for(
                asyncio.open_connection(cfg.host, cfg.port),
                timeout=_CONNECT_TIMEOUT_S,
            )
            _writer.close()
            with suppress(Exception):
                await _writer.wait_closed()
        except (TimeoutError, OSError) as exc:
            raise OSError(f"HA MQTT: broker {cfg.host}:{cfg.port} unreachable: {exc}") from exc
        async with asyncio.timeout(_CONNECT_TIMEOUT_S):
            await client.__aenter__()
        try:
            self._client = client
            self.connected_broker = f"{cfg.host}:{cfg.port}"
            self.state = "connected"
            self.last_error = None
            logger.info("HA MQTT: connected to %s:%s", cfg.host, cfg.port)

            tasks: list[asyncio.Task[Any]] = []
            try:
                await self._on_connect(client, cfg)

                cmd_task = asyncio.create_task(self._command_loop(client, cfg), name="ha_mqtt_cmd")
                pub_task = asyncio.create_task(self._publish_loop(client, cfg), name="ha_mqtt_pub")
                stop_task = asyncio.create_task(self._stop_event.wait(), name="ha_mqtt_stop")
                tasks = [cmd_task, pub_task, stop_task]
                # Wake on whichever happens first: graceful stop, command-loop
                # death, or publish-loop death.  A worker task that dies because
                # the broker dropped the connection (e.g. WiFi / NAT timeout
                # mid-session) needs to surface as an exception so ``_run``
                # logs it and reconnects with backoff — otherwise we'd silently
                # block in ``stop_event.wait()`` while the connection is dead.
                done, _pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in done:
                    if t is stop_task:
                        continue
                    task_exc = t.exception()
                    if task_exc is not None:
                        raise task_exc
            finally:
                # Flush 'offline' before closing if we can.
                try:
                    await client.publish(cfg.availability_topic_bridge(), "offline", qos=1, retain=True)
                except Exception:  # pragma: no cover
                    pass
                for t in tasks:
                    t.cancel()
                for t in tasks:
                    try:
                        await t
                    except (asyncio.CancelledError, Exception):
                        pass
        finally:
            self._client = None
            self.state = "disconnected"
            try:
                await client.__aexit__(None, None, None)
            except Exception:  # pragma: no cover
                pass

    # -- on-connect publish ------------------------------------------

    async def _on_connect(self, client, cfg: MqttPublisherConfig) -> None:
        # Subscribe to command topics first so we don't miss commands
        # arriving in response to discovery.
        await client.subscribe(f"{cfg.state_topic_root}/+/cmd/+", qos=1)
        await client.subscribe(f"{cfg.state_topic_root}/bridge/cmd/+", qos=1)

        # Publish bridge availability.
        await client.publish(cfg.availability_topic_bridge(), "online", qos=1, retain=True)

        projection = self._projection_provider()
        await self._publish_full_state(client, cfg, projection)
        self._last_projection = projection
        self._dirty_event.clear()

    async def _publish_full_state(self, client, cfg: MqttPublisherConfig, projection: HAStateProjection) -> None:
        # Discovery payloads (retained — survives broker restarts).
        payloads = build_discovery_payloads(cfg, projection)
        for topic, payload in payloads:
            await client.publish(topic, json.dumps(payload), qos=1, retain=True)
            self.published_messages += 1
        self.discovery_payload_count = len(payloads)

        # Per-device availability — two channels, see EntitySpec.availability_class.
        # The legacy single-channel topic ``sendspin/<pid>/availability`` is
        # also written (mirroring the runtime channel) so HA caches from
        # rc.1-rc.3 that still subscribe to it stay in sync without needing
        # a discovery refresh.
        all_player_ids = set(projection.availability_config) | set(projection.availability_runtime)
        for player_id in all_player_ids:
            runtime_payload = "online" if projection.availability_runtime.get(player_id, False) else "offline"
            await client.publish(
                cfg.availability_topic_device_config(player_id),
                "online" if projection.availability_config.get(player_id, False) else "offline",
                qos=1,
                retain=True,
            )
            await client.publish(
                cfg.availability_topic_device_runtime(player_id),
                runtime_payload,
                qos=1,
                retain=True,
            )
            await client.publish(
                cfg.availability_topic_device(player_id),
                runtime_payload,
                qos=1,
                retain=True,
            )
            await client.publish(
                cfg.state_topic_device(player_id),
                json.dumps(build_device_state_payload(projection, player_id)),
                qos=1,
                retain=True,
            )
            self.published_messages += 4

        # Bridge state.
        await client.publish(
            cfg.state_topic_bridge(),
            json.dumps(build_bridge_state_payload(projection)),
            qos=1,
            retain=True,
        )
        self.published_messages += 1

    # -- delta publish loop ------------------------------------------

    async def _publish_loop(self, client, cfg: MqttPublisherConfig) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._dirty_event.wait(), timeout=self._heartbeat_seconds)
            except TimeoutError:
                # Heartbeat republish — corrects any silent drift since the
                # last delta publication.
                projection = self._projection_provider()
                await self._publish_full_state(client, cfg, projection)
                self._last_projection = projection
                continue
            self._dirty_event.clear()
            if self._stop_event.is_set():
                break
            projection = self._projection_provider()
            delta = compute_delta(self._last_projection, projection)
            await self._publish_delta(client, cfg, projection, delta)
            self._last_projection = projection

    async def _publish_delta(
        self,
        client,
        cfg: MqttPublisherConfig,
        projection: HAStateProjection,
        delta: StateDelta,
    ) -> None:
        # Newly added devices need fresh discovery payloads + initial state.
        if delta.devices_added:
            for topic, payload in build_discovery_payloads(cfg, projection):
                await client.publish(topic, json.dumps(payload), qos=1, retain=True)
                self.published_messages += 1
            self.discovery_payload_count = sum(1 for _ in build_discovery_payloads(cfg, projection))

        for player_id, _entities in delta.devices.items():
            await client.publish(
                cfg.state_topic_device(player_id),
                json.dumps(build_device_state_payload(projection, player_id)),
                qos=1,
                retain=True,
            )
            self.published_messages += 1

        if delta.bridge:
            await client.publish(
                cfg.state_topic_bridge(),
                json.dumps(build_bridge_state_payload(projection)),
                qos=1,
                retain=True,
            )
            self.published_messages += 1

        for player_id, online in delta.availability_runtime_changed.items():
            availability_payload = "online" if online else "offline"
            await client.publish(
                cfg.availability_topic_device_runtime(player_id),
                availability_payload,
                qos=1,
                retain=True,
            )
            # Legacy single-channel topic — mirror the runtime value so HA
            # caches from rc.1-rc.3 still get availability transitions.
            await client.publish(
                cfg.availability_topic_device(player_id),
                availability_payload,
                qos=1,
                retain=True,
            )
            self.published_messages += 2
        for player_id, online in delta.availability_config_changed.items():
            await client.publish(
                cfg.availability_topic_device_config(player_id),
                "online" if online else "offline",
                qos=1,
                retain=True,
            )
            self.published_messages += 1

        if delta.devices_removed:
            # Clear retained config + state for the removed devices so HA
            # cleans up its registry.  Both availability channels go
            # offline (retained) so HA stops showing the entities as
            # available after the discovery clear.
            for player_id in delta.devices_removed:
                for spec in DEVICE_ENTITIES:
                    uid = device_unique_id(player_id, spec)
                    topic = cfg.discovery_topic(_component_for_kind(spec.kind), uid)
                    await client.publish(topic, "", qos=1, retain=True)
                await client.publish(cfg.availability_topic_device_config(player_id), "offline", qos=1, retain=True)
                await client.publish(cfg.availability_topic_device_runtime(player_id), "offline", qos=1, retain=True)
                # Legacy single-channel topic — clear too in case HA had it cached.
                await client.publish(cfg.availability_topic_device(player_id), "offline", qos=1, retain=True)
            self.published_messages += len(delta.devices_removed) * (len(DEVICE_ENTITIES) + 3)

    # -- command subscription loop -----------------------------------

    async def _command_loop(self, client, cfg: MqttPublisherConfig) -> None:
        loop = asyncio.get_running_loop()
        try:
            async for msg in client.messages:
                if self._stop_event.is_set():
                    break
                try:
                    # Run the handler OFF the loop thread.  The dispatcher it
                    # calls schedules a coroutine on this loop and blocks on
                    # ``fut.result()`` (see ``bt_commands._schedule_coroutine``);
                    # running that inline here would freeze the loop that must
                    # execute the coroutine, stalling every device for the whole
                    # command timeout.
                    await loop.run_in_executor(None, self._handle_command, msg, cfg)
                except Exception:  # pragma: no cover
                    logger.exception("HA MQTT command handler raised")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("HA MQTT command loop error: %s", exc)
            raise

    def _handle_command(self, msg, cfg: MqttPublisherConfig) -> None:
        topic = str(msg.topic)
        payload = (
            msg.payload.decode("utf-8", errors="replace")
            if isinstance(msg.payload, (bytes, bytearray))
            else str(msg.payload)
        )
        # Topic shape: <root>/<player_id|bridge>/cmd/<command>
        parts = topic.split("/")
        if len(parts) != 4 or parts[2] != "cmd":
            return
        scope = parts[1]
        command = parts[3]

        # JSON payloads are accepted for typed commands (numbers, selects);
        # bare strings ("ON" / "OFF" / "PRESS" / option names) work too.
        try:
            value: Any = json.loads(payload)
        except (ValueError, TypeError):
            value = payload

        if scope == "bridge":
            self._dispatcher.dispatch_bridge(command, value)
        else:
            self._dispatcher.dispatch_device(scope, command, value)


# ---------------------------------------------------------------------------
# Diagnostics surface (consumed by /api/ha/mqtt/status web UI route)
# ---------------------------------------------------------------------------


def publisher_status(publisher: HaMqttPublisher | None) -> dict[str, Any]:
    if publisher is None:
        return {
            "running": False,
            "state": "idle",
            "broker": None,
            "discovery_payload_count": 0,
            "published_messages": 0,
            "last_error": None,
            "last_event_at": None,
        }
    return {
        "running": publisher.state == "connected",
        "state": publisher.state,
        "broker": publisher.connected_broker,
        "discovery_payload_count": publisher.discovery_payload_count,
        "published_messages": publisher.published_messages,
        "last_error": publisher.last_error,
        "last_event_at": publisher.last_event_at,
    }


__all__ = [
    "HaMqttPublisher",
    "MqttPublisherConfig",
    "build_bridge_state_payload",
    "build_device_state_payload",
    "build_discovery_payloads",
    "publisher_status",
    "resolve_mqtt_config",
]
