"""The HA-integration REST surface: ``/api/v1/ha-integration`` and the compat ``/api/ha/state``."""

from __future__ import annotations

import json
import sys

import pytest


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Flask test client with the HA blueprint mounted."""
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path))
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "BRIDGE_NAME": "TestBridge",
                "players": [],
                "AUTH_TOKENS": [],
            }
        )
    )

    import sendspin_bridge.config as config

    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_file)

    # Drop stubs from prior tests, if any.
    for mod_name in (
        "sendspin_bridge.application.ha_integration",
        "sendspin_bridge.application.diagnostics",
    ):
        if mod_name in sys.modules and getattr(sys.modules[mod_name], "__file__", None) is None:
            sys.modules.pop(mod_name)

    from tests.support.api_client import make_client

    yield make_client()


# ---------------------------------------------------------------------------
# /api/ha/state
# ---------------------------------------------------------------------------


def test_ha_state_returns_projection(client, monkeypatch):
    """With no devices configured the projection still returns a sane
    bridge slice.  HA's coordinator can use this as its initial bootstrap."""
    resp = client.get("/api/ha/state")
    assert resp.status_code == 200
    body = resp.json()
    assert "devices" in body
    assert "bridge" in body
    assert "availability" in body
    # No devices configured → empty mapping, but the schema must still be present.
    assert body["devices"] == {}


def test_ha_state_handles_internal_errors_gracefully(client, monkeypatch):
    """A failure in projection building must not blow up the response."""
    import sendspin_bridge.application.ha_integration as M

    monkeypatch.setattr(
        M,
        "_build_projection_for_request",
        lambda: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    resp = client.get("/api/ha/state")
    assert resp.status_code == 500
    body = resp.json()
    assert "error" in body


# ---------------------------------------------------------------------------
# /api/ha/mqtt/probe
# ---------------------------------------------------------------------------


def test_mqtt_probe_returns_not_found_when_no_supervisor_and_no_ma(client, monkeypatch):
    """No Supervisor *and* no MA URL — probe really has nothing to suggest."""
    monkeypatch.setattr("sendspin_bridge.services.ha.ha_addon.get_mqtt_addon_credentials", lambda: None)
    # ``load_config`` is imported lazily inside the route — patch the
    # source module so any call resolves to our stub.
    monkeypatch.setattr("sendspin_bridge.config.load_config", lambda: {"MA_API_URL": ""})
    resp = client.post("/api/v1/ha-integration/mqtt/probe")
    assert resp.status_code == 200
    body = resp.json()
    assert body["found"] is False
    assert body["source"] is None
    assert "hint" in body
    # Hint must NOT say "install Mosquitto" — that was the misleading
    # message in v2.66.11 that confused harryfine on the forum.
    assert "Install" not in body["hint"]
    assert "Music Assistant" in body["hint"]


def test_mqtt_probe_falls_back_to_ma_url_when_no_supervisor(client, monkeypatch):
    """Standalone bridge with a configured MA URL — derive a suggested
    broker host so the operator only has to enter Mosquitto credentials,
    not the host (the v2.66.11 harryfine workflow on the forum).
    """
    monkeypatch.setattr("sendspin_bridge.services.ha.ha_addon.get_mqtt_addon_credentials", lambda: None)
    monkeypatch.setattr(
        "sendspin_bridge.config.load_config",
        lambda: {"MA_API_URL": "http://192.168.10.10:8095"},
    )
    resp = client.post("/api/v1/ha-integration/mqtt/probe")
    assert resp.status_code == 200
    body = resp.json()
    assert body["found"] is True
    assert body["source"] == "ma_url"
    assert body["host"] == "192.168.10.10"
    assert body["port"] == 1883
    assert body["password_present"] is False
    assert "Music Assistant" in body["hint"]


def test_mqtt_probe_masks_password(client, monkeypatch):
    monkeypatch.setattr(
        "sendspin_bridge.services.ha.ha_addon.get_mqtt_addon_credentials",
        lambda: {
            "host": "core-mosquitto",
            "port": 1883,
            "username": "addons",
            "password": "supersecret",
            "ssl": False,
        },
    )
    resp = client.post("/api/v1/ha-integration/mqtt/probe")
    body = resp.json()
    assert body["found"] is True
    assert body["host"] == "core-mosquitto"
    assert body["password_present"] is True
    assert "password" not in body  # plaintext NEVER in response
    assert "supersecret" not in json.dumps(body)


# ---------------------------------------------------------------------------
# /api/ha/mosquitto/status — Mosquitto add-on install state
# ---------------------------------------------------------------------------


def test_mosquitto_status_outside_ha_addon(client, monkeypatch):
    """No SUPERVISOR_TOKEN → ``available=False`` so the UI hides the banner.

    The other fields stay populated with safe defaults so the UI doesn't
    have to special-case the response shape."""
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    resp = client.get("/api/v1/ha-integration/mosquitto")
    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is False
    assert body["installed"] is False
    assert body["started"] is False
    assert body["slug"] == "core_mosquitto"
    assert "my.home-assistant.io" in body["install_url"]


def test_mosquitto_status_inside_ha_addon_not_installed(client, monkeypatch):
    """Supervisor returns no info → installed=False, install_url present."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "stub-token")
    monkeypatch.setattr("sendspin_bridge.services.ha.ha_addon.get_supervisor_addon_info", lambda *a, **kw: None)
    resp = client.get("/api/v1/ha-integration/mosquitto")
    body = resp.json()
    assert body["available"] is True
    assert body["installed"] is False
    assert body["started"] is False
    assert body["install_url"]


def test_mosquitto_status_inside_ha_addon_started(client, monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "stub-token")
    monkeypatch.setattr(
        "sendspin_bridge.services.ha.ha_addon.get_supervisor_addon_info",
        lambda *a, **kw: {"slug": "core_mosquitto", "state": "started", "version": "6.4.1"},
    )
    resp = client.get("/api/v1/ha-integration/mosquitto")
    body = resp.json()
    assert body["available"] is True
    assert body["installed"] is True
    assert body["started"] is True


def test_mosquitto_status_inside_ha_addon_stopped(client, monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "stub-token")
    monkeypatch.setattr(
        "sendspin_bridge.services.ha.ha_addon.get_supervisor_addon_info",
        lambda *a, **kw: {"slug": "core_mosquitto", "state": "stopped", "version": "6.4.1"},
    )
    resp = client.get("/api/v1/ha-integration/mosquitto")
    body = resp.json()
    assert body["available"] is True
    assert body["installed"] is True
    assert body["started"] is False


# ---------------------------------------------------------------------------
# /api/ha/mqtt/status
# ---------------------------------------------------------------------------


def test_mqtt_status_when_no_publisher(client, monkeypatch):
    """When the lifecycle holder is uninitialised, status is "idle"."""
    monkeypatch.setattr("sendspin_bridge.services.ha.ha_integration_lifecycle.get_default_lifecycle", lambda: None)
    resp = client.get("/api/v1/ha-integration/mqtt")
    assert resp.status_code == 200
    body = resp.json()
    assert body["running"] is False
    assert body["state"] == "idle"


# ---------------------------------------------------------------------------
# /api/ha/rest/probe — auto-detected advertise host/port
# ---------------------------------------------------------------------------


def test_rest_probe_returns_resolved_host(client, monkeypatch):
    """Happy path: gethostbyname resolves to a LAN IP, web_port comes
    back from resolve_web_port."""
    monkeypatch.setattr(
        "sendspin_bridge.services.ipc.bridge_mdns.socket.gethostbyname",
        lambda *_a, **_kw: "192.168.10.10",
    )
    monkeypatch.setattr("sendspin_bridge.config.resolve_web_port", lambda: 8080)
    resp = client.post("/api/v1/ha-integration/rest/probe")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["host"] == "192.168.10.10"
    assert body["port"] == 8080
    assert body["source"] == "hostname"


def test_rest_probe_falls_back_when_hostname_resolves_to_zero(client, monkeypatch):
    """Hostname lookup fails AND the UDP-socket trick fails → 0.0.0.0
    fallback marked as ``source="fallback"`` so the UI hint can warn
    the operator."""
    import socket as _socket

    def _raise_gai(*_a, **_kw):
        raise _socket.gaierror("no hostname")

    monkeypatch.setattr("sendspin_bridge.services.ipc.bridge_mdns.socket.gethostbyname", _raise_gai)
    monkeypatch.setattr("sendspin_bridge.config.resolve_web_port", lambda: 8080)

    class _FailingUdpSocket:
        def connect(self, *_a, **_kw):
            raise OSError("network unreachable")

        def getsockname(self):
            return ("0.0.0.0", 0)

        def close(self):
            pass

    monkeypatch.setattr(
        "sendspin_bridge.services.ipc.bridge_mdns.socket.socket",
        lambda *_a, **_kw: _FailingUdpSocket(),
    )
    # socket.socket is patched process-wide, which the test client's own
    # event loop needs — ask the use case directly.
    from sendspin_bridge.application.ha_integration import rest_probe

    body = rest_probe()
    assert body["ok"] is True
    assert body["host"] == "0.0.0.0"
    assert body["source"] == "fallback"


def test_rest_probe_falls_back_to_zero_when_loopback_and_udp_trick_fails(client, monkeypatch):
    """Hostname lookup returns the Debian/Ubuntu ``127.0.1.1`` loopback
    alias AND the UDP-getsockname fallback fails (offline / unusual
    routing) → must return ``0.0.0.0`` with ``source="fallback"``.

    Regression guard: an earlier version returned the loopback
    candidate as a "last resort" — but ``/api/ha/rest/probe`` then
    classified it as ``source="hostname"`` and the operator UI would
    show "auto-detected 127.0.1.1", which is exactly the bug the
    loopback filter was added to prevent.
    """

    monkeypatch.setattr(
        "sendspin_bridge.services.ipc.bridge_mdns.socket.gethostbyname",
        lambda *_a, **_kw: "127.0.1.1",
    )
    monkeypatch.setattr("sendspin_bridge.config.resolve_web_port", lambda: 8080)

    class _FailingUdpSocket:
        def connect(self, *_a, **_kw):
            raise OSError("network unreachable")

        def getsockname(self):
            return ("0.0.0.0", 0)

        def close(self):
            pass

    monkeypatch.setattr(
        "sendspin_bridge.services.ipc.bridge_mdns.socket.socket",
        lambda *_a, **_kw: _FailingUdpSocket(),
    )
    # socket.socket is patched process-wide, which the test client's own
    # event loop needs — ask the use case directly.
    from sendspin_bridge.application.ha_integration import rest_probe

    body = rest_probe()
    assert body["ok"] is True
    assert body["host"] == "0.0.0.0"
    assert body["source"] == "fallback"


def test_rest_probe_filters_loopback_via_udp_trick(client, monkeypatch):
    """``gethostbyname`` returns ``127.0.1.1`` (Debian/Ubuntu /etc/hosts
    quirk) → fall back to UDP-getsockname trick to discover the real
    LAN IP.  This is the exact bug reported on Proxmox VM 105."""
    monkeypatch.setattr(
        "sendspin_bridge.services.ipc.bridge_mdns.socket.gethostbyname",
        lambda *_a, **_kw: "127.0.1.1",
    )
    monkeypatch.setattr("sendspin_bridge.config.resolve_web_port", lambda: 8080)

    class _FakeUdpSocket:
        def connect(self, *_a, **_kw):
            pass

        def getsockname(self):
            return ("192.168.10.105", 12345)

        def close(self):
            pass

    monkeypatch.setattr(
        "sendspin_bridge.services.ipc.bridge_mdns.socket.socket",
        lambda *_a, **_kw: _FakeUdpSocket(),
    )
    # socket.socket is patched process-wide, which the test client's own
    # event loop needs — ask the use case directly.
    from sendspin_bridge.application.ha_integration import rest_probe

    body = rest_probe()
    assert body["ok"] is True
    assert body["host"] == "192.168.10.105"
    assert body["source"] == "hostname"


# ---------------------------------------------------------------------------
# /api/ha/custom_component/status — HACS integration heuristic
# ---------------------------------------------------------------------------


def test_custom_component_status_no_tokens_means_not_installed(client, monkeypatch):
    """A bridge that has never paired with a custom_component reports
    ``installed=False`` so the UI surfaces the install prompt."""
    monkeypatch.setattr(
        "sendspin_bridge.config.load_config",
        lambda: {"AUTH_TOKENS": []},
    )
    resp = client.get("/api/v1/ha-integration/custom-component")
    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is True
    assert body["installed"] is False
    assert body["started"] is False
    assert body["last_seen"] is None
    assert "hacs_repository" in body["install_url"]


def test_custom_component_status_token_present_means_installed(client, monkeypatch):
    """At least one issued token (even if never used) tells us the
    integration paired at least once → ``installed=True``."""
    monkeypatch.setattr(
        "sendspin_bridge.config.load_config",
        lambda: {"AUTH_TOKENS": [{"id": "abc", "label": "ha", "last_used": None}]},
    )
    resp = client.get("/api/v1/ha-integration/custom-component")
    body = resp.json()
    assert body["installed"] is True
    assert body["started"] is False
    assert body["last_seen"] is None


def test_custom_component_status_recent_use_means_started(client, monkeypatch):
    """A token used within the active-window threshold flags the
    integration as currently connected."""
    from datetime import UTC, datetime, timedelta

    recent = (datetime.now(tz=UTC) - timedelta(minutes=5)).isoformat()
    monkeypatch.setattr(
        "sendspin_bridge.config.load_config",
        lambda: {"AUTH_TOKENS": [{"id": "abc", "label": "ha", "last_used": recent}]},
    )
    resp = client.get("/api/v1/ha-integration/custom-component")
    body = resp.json()
    assert body["installed"] is True
    assert body["started"] is True
    assert body["last_seen"] == recent


def test_custom_component_status_stale_use_means_idle(client, monkeypatch):
    """A token used long ago surfaces as ``installed=True, started=False``
    so the UI tells the operator the integration paired but isn't
    currently active — different remediation than "never paired"."""
    from datetime import UTC, datetime, timedelta

    stale = (datetime.now(tz=UTC) - timedelta(days=7)).isoformat()
    monkeypatch.setattr(
        "sendspin_bridge.config.load_config",
        lambda: {"AUTH_TOKENS": [{"id": "abc", "label": "ha", "last_used": stale}]},
    )
    resp = client.get("/api/v1/ha-integration/custom-component")
    body = resp.json()
    assert body["installed"] is True
    assert body["started"] is False
    assert body["last_seen"] == stale


def test_custom_component_status_recently_paired_within_window(client, monkeypatch):
    """A token issued within the last 15 min flags ``recently_paired=True``
    even if HA's coordinator hasn't called the bridge yet
    (``last_used`` still null).  This drives the friendly "Pairing
    detected — finish in HA → Devices & Services" hint instead of the
    alarming "paired before but isn't currently active"."""
    from datetime import UTC, datetime, timedelta

    just_now = (datetime.now(tz=UTC) - timedelta(minutes=2)).isoformat()
    monkeypatch.setattr(
        "sendspin_bridge.config.load_config",
        lambda: {
            "AUTH_TOKENS": [
                {"id": "abc", "label": "ha", "created": just_now, "last_used": None},
            ]
        },
    )
    resp = client.get("/api/v1/ha-integration/custom-component")
    body = resp.json()
    assert body["installed"] is True
    assert body["started"] is False
    assert body["recently_paired"] is True
    assert body["last_seen"] is None


def test_custom_component_status_recently_paired_expires_after_window(client, monkeypatch):
    """Once a token is older than 15 min and still hasn't been used,
    ``recently_paired`` flips back to False so the UI escalates from
    "Pairing detected" to "paired before but isn't currently active"."""
    from datetime import UTC, datetime, timedelta

    aged = (datetime.now(tz=UTC) - timedelta(minutes=20)).isoformat()
    monkeypatch.setattr(
        "sendspin_bridge.config.load_config",
        lambda: {
            "AUTH_TOKENS": [
                {"id": "abc", "label": "ha", "created": aged, "last_used": None},
            ]
        },
    )
    resp = client.get("/api/v1/ha-integration/custom-component")
    body = resp.json()
    assert body["installed"] is True
    assert body["recently_paired"] is False


def test_custom_component_status_recently_paired_handles_invalid_timestamp(client, monkeypatch):
    """A malformed ``created`` timestamp must not crash the heuristic —
    silently fall back to ``recently_paired=False`` so the UI still
    renders something sensible."""
    monkeypatch.setattr(
        "sendspin_bridge.config.load_config",
        lambda: {
            "AUTH_TOKENS": [
                {"id": "abc", "label": "ha", "created": "not-a-timestamp", "last_used": None},
            ]
        },
    )
    resp = client.get("/api/v1/ha-integration/custom-component")
    body = resp.json()
    assert body["installed"] is True
    assert body["recently_paired"] is False


# ---------------------------------------------------------------------------
# /api/ha/mqtt/test — pre-save broker reachability + auth check
# ---------------------------------------------------------------------------


def _patch_open_connection_ok(monkeypatch):
    """Make ``asyncio.open_connection`` succeed with a stub stream pair."""

    class _StubWriter:
        def close(self):
            return None

        async def wait_closed(self):
            return None

    async def _ok(host, port):
        del host, port
        return object(), _StubWriter()

    import asyncio

    monkeypatch.setattr(asyncio, "open_connection", _ok)


def _patch_aiomqtt_client(monkeypatch, *, raise_on_enter=None):
    """Replace ``aiomqtt.Client`` with a stub that succeeds (or raises)."""

    class _StubClient:
        def __init__(self, **kwargs):
            del kwargs

        async def __aenter__(self):
            if raise_on_enter is not None:
                raise raise_on_enter
            return self

        async def __aexit__(self, *_):
            return None

    import aiomqtt

    monkeypatch.setattr(aiomqtt, "Client", _StubClient)
    monkeypatch.setattr(aiomqtt, "Will", lambda **kw: type("Will", (), kw)())
    monkeypatch.setattr(aiomqtt, "TLSParameters", lambda: object())


def test_mqtt_test_rejects_a_missing_host(client):
    resp = client.post("/api/v1/ha-integration/mqtt/test", json={})
    assert resp.status_code == 422
    assert [e["loc"][-1] for e in resp.json()["errors"]] == ["host"]


def test_mqtt_test_rejects_an_invalid_port(client):
    resp = client.post("/api/v1/ha-integration/mqtt/test", json={"host": "broker.local", "port": 99999})
    assert resp.status_code == 422
    assert [e["loc"][-1] for e in resp.json()["errors"]] == ["port"]


def test_mqtt_test_succeeds_when_broker_reachable(client, monkeypatch):
    _patch_open_connection_ok(monkeypatch)
    _patch_aiomqtt_client(monkeypatch)
    resp = client.post(
        "/api/v1/ha-integration/mqtt/test",
        json={"host": "broker.local", "port": 1883, "username": "u", "password": "p"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert "elapsed_ms" in body


def test_mqtt_test_surfaces_tcp_timeout_as_error(client, monkeypatch):
    """Pre-flight TCP probe must surface unreachable broker as an
    OSError/TimeoutError with a structured error_class so the UI can
    render it inline.  Closes Copilot follow-up on the executor-leak fix."""
    import asyncio

    async def _hang(host, port):
        del host, port
        raise TimeoutError("simulated broker drop")

    monkeypatch.setattr(asyncio, "open_connection", _hang)
    resp = client.post("/api/v1/ha-integration/mqtt/test", json={"host": "does.not.exist", "port": 1883})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is False
    assert body["error_class"] == "TimeoutError"
    assert "unreachable" in body["error"].lower()


def test_mqtt_test_surfaces_mqtt_auth_failure(client, monkeypatch):
    """A reachable broker that rejects auth must surface as a non-ok
    result with the aiomqtt-raised error class."""
    _patch_open_connection_ok(monkeypatch)

    class _AuthError(Exception):
        pass

    _patch_aiomqtt_client(monkeypatch, raise_on_enter=_AuthError("not authorised"))
    resp = client.post(
        "/api/v1/ha-integration/mqtt/test",
        json={"host": "broker.local", "port": 1883, "username": "u", "password": "wrong"},
    )
    body = resp.json()
    assert body["ok"] is False
    assert body["error_class"] == "_AuthError"
    assert "not authorised" in body["error"]


def test_mqtt_test_resolves_redacted_password_from_saved_config(client, monkeypatch, tmp_path):
    """When the form sends ``***REDACTED***`` (the wire-protocol marker
    for "password unchanged"), the test endpoint must look up the actual
    password from saved config so editing host without retyping the
    password works.  Captured by patching the stub Client to record the
    constructor arg."""
    captured: dict[str, object] = {}

    class _CapturingClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

    import aiomqtt

    _patch_open_connection_ok(monkeypatch)
    monkeypatch.setattr(aiomqtt, "Client", _CapturingClient)
    monkeypatch.setattr(aiomqtt, "TLSParameters", lambda: object())

    # Override config to seed a saved password.
    cfg_payload = {
        "BRIDGE_NAME": "TestBridge",
        "players": [],
        "AUTH_TOKENS": [],
        "HA_INTEGRATION": {
            "enabled": True,
            "mode": "mqtt",
            "mqtt": {"broker": "broker.local", "port": 1883, "username": "u", "password": "saved-pw"},
        },
    }

    def _fake_load_config():
        return cfg_payload

    monkeypatch.setattr("sendspin_bridge.config.load_config", _fake_load_config)

    resp = client.post(
        "/api/v1/ha-integration/mqtt/test",
        json={
            "host": "broker.local",
            "port": 1883,
            "username": "u",
            "password": "***REDACTED***",
        },
    )
    body = resp.json()
    assert body["ok"] is True
    assert captured["password"] == "saved-pw"


# ---------------------------------------------------------------------------
# /api/ha/mdns/status
# ---------------------------------------------------------------------------


def test_mdns_status_when_not_advertised(client, monkeypatch):
    monkeypatch.setattr("sendspin_bridge.services.ipc.bridge_mdns.get_default_advertiser", lambda: None)
    resp = client.get("/api/v1/ha-integration/mdns")
    assert resp.status_code == 200
    body = resp.json()
    assert body["advertised"] is False


def test_mdns_status_when_advertised(client, monkeypatch):
    from sendspin_bridge.services.ipc.bridge_mdns import BridgeMdnsAdvertiser, MdnsAdvertisement

    adv = BridgeMdnsAdvertiser(bridge_name="X", version="2.65.0", web_port=8080, ingress_active=False)
    adv._advertisement = MdnsAdvertisement(
        service_name="sendspin-bridge-abc._sendspin-bridge._tcp.local.",
        host_id="abc",
        port=8080,
        txt_records={"version": "2.65.0", "auth": "bearer"},
    )
    monkeypatch.setattr("sendspin_bridge.services.ipc.bridge_mdns.get_default_advertiser", lambda: adv)
    resp = client.get("/api/v1/ha-integration/mdns")
    body = resp.json()
    assert body["advertised"] is True
    assert body["host_id"] == "abc"
    assert body["txt_records"]["auth"] == "bearer"


# ---------------------------------------------------------------------------
# /api/status/events SSE (compat for the HA integration)
# ---------------------------------------------------------------------------


def test_status_events_streams_typed_events_until_its_lifetime(client, monkeypatch):
    """The stream opens with ``ready``, carries ``event:<type>`` records and
    ends with ``expired`` so the integration reconnects."""
    import threading
    import time

    import sendspin_bridge.api.routers.compat_ha as compat
    from sendspin_bridge.services.diagnostics.device_events import (
        get_internal_event_publisher,
        publish_internal_event,
    )

    # Room to subscribe before the stream closes on a loaded runner.
    monkeypatch.setattr(compat, "_EVENT_SSE_MAX_LIFETIME", 4.0)
    publisher = get_internal_event_publisher()
    baseline = len(publisher._subscribers)

    def _publish_soon():
        # Publish once the stream has subscribed, not after a fixed delay.
        deadline = time.monotonic() + 3.0
        while len(publisher._subscribers) <= baseline and time.monotonic() < deadline:
            time.sleep(0.01)
        publish_internal_event(
            event_type="device.connected", category="device", subject_id="kitchen", payload={"rssi": -60}
        )

    threading.Thread(target=_publish_soon, daemon=True).start()
    resp = client.get("/api/status/events")

    assert resp.status_code == 200
    assert resp.headers["Content-Type"].startswith("text/event-stream")
    assert resp.headers["Cache-Control"] == "no-cache, no-transform"
    assert resp.headers["Content-Encoding"] == "identity"
    body = resp.text
    assert "event: ready" in body
    assert "event: device.connected" in body
    assert '"subject_id": "kitchen"' in body
    assert body.rstrip().endswith('data: {"expired": true}')


def test_status_events_sets_no_hop_by_hop_headers(client, monkeypatch):
    """Proxies (and the old waitress server) refuse hop-by-hop headers set by the app."""
    import sendspin_bridge.api.routers.compat_ha as compat

    monkeypatch.setattr(compat, "_EVENT_SSE_MAX_LIFETIME", 0)
    resp = client.get("/api/status/events")
    for forbidden in ("Connection", "Keep-Alive", "Proxy-Authenticate", "TE", "Trailer", "Upgrade"):
        assert forbidden not in resp.headers


# ---------------------------------------------------------------------------
# /api/ha/mqtt/test — redacted-password handling must not exfiltrate the
# saved broker credential to a different host.
# ---------------------------------------------------------------------------


def _seed_saved_mqtt(monkeypatch, *, broker: str, port: int, password: str) -> None:
    """Point ``load_config`` at a config carrying a saved MQTT broker."""
    monkeypatch.setattr(
        "sendspin_bridge.config.load_config",
        lambda: {
            "HA_INTEGRATION": {
                "mode": "mqtt",
                "mqtt": {"broker": broker, "port": port, "password": password},
            }
        },
    )


def _capture_probe_password(monkeypatch):
    """Replace the async broker probe with a stub recording the password."""
    import sendspin_bridge.application.ha_integration as M

    seen: dict[str, object] = {}

    async def _stub(host, port, username, password, tls):
        seen["host"] = host
        seen["port"] = port
        seen["password"] = password
        return {"ok": True, "elapsed_ms": 1}

    monkeypatch.setattr(M, "_probe_mqtt_broker", _stub)
    return seen


def test_mqtt_test_does_not_leak_saved_password_to_foreign_host(client, monkeypatch):
    """An authed request that submits the ``***REDACTED***`` marker for a
    *different* broker host must NOT transmit the saved password — that is
    a credential-exfiltration vector."""
    _seed_saved_mqtt(monkeypatch, broker="saved-broker.local", port=1883, password="s3cret")
    seen = _capture_probe_password(monkeypatch)

    resp = client.post(
        "/api/v1/ha-integration/mqtt/test",
        json={"host": "attacker.example.com", "port": 1883, "password": "***REDACTED***"},
    )
    assert resp.status_code == 200
    assert seen["password"] == "", "saved broker password leaked to a foreign host"


def test_mqtt_test_does_not_leak_saved_password_on_port_mismatch(client, monkeypatch):
    """Same host but a different port is still a different broker target —
    the saved password must not be handed over."""
    _seed_saved_mqtt(monkeypatch, broker="saved-broker.local", port=1883, password="s3cret")
    seen = _capture_probe_password(monkeypatch)

    resp = client.post(
        "/api/v1/ha-integration/mqtt/test",
        json={"host": "saved-broker.local", "port": 8883, "password": "***REDACTED***"},
    )
    assert resp.status_code == 200
    assert seen["password"] == ""


def test_mqtt_test_resolves_saved_password_for_matching_broker(client, monkeypatch):
    """The convenience path still works: re-testing the *same* broker with
    the redacted marker resolves the saved password so the operator need
    not retype it."""
    _seed_saved_mqtt(monkeypatch, broker="saved-broker.local", port=1883, password="s3cret")
    seen = _capture_probe_password(monkeypatch)

    resp = client.post(
        "/api/v1/ha-integration/mqtt/test",
        json={"host": "saved-broker.local", "port": 1883, "password": "***REDACTED***"},
    )
    assert resp.status_code == 200
    assert seen["password"] == "s3cret"


def test_mqtt_test_matches_broker_with_embedded_port(client, monkeypatch):
    """A saved ``host:port`` broker string matches a submission whose host
    and port equal the embedded values."""
    _seed_saved_mqtt(monkeypatch, broker="saved-broker.local:8883", port=1883, password="s3cret")
    seen = _capture_probe_password(monkeypatch)

    resp = client.post(
        "/api/v1/ha-integration/mqtt/test",
        json={"host": "saved-broker.local", "port": 8883, "password": "***REDACTED***"},
    )
    assert resp.status_code == 200
    assert seen["password"] == "s3cret"
