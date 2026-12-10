"""Typed parent↔daemon IPC transport adapter."""

from __future__ import annotations

import json
import logging
from typing import Any, Protocol

from sendspin_bridge.bridge.exceptions import IPCError
from sendspin_bridge.services.ipc.commands import Command, encode_command

__all__ = ["CommandTransport", "SubprocessIpcAdapter"]


class CommandTransport(Protocol):
    """Port for delivering a typed parent command to a daemon process."""

    async def send(self, proc: Any, command: Command) -> None: ...


class SubprocessIpcAdapter:
    """Serialize typed ``Command`` values over a daemon subprocess's stdin pipe."""

    def __init__(self, *, logger_: logging.Logger | None = None):
        self._logger = logger_ or logging.getLogger(__name__)

    async def send(self, proc: Any, command: Command) -> None:
        """Encode and write *command* to *proc*'s stdin if the subprocess is alive.

        Returns silently when ``proc`` is missing or has already exited (an
        expected race between an ``is_running()`` check and sending). Raises
        :class:`IPCError` when writing or draining on a live process fails.
        """
        stdin = proc.stdin if proc else None
        if proc and stdin and proc.returncode is None:
            try:
                envelope = encode_command(command)
                stdin.write((json.dumps(envelope) + "\n").encode())
                await stdin.drain()
            except Exception as exc:
                self._logger.debug("Could not send subprocess command %s: %s", type(command).__name__, exc)
                raise IPCError(f"failed to send {type(command).__name__}: {exc}") from exc
