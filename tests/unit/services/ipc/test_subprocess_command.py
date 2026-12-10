from __future__ import annotations

import asyncio

import pytest

from sendspin_bridge.services.ipc.commands import SetStaticDelayMs, Stop
from sendspin_bridge.services.ipc.ipc_protocol import IPC_PROTOCOL_VERSION
from sendspin_bridge.services.ipc.transport import SubprocessIpcAdapter


class _FakeStdin:
    def __init__(self):
        self.writes: list[bytes] = []

    def write(self, data: bytes) -> None:
        self.writes.append(data)

    async def drain(self) -> None:
        await asyncio.sleep(0)


class _FakeProc:
    def __init__(self, stdin):
        self.stdin = stdin
        self.returncode = None


@pytest.mark.asyncio
async def test_send_wraps_commands_with_protocol_version():
    adapter = SubprocessIpcAdapter()
    stdin = _FakeStdin()

    await adapter.send(_FakeProc(stdin), Stop())

    assert stdin.writes == [f'{{"cmd": "stop", "protocol_version": {IPC_PROTOCOL_VERSION}}}\n'.encode()]


@pytest.mark.asyncio
async def test_send_ignores_missing_or_exited_proc():
    adapter = SubprocessIpcAdapter()
    stdin = _FakeStdin()
    proc = _FakeProc(stdin)
    proc.returncode = 1

    await adapter.send(None, Stop())
    await adapter.send(proc, Stop())

    assert stdin.writes == []


@pytest.mark.asyncio
async def test_send_raises_ipc_error_when_write_fails():
    """A live proc whose stdin write throws must surface :class:`IPCError`
    so transactional callers (``apply_hot_config``) can decide whether to
    commit parent-state."""
    from sendspin_bridge.bridge.exceptions import IPCError

    class _ExplodingStdin:
        def write(self, data):
            raise BrokenPipeError("simulated broken pipe")

        async def drain(self):  # pragma: no cover — never reached
            return None

    adapter = SubprocessIpcAdapter()
    proc = _FakeProc(_ExplodingStdin())

    with pytest.raises(IPCError):
        await adapter.send(proc, SetStaticDelayMs(value=100))


@pytest.mark.asyncio
async def test_send_does_not_raise_for_dead_proc():
    """``send`` is a best-effort no-op for a missing or already-exited proc."""
    from sendspin_bridge.bridge.exceptions import IPCError

    adapter = SubprocessIpcAdapter()
    dead = _FakeProc(_FakeStdin())
    dead.returncode = 0  # subprocess exited cleanly

    await adapter.send(None, SetStaticDelayMs(value=100))
    await adapter.send(dead, SetStaticDelayMs(value=100))

    assert IPCError.__name__ == "IPCError"
