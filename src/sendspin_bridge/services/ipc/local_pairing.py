"""Local pairing token HTTP endpoint for Home Assistant add-on auto-pairing (``_ohf_local_pairing@v1``).

Music Assistant's ``LocalAutoPairer`` looks up clients on the Home Assistant
host that advertise the ``_ohf_local_pairing@v1`` application role together with
``_ohf_local_pairing@v1_support: {"port": <int>}`` in ``client/hello``. When
unpaired, MA fetches the ASCII PSK pairing token from
``http://172.30.32.1:<port>/`` and pairs the Noise connection without asking
the operator to transcribe dynamic PINs.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import replace
from typing import Final

logger = logging.getLogger(__name__)

__all__ = [
    "LOCAL_PAIRING_HOST",
    "LOCAL_PAIRING_PORT_RANGE",
    "LOCAL_PAIRING_ROLE",
    "LOCAL_PAIRING_SUPPORT_KEY",
    "LocalPairingServer",
    "install_local_pairing_hello_hook",
]

LOCAL_PAIRING_ROLE: Final = "_ohf_local_pairing@v1"
LOCAL_PAIRING_SUPPORT_KEY: Final = f"{LOCAL_PAIRING_ROLE}_support"
LOCAL_PAIRING_HOST: Final = "172.30.32.1"
LOCAL_PAIRING_PORT_RANGE: Final = range(1024, 65536)

_MAX_REQUEST_BYTES: Final = 4096
_READ_TIMEOUT_S: Final = 2.0


def _http_response(status: str, body: bytes = b"", extra_headers: str = "") -> bytes:
    header = (
        f"HTTP/1.1 {status}\r\n"
        f"Content-Type: text/plain; charset=ascii\r\n"
        f"Content-Length: {len(body)}\r\n"
        f"Cache-Control: no-store\r\n"
        f"Connection: close\r\n"
        f"{extra_headers}"
        f"\r\n"
    )
    return header.encode("ascii") + body


class LocalPairingServer:
    """Ephemeral HTTP server serving a single pairing PSK token on ``GET /``."""

    def __init__(self, token: str, host: str = LOCAL_PAIRING_HOST, port: int = 0) -> None:
        self._token_bytes = token.encode("ascii")
        self._host = host
        self._requested_port = port
        self._server: asyncio.AbstractServer | None = None
        self.port: int = 0

    async def start(self) -> int:
        """Bind and start serving the pairing token, returning the bound port."""
        if self._server is not None:
            return self.port
        self._server = await asyncio.start_server(self._handle_connection, self._host, self._requested_port)
        sockets = self._server.sockets or ()
        if not sockets:
            await self.stop()
            raise OSError(f"LocalPairingServer failed to obtain a listening socket on {self._host}")
        self.port = int(sockets[0].getsockname()[1])
        logger.debug("Local pairing token server listening on %s:%d", self._host, self.port)
        return self.port

    async def stop(self) -> None:
        """Stop listening and release the bound socket."""
        server = self._server
        self._server = None
        self.port = 0
        if server is None:
            return
        server.close()
        with contextlib.suppress(Exception):
            await server.wait_closed()

    async def _handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=_READ_TIMEOUT_S)
        except asyncio.LimitOverrunError:
            writer.write(_http_response("431 Request Header Fields Too Large"))
            with contextlib.suppress(Exception):
                await writer.drain()
            writer.close()
            return
        except (asyncio.IncompleteReadError, TimeoutError, OSError):
            writer.close()
            return

        try:
            if len(raw) > _MAX_REQUEST_BYTES:
                writer.write(_http_response("431 Request Header Fields Too Large"))
            else:
                first_line = raw.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
                parts = first_line.split()
                method = parts[0].upper() if len(parts) >= 1 else ""
                path = parts[1].split("?", 1)[0] if len(parts) >= 2 else ""
                if method != "GET":
                    writer.write(_http_response("405 Method Not Allowed", extra_headers="Allow: GET\r\n"))
                elif path != "/":
                    writer.write(_http_response("404 Not Found"))
                else:
                    writer.write(_http_response("200 OK", self._token_bytes))
            with contextlib.suppress(Exception):
                await writer.drain()
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()


_HOOK_MARKER = "_sendspin_bridge_local_pairing_hooked"


def install_local_pairing_hello_hook() -> bool:
    """Wrap ``SendspinConnection._build_client_hello`` to advertise ``_ohf_local_pairing@v1`` when enabled.

    Idempotent; gracefully returns ``False`` if the upstream internal method shape changes.
    """
    try:
        from aiosendspin.client.connection import SendspinConnection
    except Exception:
        return False

    orig = getattr(SendspinConnection, "_build_client_hello", None)
    if not callable(orig):
        return False
    if getattr(orig, _HOOK_MARKER, False):
        return True

    async def _wrapped_build_client_hello(conn_self):
        hello = await orig(conn_self)
        client = getattr(conn_self, "_client", None)
        port = getattr(client, "_local_pairing_port", None)
        if type(port) is not int or port not in LOCAL_PAIRING_PORT_RANGE:
            return hello
        payload = hello.payload
        roles = list(payload.supported_roles)
        if LOCAL_PAIRING_ROLE not in roles:
            roles.append(LOCAL_PAIRING_ROLE)
        app_objects = dict(getattr(payload, "application_objects", None) or {})
        app_objects[LOCAL_PAIRING_SUPPORT_KEY] = {"port": port}
        return replace(hello, payload=replace(payload, supported_roles=roles, application_objects=app_objects))

    setattr(_wrapped_build_client_hello, _HOOK_MARKER, True)
    SendspinConnection._build_client_hello = _wrapped_build_client_hello  # type: ignore[method-assign]
    return True
