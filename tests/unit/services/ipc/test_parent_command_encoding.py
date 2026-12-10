"""The parent sends typed Command objects through ``SendspinClient.send_command``."""

from __future__ import annotations

import asyncio

import pytest

from sendspin_bridge.bridge.client import SendspinClient
from sendspin_bridge.services.ipc.commands import Pause, Reconnect, SetStandby, SetVolume, encode_command


class _RecordingTransport:
    def __init__(self):
        self.sent: list = []

    async def send(self, _proc, cmd):
        self.sent.append(cmd)


@pytest.fixture()
def client():
    cl = SendspinClient.__new__(SendspinClient)
    cl.player_name = "TestSpeaker"
    cl._daemon_proc = object()
    cl._ipc_transport = _RecordingTransport()
    return cl


def test_a_command_object_is_encoded_for_the_wire(client):
    asyncio.run(client.send_command(SetVolume(value=40)))

    cmd = client._ipc_transport.sent[0]
    assert cmd == SetVolume(value=40)
    wire = encode_command(cmd)
    assert wire["cmd"] == "set_volume"
    assert wire["value"] == 40
    assert wire["protocol_version"]


def test_command_ranges_are_applied_before_the_wire(client):
    asyncio.run(client.send_command(Reconnect(delay_s=1.5)))

    wire = encode_command(client._ipc_transport.sent[0])
    assert wire == {
        "cmd": "reconnect",
        "delay": 1.5,
        "protocol_version": wire["protocol_version"],
    }


def test_a_command_without_a_payload_still_encodes(client):
    asyncio.run(client.send_command(SetStandby()))

    wire = encode_command(client._ipc_transport.sent[0])
    assert wire["cmd"] == "set_standby"
    assert wire["sink"] is None


def test_simple_command_passes_through(client):
    asyncio.run(client.send_command(Pause()))

    assert client._ipc_transport.sent[0] == Pause()
