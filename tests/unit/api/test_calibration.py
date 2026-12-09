"""``/calibration``: speaker verification click track."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import sendspin_bridge.application.status as status


class _Speaker:
    player_id = "player-1"
    player_name = "Kitchen"

    def __init__(self, *, sink: bool = True):
        self.sink = sink
        self.actions: list[str] = []

    async def play_calibration_tone(self):
        self.actions.append("tone")
        return self.sink


@pytest.fixture
def speaker(monkeypatch):
    found = _Speaker()
    monkeypatch.setattr(status, "get_device_registry_snapshot", lambda: SimpleNamespace(active_clients=[found]))
    return found


def test_the_click_track_is_a_wav(api_client):
    resp = api_client.get("/api/v1/calibration/tone.wav")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "audio/wav"
    assert resp.content.startswith(b"RIFF")


def test_play_targets_the_selected_device(api_client, speaker, bridge_loop):
    assert api_client.post("/api/v1/calibration/play", json={"device_id": "player-1"}).status_code == 204
    assert speaker.actions == ["tone"]


def test_play_without_a_sink_is_409(api_client, speaker, bridge_loop):
    speaker.sink = False
    resp = api_client.post("/api/v1/calibration/play", json={"device_id": "player-1"})
    assert resp.status_code == 409
    assert resp.json()["code"] == "no_sink"
