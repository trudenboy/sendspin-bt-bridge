"""Deterministic speaker verification chirp PCM generator."""

from __future__ import annotations

import math
import struct


def build_calibration_pcm(*, sample_rate: int = 48000, duration_seconds: int = 8) -> bytes:
    """Build a deterministic stereo chirp with lead-in for suspended sinks."""
    total_frames = sample_rate * duration_seconds
    probe_frames = min(round(sample_rate * 0.35), total_frames)
    lead_in_frames = min(round(sample_rate * 0.75), max(0, total_frames - probe_frames))
    frames = bytearray()
    for index in range(total_frames):
        probe_index = index - lead_in_frames
        if 0 <= probe_index < probe_frames and probe_frames > 1:
            elapsed = probe_index / sample_rate
            probe_duration = probe_frames / sample_rate
            sweep_rate = (3600.0 - 900.0) / probe_duration
            phase = 2 * math.pi * (900.0 * elapsed + 0.5 * sweep_rate * elapsed * elapsed)
            envelope = math.sin(math.pi * probe_index / (probe_frames - 1)) ** 2
            sample = int(24000 * envelope * math.sin(phase))
        else:
            sample = 0
        frames.extend(struct.pack("<hh", sample, sample))
    return bytes(frames)
