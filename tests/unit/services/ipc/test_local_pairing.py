"""Tests for HA add-on local auto-pairing (``_ohf_local_pairing@v1``) and multichannel persistence."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from aiosendspin.client.connection import SendspinConnection
from aiosendspin.models.core import ClientHelloMessage, ClientHelloPayload
from aiosendspin.models.player import MultichannelGroup
from aiosendspin.models.types import SpeakerChannel
from aiosendspin.noise.keys import Identity
from aiosendspin.noise.pairing_token import PSKPairingToken, decode_psk_token, encode_psk_token
from aiosendspin.noise.trust_store import FileClientPairingStore, generate_psk

from sendspin_bridge.services.ipc.bridge_daemon import BridgeDaemon, DaemonArgs
from sendspin_bridge.services.ipc.local_pairing import (
    LOCAL_PAIRING_ROLE,
    LOCAL_PAIRING_SUPPORT_KEY,
    LocalPairingServer,
    install_local_pairing_hello_hook,
)


async def _raw_http_request(port: int, request_line: str) -> tuple[bytes, bytes]:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    try:
        writer.write(f"{request_line}\r\nHost: 127.0.0.1\r\n\r\n".encode("ascii"))
        await writer.drain()
        raw = await asyncio.wait_for(reader.read(), timeout=3.0)
        head, _, body = raw.partition(b"\r\n\r\n")
        return head, body
    finally:
        writer.close()


@pytest.mark.asyncio
async def test_local_pairing_server_serves_token_on_get_root_and_rejects_other_requests():
    psk = generate_psk()
    peer_id = Identity.generate().peer_id
    token = encode_psk_token(PSKPairingToken(client_id=peer_id, pairing_psk=psk))
    server = LocalPairingServer(token, host="127.0.0.1")
    port = await server.start()
    try:
        assert 1024 <= port <= 65535

        head, body = await _raw_http_request(port, "GET / HTTP/1.1")
        assert head.startswith(b"HTTP/1.1 200 OK")
        decoded = decode_psk_token(body.decode("ascii"))
        assert decoded.client_id == peer_id
        assert decoded.pairing_psk == psk

        head404, _ = await _raw_http_request(port, "GET /other HTTP/1.1")
        assert head404.startswith(b"HTTP/1.1 404 Not Found")

        head405, _ = await _raw_http_request(port, "POST / HTTP/1.1")
        assert head405.startswith(b"HTTP/1.1 405 Method Not Allowed")
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_local_pairing_hello_hook_injects_role_and_port(monkeypatch):
    async def _fake_build(self):
        return ClientHelloMessage(
            payload=ClientHelloPayload(
                name="Living Room",
                supported_roles=["player@v1"],
            )
        )

    monkeypatch.setattr(SendspinConnection, "_build_client_hello", _fake_build)
    assert install_local_pairing_hello_hook() is True
    # Idempotent second install does not double-wrap or fail.
    assert install_local_pairing_hello_hook() is True

    conn_with_port = SimpleNamespace(_client=SimpleNamespace(_local_pairing_port=41234))
    hello = await SendspinConnection._build_client_hello(conn_with_port)  # type: ignore[arg-type]
    assert LOCAL_PAIRING_ROLE in hello.payload.supported_roles
    assert hello.payload.application_objects[LOCAL_PAIRING_SUPPORT_KEY] == {"port": 41234}

    conn_without_port = SimpleNamespace(_client=SimpleNamespace())
    plain = await SendspinConnection._build_client_hello(conn_without_port)  # type: ignore[arg-type]
    assert LOCAL_PAIRING_ROLE not in plain.payload.supported_roles


@pytest.mark.asyncio
async def test_bridge_daemon_local_pairing_starts_serves_and_stops_when_paired(tmp_path):
    store_path = tmp_path / "pairing.json"
    identity_path = tmp_path / "identity.key"
    args = DaemonArgs(
        client_id="dev-1",
        client_name="Living Room",
        identity_path=str(identity_path),
        pairing_store_path=str(store_path),
        require_pairing=True,
        local_pairing_enabled=True,
        local_pairing_host="127.0.0.1",
    )
    status: dict = {}
    d = BridgeDaemon(args=args, status=status, bluetooth_sink_name=None)
    await d._load_identity_and_pairing_store()
    try:
        assert d._local_pairing_server is not None
        assert d._identity is not None
        port = d._local_pairing_server.port
        assert port > 0
        head, body = await _raw_http_request(port, "GET / HTTP/1.1")
        assert head.startswith(b"HTTP/1.1 200 OK")
        decoded = decode_psk_token(body.decode("ascii"))
        assert decoded.client_id == d._identity.peer_id

        # Simulate completed pairing and verify the server tears down cleanly.
        d._pairing_store = SimpleNamespace(
            list_records=lambda: asyncio.sleep(0, result=[SimpleNamespace(server_id="ma-server-1")])
        )
        await d._refresh_pairing_state()
        assert status["pairing_state"] == "paired"
        assert d._local_pairing_server is None
    finally:
        await d._stop_local_pairing_server()
        store = await FileClientPairingStore.open(store_path) if store_path.exists() else None
        assert store is not None


def test_multichannel_group_persists_across_daemon_restarts(tmp_path, monkeypatch):
    mc_path = tmp_path / "multichannel" / "dev-1.json"
    args = DaemonArgs(
        client_id="dev-1",
        client_name="Living Room",
        multichannel_group_path=str(mc_path),
    )
    status: dict = {}
    d1 = BridgeDaemon(args=args, status=status, bluetooth_sink_name=None)
    d1._on_multichannel_group_update(
        SimpleNamespace(
            id="pair-1",
            name="Living Pair",
            speakers=[SimpleNamespace(channel=SpeakerChannel.FRONT_LEFT)],
        )
    )
    assert mc_path.exists()

    # Respawned daemon reads the persisted multichannel group and passes it into SendspinClient.
    captured: dict = {}

    class _FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)
            self.output_delay_ms = 0.0

        def add_group_update_listener(self, cb): ...
        def add_metadata_listener(self, cb): ...
        def add_controller_state_listener(self, cb): ...
        def add_disconnect_listener(self, cb): ...
        def add_server_command_listener(self, cb): ...

    import aiosendspin.client as ac

    monkeypatch.setattr(ac, "SendspinClient", _FakeClient)
    status2: dict = {}
    d2 = BridgeDaemon(args=args, status=status2, bluetooth_sink_name=None)
    assert status2["multichannel_group"] == {
        "id": "pair-1",
        "name": "Living Pair",
        "channels": ["front_left"],
    }
    d2._create_client(0.0)
    assert isinstance(captured["multichannel_group"], MultichannelGroup)
    assert captured["multichannel_group"].id == "pair-1"
    assert [s.channel for s in captured["multichannel_group"].speakers] == ["front_left"]

    # Server clearing multichannel group deletes the persisted sidecar.
    d2._on_multichannel_group_update(None)
    assert not mc_path.exists()
