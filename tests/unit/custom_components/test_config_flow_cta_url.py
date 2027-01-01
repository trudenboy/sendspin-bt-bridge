"""Tests for ``_resolve_user_facing_url`` — the CTA-link helper.

When the bridge runs as an HAOS addon, HA Core's zeroconf discovery
hands the custom_component a Supervisor-internal host like
``172.30.32.1:62144``.  That URL is reachable from HA Core but NOT
from the operator's browser, so a CTA-link in the config-flow
dialog with that URL would 404.

The helper must translate Supervisor-internal hosts to the addon's
HA Frontend ingress URL (``/api/hassio_ingress/<token>/``), which IS
user-reachable.  Standalone deployments advertise their real LAN IP
via mDNS, so ``http://host:port/`` works without translation.

The custom_component package's ``__init__.py`` imports the
homeassistant runtime, which isn't available in the bridge test env,
so we load ``config_flow`` directly via importlib.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _load_config_flow():
    """Load ``config_flow.py`` standalone.

    Stub every external runtime the file imports at top so we don't
    drag HA Core into the bridge test env.
    """
    # Create stub modules for HA + voluptuous imports.  Parents need
    # ``__path__`` to be treated as packages — without it
    # ``from homeassistant.helpers.aiohttp_client import …`` raises
    # ``ModuleNotFoundError: 'homeassistant' is not a package`` even
    # though the child modules are pre-populated in ``sys.modules``.
    package_names = {
        "homeassistant",
        "homeassistant.helpers",
        "homeassistant.helpers.service_info",
    }
    for mod_name in (
        "homeassistant",
        "homeassistant.config_entries",
        "homeassistant.helpers",
        "homeassistant.helpers.aiohttp_client",
        "homeassistant.helpers.network",
        "homeassistant.helpers.service_info",
        "homeassistant.helpers.service_info.zeroconf",
        "voluptuous",
    ):
        if mod_name not in sys.modules:
            mod = types.ModuleType(mod_name)
            if mod_name in package_names:
                mod.__path__ = []
            sys.modules[mod_name] = mod
    sys.modules["homeassistant.config_entries"].ConfigFlow = type(
        "ConfigFlow", (), {"__init_subclass__": classmethod(lambda cls, **k: None)}
    )
    sys.modules["homeassistant.config_entries"].ConfigFlowResult = dict
    sys.modules["homeassistant.helpers.aiohttp_client"].async_get_clientsession = MagicMock()

    class _NoURLAvailableError(Exception):
        pass

    sys.modules["homeassistant.helpers.network"].NoURLAvailableError = _NoURLAvailableError
    sys.modules["homeassistant.helpers.network"].get_url = MagicMock(side_effect=_NoURLAvailableError)
    # voluptuous: only ``Schema``, ``Required``, ``Optional`` are referenced.
    vol = sys.modules["voluptuous"]
    vol.Schema = lambda x: x
    vol.Required = lambda x: x
    vol.Optional = lambda *a, **k: a[0] if a else None

    # Stub the .const module that config_flow imports relatively.
    const_path = ROOT / "custom_components" / "sendspin_bridge" / "const.py"
    spec = importlib.util.spec_from_file_location("cc_const_test", const_path)
    const_mod = importlib.util.module_from_spec(spec)
    sys.modules["cc_const_test"] = const_mod
    spec.loader.exec_module(const_mod)

    # Build a fake ``custom_components.sendspin_bridge`` package whose
    # ``.const`` resolves to the stub above.
    pkg = types.ModuleType("cf_test_pkg")
    pkg.__path__ = []
    pkg.const = const_mod
    sys.modules["cf_test_pkg"] = pkg
    sys.modules["cf_test_pkg.const"] = const_mod

    # Read the file, rewrite the relative import to point at our pkg,
    # exec it.  Simpler than dancing with importlib for relative imports.
    path = ROOT / "custom_components" / "sendspin_bridge" / "config_flow.py"
    src = path.read_text(encoding="utf-8").replace("from .const", "from cf_test_pkg.const")
    spec = importlib.util.spec_from_loader("cf_test_module", loader=None)
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(path)
    sys.modules["cf_test_module"] = module
    exec(compile(src, str(path), "exec"), module.__dict__)
    return module


_cf = _load_config_flow()
_resolve_user_facing_url = _cf._resolve_user_facing_url


class _FakeResponse:
    def __init__(self, status: int, payload: dict):
        self.status = status
        self._payload = payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def json(self):
        return self._payload


class _FakeSession:
    """Supervisor mock: only /addons/<slug>/info returns ingress details."""

    def __init__(self, payload: dict, status: int = 200):
        self._payload = payload
        self._status = status
        self.calls: list[str] = []
        self.modern = False
        self.addons = self
        self.removed: set[str] = set()

    @property
    def entries(self):
        return self._payload.get("data", {}).get("addons", []) or []

    def get(self, url, **_):
        self.calls.append(url)
        if self.modern:
            raise AssertionError("deprecated direct Supervisor request")
        prefix = "http://supervisor/addons"
        if url == prefix:
            addons = [{"slug": addon["slug"], "name": addon["slug"], "state": "started"} for addon in self.entries]
            return _FakeResponse(self._status, {"data": {"addons": addons}} if self._payload else {})
        for addon in self.entries:
            if url == f"{prefix}/{addon['slug']}/info":
                if addon["slug"] in self.removed:
                    return _FakeResponse(404, {})
                return _FakeResponse(self._status, {"data": addon})
        raise AssertionError(f"unexpected Supervisor request: {url}")

    async def list(self):
        self.calls.append("http://supervisor/addons")
        if self._status != 200:
            raise SupervisorError("Supervisor unavailable")
        return [types.SimpleNamespace(slug=addon["slug"]) for addon in self.entries]

    async def addon_info(self, slug):
        self.calls.append(f"http://supervisor/addons/{slug}/info")
        if slug in self.removed:
            raise SupervisorNotFoundError("not installed")
        addon = next(addon for addon in self.entries if addon["slug"] == slug)
        return types.SimpleNamespace(
            ingress_port=addon.get("ingress_port"),
            ingress_url=addon.get("ingress_url"),
        )


class SupervisorError(Exception):
    pass


class SupervisorNotFoundError(SupervisorError):
    pass


@pytest.fixture(autouse=True, params=["client", "legacy"])
def supervisor_mode(request, monkeypatch):
    monkeypatch.delenv("SUPERVISOR_SOCKET", raising=False)
    state = types.SimpleNamespace(session=None)
    components = types.ModuleType("homeassistant.components")
    components.__path__ = []
    hassio = types.ModuleType("homeassistant.components.hassio")
    if request.param == "client":

        def get_client(hass):
            assert state.session is not None
            return state.session

        hassio.get_supervisor_client = get_client
    components.hassio = hassio
    library = types.ModuleType("aiohasupervisor")
    library.SupervisorError = SupervisorError
    monkeypatch.setitem(sys.modules, "aiohasupervisor", library)
    monkeypatch.setitem(sys.modules, "homeassistant.components", components)
    monkeypatch.setitem(sys.modules, "homeassistant.components.hassio", hassio)

    original = _FakeSession.__init__

    def init(self, payload, status=200):
        original(self, payload, status)
        self.modern = request.param == "client"
        state.session = self

    monkeypatch.setattr(_FakeSession, "__init__", init)
    return request.param


# ---------------------------------------------------------------------------
# Standalone path — host is a real LAN IP, no Supervisor lookup needed.
# ---------------------------------------------------------------------------


def test_lan_host_returns_plain_http_url(monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    hass = MagicMock()
    url = asyncio.run(_resolve_user_facing_url(hass, "192.168.10.10", 8080))
    assert url == "http://192.168.10.10:8080/"


def test_lan_host_with_https_keeps_scheme(monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    hass = MagicMock()
    url = asyncio.run(_resolve_user_facing_url(hass, "bridge.local", 8443, use_https=True))
    assert url == "https://bridge.local:8443/"


def test_supervisor_token_present_but_lan_host_skips_lookup(monkeypatch):
    """No Supervisor lookup for an off-network host even on HAOS."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession({})
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    url = asyncio.run(_resolve_user_facing_url(hass, "10.0.0.5", 8080))
    assert url == "http://10.0.0.5:8080/"
    # Supervisor was NOT queried.
    assert session.calls == []


def test_172_30_outside_hassio_subnet_skips_lookup(monkeypatch):
    """``172.30.x.x`` is a /16 — only the ``172.30.32.0/23`` slice is
    the hassio Docker network.  Hosts elsewhere in the /16 must NOT
    trigger the Supervisor lookup (would cost a 5s timeout in the
    common case where Supervisor isn't reachable)."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession({})
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    for outside_host in ("172.30.0.5", "172.30.31.255", "172.30.34.1", "172.30.255.1"):
        url = asyncio.run(_resolve_user_facing_url(hass, outside_host, 8080))
        assert url == f"http://{outside_host}:8080/"
    assert session.calls == []


def test_mdns_host_on_haos_resolves_to_ingress_url(monkeypatch):
    """HA's zeroconf sometimes hands the SRV target back unresolved
    instead of an A-record IP — the bridge addon advertises itself
    as ``sendspin-bridge-XXX.local`` and HA Core may not resolve it
    to the underlying ``172.30.32.x`` IP before invoking the
    config_flow.  When ``SUPERVISOR_TOKEN`` is present (we're on
    HAOS), we must still attempt the Supervisor lookup so the CTA
    points at the absolute ingress URL instead of the bare ``.local``
    hostname (which the operator's browser usually can't reach).

    Regression for the production prod report on v2.66.14:
    ``Open http://sendspin-bridge-af367d852d7d.local:62144/`` rendered
    in the HACS pair form on a HAOS addon."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession(
        {
            "data": {
                "addons": [
                    {
                        "slug": "85b1ecde_sendspin_bt_bridge",
                        "ingress_port": 62144,
                        "ingress_url": "/api/hassio_ingress/abc/",
                    },
                ]
            }
        }
    )
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    monkeypatch.setattr(_cf, "get_url", lambda h, **kw: "https://ha.example.com/")
    url = asyncio.run(_resolve_user_facing_url(hass, "sendspin-bridge-af367d852d7d.local", 62144))
    assert url == "https://ha.example.com/api/hassio_ingress/abc/"
    assert session.calls == [
        "http://supervisor/addons",
        "http://supervisor/addons/85b1ecde_sendspin_bt_bridge/info",
    ]


def test_mdns_host_on_haos_no_matching_addon_returns_empty(monkeypatch):
    """If the Supervisor lookup runs but no addon matches our port,
    return empty so the caller drops the broken markdown link.

    Why empty rather than the literal ``http://<mdns>.local:<port>/``
    fallback: the operator's browser usually can't resolve ``.local``
    hostnames + the supervisor-internal ingress port — that's exactly
    the v2.66.14 production prod report (``Open
    http://sendspin-bridge-af367d852d7d.local:62144/`` 404'd in the
    HACS pair form).  Better no link than a broken link."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession({"data": {"addons": []}})
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    url = asyncio.run(_resolve_user_facing_url(hass, "bridge.local", 8080))
    assert url == ""
    assert session.calls == ["http://supervisor/addons"]


def test_lan_ip_outside_hassio_net_still_skips_lookup(monkeypatch):
    """LAN IPs are clearly not addons — skip the round-trip."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession({})
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    url = asyncio.run(_resolve_user_facing_url(hass, "192.168.10.10", 8080))
    assert url == "http://192.168.10.10:8080/"
    assert session.calls == []


# ---------------------------------------------------------------------------
# HAOS path — Supervisor-internal host, swap for ingress URL.
# ---------------------------------------------------------------------------


def test_supervisor_host_maps_to_ingress_url(monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession(
        {
            "data": {
                "addons": [
                    {
                        "slug": "core_mosquitto",
                        "ingress_port": 1883,
                        "ingress_url": "/api/hassio_ingress/m_token/",
                    },
                    {
                        "slug": "85b1ecde_sendspin_bt_bridge",
                        "ingress_port": 62144,
                        "ingress_url": "/api/hassio_ingress/W9Jplf4BZFm8PGkdTnP4l5K_xMmq490UFnlopJ_bbjU/",
                    },
                ]
            }
        }
    )
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    url = asyncio.run(_resolve_user_facing_url(hass, "172.30.32.1", 62144))
    assert url == "/api/hassio_ingress/W9Jplf4BZFm8PGkdTnP4l5K_xMmq490UFnlopJ_bbjU/"
    assert session.calls == [
        "http://supervisor/addons",
        "http://supervisor/addons/core_mosquitto/info",
        "http://supervisor/addons/85b1ecde_sendspin_bt_bridge/info",
    ]


def test_supervisor_host_returns_empty_when_addon_not_found(monkeypatch):
    """Discovered host is on hassio network but no addon matches the
    port — return empty so the caller drops the broken markdown link.

    Plain ``http://172.30.32.1:62144/`` would 404 in the operator's
    browser (172.30.32/23 is supervisor-internal), so empty is the
    safer answer here too."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession({"data": {"addons": [{"slug": "other", "ingress_port": 99}]}})
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    url = asyncio.run(_resolve_user_facing_url(hass, "172.30.32.1", 62144))
    assert url == ""


def test_supervisor_query_failure_returns_empty(monkeypatch):
    """Supervisor unreachable / non-200 — same outcome: drop the link
    instead of rendering a broken supervisor-internal URL."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession({}, status=502)
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    url = asyncio.run(_resolve_user_facing_url(hass, "172.30.32.1", 62144))
    assert url == ""


def test_supervisor_returns_malformed_addon_entry(monkeypatch):
    """Defensive parse — a non-numeric ``ingress_port`` in the addon
    list must not crash the form, the entry is just skipped."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession(
        {
            "data": {
                "addons": [
                    # Malformed entries that would have crashed the
                    # earlier ``int(addon.get("ingress_port") or 0)``.
                    {"slug": "weird", "ingress_port": "not-a-number"},
                    {"slug": "weirder", "ingress_port": [62144]},
                    {"slug": "weirdest", "ingress_port": None},
                    # The real bridge entry is still resolved.
                    {
                        "slug": "85b1ecde_sendspin_bt_bridge",
                        "ingress_port": 62144,
                        "ingress_url": "/api/hassio_ingress/abc/",
                    },
                ]
            }
        }
    )
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    url = asyncio.run(_resolve_user_facing_url(hass, "172.30.32.1", 62144))
    assert url == "/api/hassio_ingress/abc/"


# ---------------------------------------------------------------------------
# When HA Frontend URL is configured, prepend it so the markdown link in
# the form description shows the operator's actual HA hostname instead of
# a bare ingress path.
# ---------------------------------------------------------------------------


def test_supervisor_host_with_ha_frontend_url_returns_absolute(monkeypatch):
    """``get_url(hass)`` succeeds → absolute URL with HA hostname."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession(
        {
            "data": {
                "addons": [
                    {
                        "slug": "85b1ecde_sendspin_bt_bridge",
                        "ingress_port": 62144,
                        "ingress_url": "/api/hassio_ingress/abc123/",
                    },
                ]
            }
        }
    )
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    monkeypatch.setattr(_cf, "get_url", lambda h, **kw: "https://ha.example.com/")
    url = asyncio.run(_resolve_user_facing_url(hass, "172.30.32.1", 62144))
    assert url == "https://ha.example.com/api/hassio_ingress/abc123/"


def test_supervisor_host_no_ha_url_falls_back_to_path_only(monkeypatch):
    """``get_url`` raises NoURLAvailableError → return path-only ingress."""
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    hass = MagicMock()
    session = _FakeSession(
        {
            "data": {
                "addons": [
                    {
                        "slug": "85b1ecde_sendspin_bt_bridge",
                        "ingress_port": 62144,
                        "ingress_url": "/api/hassio_ingress/abc123/",
                    },
                ]
            }
        }
    )
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)

    def _raise(*_a, **_k):
        raise _cf.NoURLAvailableError

    monkeypatch.setattr(_cf, "get_url", _raise)
    url = asyncio.run(_resolve_user_facing_url(hass, "172.30.32.1", 62144))
    assert url == "/api/hassio_ingress/abc123/"


# ---------------------------------------------------------------------------
# Standalone with mDNS hostname — prefer the friendly hostname over the IP.
# ---------------------------------------------------------------------------


def test_lan_host_prefers_mdns_display_host(monkeypatch):
    """``display_host`` (from zeroconf SRV target) wins over raw IP."""
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    hass = MagicMock()
    url = asyncio.run(_resolve_user_facing_url(hass, "192.168.10.10", 8080, display_host="bridge-7af3.local"))
    assert url == "http://bridge-7af3.local:8080/"


def test_lan_host_display_host_none_keeps_ip(monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    hass = MagicMock()
    url = asyncio.run(_resolve_user_facing_url(hass, "192.168.10.10", 8080, display_host=None))
    assert url == "http://192.168.10.10:8080/"


# ---------------------------------------------------------------------------
# _validate_token error handling (#19): a timeout or a non-JSON / malformed
# body must yield (False, None), never propagate and crash the config flow.
# ---------------------------------------------------------------------------


class _JsonRaisingResponse:
    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def json(self):
        raise ValueError("malformed JSON body")


class _JsonRaisingSession:
    def get(self, *_a, **_k):
        return _JsonRaisingResponse()


class _TimeoutSession:
    def get(self, *_a, **_k):
        raise TimeoutError("connect timed out")


def test_removed_addon_does_not_hide_the_bridge(monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    session = _FakeSession(
        {
            "data": {
                "addons": [
                    {"slug": "removed", "ingress_port": 62144, "ingress_url": "/api/hassio_ingress/old/"},
                    {
                        "slug": "85b1ecde_sendspin_bt_bridge",
                        "ingress_port": 62144,
                        "ingress_url": "/api/hassio_ingress/abc/",
                    },
                ]
            }
        }
    )
    session.removed.add("removed")
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    monkeypatch.setattr(_cf, "get_url", lambda h, **kw: "https://ha.example.com")
    url = asyncio.run(_resolve_user_facing_url(MagicMock(), "172.30.32.1", 62144))
    assert url == "https://ha.example.com/api/hassio_ingress/abc/"


def test_supervisor_socket_without_token(monkeypatch, supervisor_mode):
    if supervisor_mode != "client":
        pytest.skip("older Home Assistant versions have no Supervisor socket")
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    monkeypatch.setenv("SUPERVISOR_SOCKET", "/run/supervisor.sock")
    session = _FakeSession(
        {
            "data": {
                "addons": [
                    {
                        "slug": "local_sendspin_bt_bridge",
                        "ingress_port": 62144,
                        "ingress_url": "/api/hassio_ingress/abc/",
                    }
                ]
            }
        }
    )
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda h: session)
    monkeypatch.setattr(_cf, "get_url", lambda h, **kw: "https://ha.example.com")
    url = asyncio.run(_resolve_user_facing_url(MagicMock(), "172.30.32.1", 62144))
    assert url == "https://ha.example.com/api/hassio_ingress/abc/"


def test_validate_token_handles_non_json_body(monkeypatch):
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda _hass: _JsonRaisingSession())
    ok, projection = asyncio.run(_cf._validate_token(MagicMock(), "192.168.1.10", 8080, "tok"))
    assert ok is False
    assert projection is None


def test_validate_token_handles_timeout(monkeypatch):
    monkeypatch.setattr(_cf, "async_get_clientsession", lambda _hass: _TimeoutSession())
    ok, projection = asyncio.run(_cf._validate_token(MagicMock(), "192.168.1.10", 8080, "tok"))
    assert ok is False
    assert projection is None
