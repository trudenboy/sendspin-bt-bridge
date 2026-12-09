"""Click-track test helper: chirp pairs every 2 s whose gap encodes the click index in a 10 s cycle."""

from __future__ import annotations

import math
import struct

from sendspin_bridge.services.bluetooth.a2dp_air_fold import (
    CHIRP_F0,
    CHIRP_F1,
    CHIRP_MS,
    CYCLE_CLICKS,
    CYCLE_S,
    GAP_BASE_MS,
    GAP_STEP_MS,
    LEAD_IN_S,
    PERIOD_S,
    gap_ms,
)

SAMPLE_RATE = 48000
DURATION_S = 180
PEAK = 0.5

__all__ = [
    "CHIRP_F0",
    "CHIRP_F1",
    "CHIRP_MS",
    "CYCLE_CLICKS",
    "CYCLE_S",
    "DURATION_S",
    "GAP_BASE_MS",
    "GAP_STEP_MS",
    "LEAD_IN_S",
    "PEAK",
    "PERIOD_S",
    "SAMPLE_RATE",
    "chirp",
    "click_times",
    "gap_ms",
    "render_pcm",
]


def chirp(sample_rate: int) -> list[float]:
    n = max(2, round(sample_rate * CHIRP_MS / 1000))
    dur = n / sample_rate
    rate = (CHIRP_F1 - CHIRP_F0) / dur
    out = []
    for i in range(n):
        t = i / sample_rate
        window = 0.5 - 0.5 * math.cos(2 * math.pi * i / (n - 1))
        out.append(window * math.sin(2 * math.pi * (CHIRP_F0 * t + 0.5 * rate * t * t)))
    return out


def click_times(duration_s: float = DURATION_S) -> list[tuple[float, int]]:
    times: list[tuple[float, int]] = []
    t, k = LEAD_IN_S, 0
    while t + PERIOD_S / 2 <= duration_s:
        times.append((t, k))
        t += PERIOD_S
        k = (k + 1) % CYCLE_CLICKS
    return times


def _sample(v: float) -> int:
    return int(max(-32767, min(32767, round(v * PEAK * 32767))))


def render_pcm(*, duration_s: float = DURATION_S, sample_rate: int = SAMPLE_RATE) -> bytes:
    total = round(duration_s * sample_rate)
    mono = [0] * total
    template = [_sample(v) for v in chirp(sample_rate)]
    for t, k in click_times(duration_s):
        for start in (round(t * sample_rate), round((t + gap_ms(k) / 1000) * sample_rate)):
            for i, v in enumerate(template):
                if start + i < total:
                    mono[start + i] = v
    frames = bytearray(total * 4)
    for i, v in enumerate(mono):
        struct.pack_into("<hh", frames, i * 4, v, v)
    return bytes(frames)
