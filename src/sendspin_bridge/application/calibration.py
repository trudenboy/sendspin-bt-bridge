"""Speaker test click track playback."""

from __future__ import annotations

import io
import logging
import wave

from sendspin_bridge.application.errors import UseCaseError
from sendspin_bridge.application.runtime import run_on_loop
from sendspin_bridge.application.status import find_client
from sendspin_bridge.services.audio.latency_calibration import build_calibration_pcm

logger = logging.getLogger(__name__)


def tone_wav() -> bytes:
    """A deterministic 8 s click track (48 kHz stereo)."""
    sample_rate = 48000
    frames = build_calibration_pcm(sample_rate=sample_rate, duration_seconds=8)
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(frames)
    return output.getvalue()


def play_tone(device_id: str) -> None:
    """Play the click track straight through one speaker's sink."""
    client = find_client(device_id)
    try:
        played = bool(run_on_loop(client.play_calibration_tone(), timeout=12.0, description="Calibration tone"))
    except UseCaseError:
        raise
    except Exception as exc:
        logger.exception("Calibration tone playback failed")
        raise UseCaseError(503, "playback_failed", "Calibration tone playback failed") from exc
    if not played:
        raise UseCaseError(409, "no_sink", "Audio output is unavailable")
