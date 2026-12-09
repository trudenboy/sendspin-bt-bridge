"""Air-sensor bias ``b`` targeting the invariant ``H = t_air - s -> 0``.

Because Music Assistant owns loudspeaker acoustic delay (``output_delay_ms = L_as``), the
bridge only eliminates host-side A2DP placement offset ``P = t_air - t_port``.  Since
``H = e_pulse + P``, setting ``b = e_pulse - H = -P`` (clamped to ``±MAX_BIAS_US``) lets the
inner pulsesink loop drive ``e_pulse -> -P``, so ``H -> 0`` regardless of ``output_delay_ms``.

Thread contract (S-1): :class:`AirFeed` is the only object shared between the daemon loop
(producer) and the feeder thread (consumer).  :class:`EHistory` and :class:`AirBias` are
feeder-only.
"""

from __future__ import annotations

import logging
import math
import threading
from collections import deque
from dataclasses import dataclass
from statistics import median
from typing import Literal

logger = logging.getLogger(__name__)

FEED_MAX = 32
E_HISTORY_S = 30.0
E_MIN_COVERAGE = 0.5
SENSE_HZ = 10.0

SEED_WINDOWS = 3
SEED_AGREE_US = 2_000.0
SEED_MAX_WINDOWS = 12
SEED_FALLBACK_WINDOWS = 5
DEAD_BAND_US = 2_000.0
# Below the steady jump threshold (10 ms in loop mode), so residual misalignment is corrected
# smoothly by slow rate slew without an audible placement jump.
AIR_SOFT_CORR_MAX_US = 8_000.0
MAX_BIAS_US = 300_000.0
AIR_ERROR_STALE_US = 6_000_000.0
MIN_CONFIDENCE = 0.5
BIAS_TAU_S = 30.0
DT_MAX_S = 5.0
GATE_MIN_US = 10_000.0
GATE_MAD_K = 4.0
GATE_HISTORY = 20
STEP_WINDOWS = 15
STEP_AGREE_US = 3_000.0
STEP_MIN_AGREE = 12
RESEED_TIMEOUT_S = 15.0

BiasState = Literal["none", "seeded", "seeding", "active", "held"]
ReadingBreak = Literal["underrun", "stall", "pa_step"]
_LOCK_OK = ("locked", "holding")


def _clamp_bias(value_us: float) -> float:
    return max(-MAX_BIAS_US, min(MAX_BIAS_US, float(value_us)))


def _mad(values: list[float]) -> float:
    centre = median(values)
    return float(median([abs(v - centre) for v in values]))


@dataclass(frozen=True, slots=True)
class AirSample:
    tap_gen: int
    x_lo_ns: float
    x_hi_ns: float
    at_us: float
    h_us: float
    confidence: float


@dataclass(frozen=True, slots=True)
class FeedView:
    samples: tuple[AirSample, ...]
    lock: tuple[str, float | None]
    host_offset_ms: float | None
    key: tuple[str | None, int | None, str | None]


class AirFeed:
    """Thread-safe hand-off between daemon loop (producer) and feeder thread (consumer)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._samples: deque[AirSample] = deque(maxlen=FEED_MAX)
        self._min_gen = 0
        self._lock_state: tuple[str, float | None] = ("no_signal", None)
        self._host_offset_ms: float | None = None
        self._key: tuple[str | None, int | None, str | None] = (None, None, None)
        self._sample_seq = 0
        self.dropped = 0

    def push(self, sample: AirSample) -> None:
        with self._lock:
            if sample.tap_gen < self._min_gen:
                return
            if len(self._samples) == FEED_MAX:
                self.dropped += 1
            self._samples.append(sample)

    def set_lock(self, state: str, confidence: float | None) -> None:
        with self._lock:
            self._lock_state = (state, confidence)

    def set_host_offset(self, offset_ms: float | None) -> None:
        clean: float | None = None
        if offset_ms is not None and not isinstance(offset_ms, bool) and math.isfinite(offset_ms):
            clean = max(-MAX_BIAS_US / 1000.0, min(MAX_BIAS_US / 1000.0, float(offset_ms)))
        with self._lock:
            self._host_offset_ms = clean

    def set_key(self, codec: str | None, rate: int | None, adapter: str | None) -> None:
        with self._lock:
            self._key = (codec, rate, adapter)

    def reopen(self, min_tap_gen: int) -> None:
        with self._lock:
            self._min_gen = max(self._min_gen, min_tap_gen)
            self._samples.clear()

    def take(self) -> FeedView:
        with self._lock:
            samples = tuple(self._samples)
            self._samples.clear()
            return FeedView(samples, self._lock_state, self._host_offset_ms, self._key)

    def next_offset_seq(self) -> int:
        with self._lock:
            self._sample_seq += 1
            return self._sample_seq


class EHistory:
    """Pulsesink readings keyed by written stream time (feeder-only)."""

    def __init__(self) -> None:
        self._rows: deque[tuple[float, float, float, bool]] = deque()

    def add(self, t_us: float, x_port_ns: float, e_us: float, *, usable: bool) -> None:
        self._rows.append((t_us, x_port_ns, e_us, usable))
        cutoff = t_us - E_HISTORY_S * 1e6
        while self._rows and self._rows[0][0] < cutoff:
            self._rows.popleft()

    def median_over(self, x_lo_ns: float, x_hi_ns: float) -> tuple[float, int] | None:
        vals = [e for _, x, e, ok in self._rows if ok and x_lo_ns <= x < x_hi_ns]
        if not vals or len(vals) < E_MIN_COVERAGE * SENSE_HZ * (x_hi_ns - x_lo_ns) / 1e9:
            return None
        return float(median(vals)), len(vals)


@dataclass(frozen=True, slots=True)
class AirAction:
    jump_us: float  # + drop (air arrived late), - insert (air arrived early)
    reason: Literal["air_seed"]


@dataclass(frozen=True, slots=True)
class HostOffsetSample:
    seq: int
    offset_ms: float  # P = -b (ms)
    codec: str
    rate: int
    adapter: str


class AirBias:
    """Host-side A2DP bias ``b = e_pulse - H = -P`` (feeder-only)."""

    def __init__(self, feed: AirFeed, *, log: logging.Logger = logger) -> None:
        self._feed = feed
        self._log = log
        self._state: BiasState = "none"
        self._b: float | None = None
        self._seeded_now = False
        self._seed_applied = False
        self._had_break = False
        self._host_offset: HostOffsetSample | None = None
        self._host_offset_emitted = False
        self._event_x = -math.inf
        self._def_x = -math.inf
        self._cands: deque[tuple[AirSample, float]] = deque(maxlen=SEED_FALLBACK_WINDOWS)
        self._n_elig = 0
        self._history: deque[float] = deque(maxlen=GATE_HISTORY)
        self._gated_run: deque[float] = deque(maxlen=STEP_WINDOWS)
        self._at_prev: float | None = None
        self._corrections = 0
        self._last_correction_us: float | None = None
        self._prev_last_correction_us: float | None = None
        self._last_air_error_us: float | None = None
        self._last_air_error_at_s: float | None = None
        self._last_now_s: float | None = None
        self._gated = 0
        self._skipped = 0
        self._frozen = False
        self._frozen_since = 0.0
        self._reseed_pending = False
        self._resume_beta_us = 0.0

    @property
    def state(self) -> BiasState:
        return self._state

    @property
    def value_us(self) -> float | None:
        return self._b

    @property
    def air_error_us(self) -> float | None:
        """Most recent ``H`` (None on breaks, unlocked sensor, or age > 6 s)."""
        if self._last_air_error_us is None:
            return None
        if (
            self._last_now_s is not None
            and self._last_air_error_at_s is not None
            and (self._last_now_s - self._last_air_error_at_s) * 1e6 > AIR_ERROR_STALE_US
        ):
            self._last_air_error_us = None
            return None
        return self._last_air_error_us

    @property
    def seeded_now(self) -> bool:
        return self._seeded_now

    @property
    def frozen(self) -> bool:
        return self._frozen

    @property
    def reseed_pending(self) -> bool:
        return self._reseed_pending

    @property
    def handles_breaks(self) -> bool:
        """True while ``b`` holds a value outside silence so the engine skips baseline resets."""
        return self._b is not None and self._state != "held"

    def resume_beta(self) -> float:
        return self._resume_beta_us

    def drop_action(self) -> None:
        if self._corrections:
            self._corrections -= 1
            self._last_correction_us = self._prev_last_correction_us

    def _clear_air_error(self) -> None:
        self._last_air_error_us = None
        self._last_air_error_at_s = None

    def on_event(self, x_ns: float) -> None:
        self._event_x = max(self._event_x, x_ns)
        self._n_elig = 0
        self._clear_air_error()
        self._drop_stale_candidates()

    def _restart_triple(self, x_ns: float) -> None:
        self._def_x = max(self._def_x, x_ns)
        self._cands.clear()
        self._n_elig = 0
        self._gated_run.clear()
        self._clear_air_error()

    def on_format(self, x_ns: float) -> None:
        self._restart_triple(x_ns)
        if self._b is None:
            return
        if self._state == "held":
            self._reseed_pending = True
        else:
            self._state = "seeding"

    def on_reading_break(self, kind: ReadingBreak, x_ns: float, now_s: float) -> None:
        self._had_break = True
        if self._state == "held":
            self._reseed_pending = True
            self._def_x = max(self._def_x, x_ns)
            self._clear_air_error()
            return
        if self._b is None and kind == "pa_step":
            self._clear_air_error()
            return
        self._restart_triple(x_ns)
        if self._b is None:
            return
        self._state = "seeding"
        self._frozen = True
        self._frozen_since = now_s

    def _floor_x(self) -> float:
        return max(self._event_x, self._def_x)

    def _drop_stale_candidates(self) -> None:
        floor = self._floor_x()
        if any(s.x_lo_ns < floor for s, _ in self._cands):
            kept = [(s, e) for s, e in self._cands if s.x_lo_ns >= floor]
            self._cands.clear()
            self._cands.extend(kept)

    def _lose_lock(self, lock_state: str) -> None:
        self._clear_air_error()
        if self._b is None or self._state in ("none", "held"):
            return
        self._reseed_pending = self._state in ("seeding", "seeded")
        self._state = "held"
        self._frozen = False
        self._cands.clear()
        self._n_elig = 0
        self._log.info("air bias held (sensor %s)", lock_state)

    def _eligible(self, s: AirSample, hist: EHistory) -> float | None:
        if s.confidence < MIN_CONFIDENCE or s.x_lo_ns < self._floor_x() or self._event_x > s.x_lo_ns:
            self._skipped += 1
            return None
        got = hist.median_over(s.x_lo_ns, s.x_hi_ns)
        if got is None:
            self._skipped += 1
            return None
        return float(got[0])

    def update(
        self,
        now_s: float,
        history: EHistory,
        *,
        beta_us: float = 0.0,
        measurement_mode: bool = False,
        soft_corr: bool = True,
    ) -> AirAction | None:
        self._seeded_now = False
        self._resume_beta_us = 0.0
        self._last_now_s = now_s
        view = self._feed.take()
        if not self._seed_applied and self._b is None and view.host_offset_ms is not None:
            self._seed_applied = True
            self._b = _clamp_bias(-view.host_offset_ms * 1000.0)
            self._history.clear()
            self._history.append(self._b)
            self._state = "seeded"
            self._log.info("air bias pre-seeded from cached host offset: b=%.1f ms", self._b / 1000.0)

        locked = view.lock[0] in _LOCK_OK
        if not locked:
            if self._state != "seeded":
                self._lose_lock(view.lock[0])
            self._skipped += len(view.samples)
            return None

        action: AirAction | None = None
        for s in view.samples:
            e_hat = self._eligible(s, history)
            if e_hat is None:
                continue
            if self._state == "held":
                a = self._resume(
                    s,
                    e_hat,
                    view.key,
                    beta_us,
                    now_s,
                    measurement_mode=measurement_mode,
                    soft_corr=soft_corr,
                )
            elif self._state == "active":
                self._track(s, e_hat, now_s)
                continue
            else:
                a = self._seeding(
                    s,
                    e_hat,
                    view.key,
                    now_s,
                    measurement_mode=measurement_mode,
                    soft_corr=soft_corr,
                )
            if a is not None:
                action = a

        if self._frozen and now_s - self._frozen_since >= RESEED_TIMEOUT_S:
            self._state = "active"
            self._frozen = False
            self._cands.clear()
            self._n_elig = 0
            self._gated_run.clear()
            self._at_prev = None
        return action

    def _resume(
        self,
        s: AirSample,
        e_hat: float,
        key: tuple[str | None, int | None, str | None],
        beta_us: float,
        now_s: float,
        *,
        measurement_mode: bool,
        soft_corr: bool = True,
    ) -> AirAction | None:
        assert self._b is not None
        self._b = _clamp_bias(self._b + beta_us)
        self._resume_beta_us = beta_us
        if self._reseed_pending:
            self._reseed_pending = False
            self._state = "seeding"
            self._cands.clear()
            self._n_elig = 0
            return self._seeding(
                s,
                e_hat,
                key,
                now_s,
                measurement_mode=measurement_mode,
                soft_corr=soft_corr,
            )
        self._state = "active"
        self._track(s, e_hat, now_s)
        return None

    def _seeding(
        self,
        s: AirSample,
        e_hat: float,
        key: tuple[str | None, int | None, str | None],
        now_s: float,
        *,
        measurement_mode: bool,
        soft_corr: bool = True,
    ) -> AirAction | None:
        if self._state == "none":
            self._state = "seeding"
        self._cands.append((s, e_hat))
        self._n_elig += 1
        last = list(self._cands)[-SEED_WINDOWS:]
        if len(last) == SEED_WINDOWS:
            hs = [c.h_us for c, _ in last]
            if max(hs) - min(hs) <= SEED_AGREE_US:
                return self._seed(
                    last,
                    key,
                    now_s,
                    measurement_mode=measurement_mode,
                    soft_corr=soft_corr,
                )
        if self._n_elig >= SEED_MAX_WINDOWS and len(self._cands) >= SEED_FALLBACK_WINDOWS:
            recent = list(self._cands)[-SEED_FALLBACK_WINDOWS:]
            bs = [_clamp_bias(e - c.h_us) for c, e in recent]
            self._b = float(median(bs))
            self._history.clear()
            self._history.extend(bs)
            self._enter_active(s)
        return None

    def _maybe_record_host_offset(self, b_us: float, key: tuple[str | None, int | None, str | None]) -> None:
        if self._had_break or self._host_offset_emitted:
            return
        codec, rate, adapter = key
        if codec is None or rate is None or adapter is None:
            return
        self._host_offset_emitted = True
        self._host_offset = HostOffsetSample(
            seq=self._feed.next_offset_seq(),
            offset_ms=round(-b_us / 1000.0, 3),
            codec=codec,
            rate=rate,
            adapter=adapter,
        )

    def _enter_active(self, s: AirSample) -> None:
        self._state = "active"
        self._seeded_now = True
        self._frozen = False
        self._at_prev = s.at_us
        self._gated_run.clear()
        self._cands.clear()
        self._n_elig = 0

    def _seed(
        self,
        last: list[tuple[AirSample, float]],
        key: tuple[str | None, int | None, str | None],
        now_s: float,
        *,
        measurement_mode: bool,
        soft_corr: bool = True,
    ) -> AirAction | None:
        hs = [c.h_us for c, _ in last]
        bs = [_clamp_bias(e - h) for (_, e), h in zip(last, hs, strict=True)]
        self._b = float(median(bs))
        self._history.clear()
        self._history.extend(bs)
        self._maybe_record_host_offset(self._b, key)
        self._enter_active(last[-1][0])
        jump = float(median(hs))
        self._last_air_error_us = jump
        self._last_air_error_at_s = now_s
        self._log.info(
            "air bias locked at %.1f ms (H %+.1f ms, %d windows within %.1f ms)",
            self._b / 1000.0,
            jump / 1000.0,
            SEED_WINDOWS,
            (max(hs) - min(hs)) / 1000.0,
        )
        if abs(jump) <= DEAD_BAND_US or measurement_mode:
            return None
        if soft_corr and abs(jump) <= AIR_SOFT_CORR_MAX_US:
            return None
        bounded = max(-MAX_BIAS_US, min(MAX_BIAS_US, jump))
        self._prev_last_correction_us = self._last_correction_us
        self._corrections += 1
        self._last_correction_us = bounded
        return AirAction(bounded, "air_seed")

    def _track(self, s: AirSample, e_hat: float, now_s: float) -> None:
        self._last_air_error_us = s.h_us
        self._last_air_error_at_s = now_s
        assert self._b is not None
        b_i = _clamp_bias(e_hat - s.h_us)
        dt = 0.0 if self._at_prev is None else min(max((s.at_us - self._at_prev) / 1e6, 0.0), DT_MAX_S)
        self._at_prev = s.at_us
        hist = list(self._history)
        gate = max(GATE_MIN_US, GATE_MAD_K * 1.4826 * _mad(hist)) if hist else GATE_MIN_US
        if abs(b_i - self._b) <= gate:
            self._b = _clamp_bias(self._b + (1.0 - math.exp(-dt / BIAS_TAU_S)) * (b_i - self._b))
            self._history.append(b_i)
            self._gated_run.clear()
            return
        self._gated += 1
        self._gated_run.append(b_i)
        if len(self._gated_run) == STEP_WINDOWS:
            centre = float(median(self._gated_run))
            if sum(abs(v - centre) <= STEP_AGREE_US for v in self._gated_run) < STEP_MIN_AGREE:
                return
            old = self._b
            self._b = _clamp_bias(centre)
            self._history.clear()
            self._history.extend(self._gated_run)
            self._gated_run.clear()
            self._log.info("air bias step: %.1f \u2192 %.1f ms", old / 1000.0, self._b / 1000.0)

    def snapshot(self) -> dict[str, object]:
        offset = self._host_offset
        return {
            "air_bias_state": self._state,
            "air_bias_ms": None if self._b is None else self._b / 1000.0,
            "air_bias_reason": {"held": "not_locked"}.get(self._state),
            "air_corrections": self._corrections,
            "air_last_correction_ms": None if self._last_correction_us is None else self._last_correction_us / 1000.0,
            "air_bias_gated": self._gated,
            "air_bias_skipped": self._skipped,
            "air_host_offset": None
            if offset is None
            else {
                "seq": offset.seq,
                "offset_ms": offset.offset_ms,
                "codec": offset.codec,
                "rate": offset.rate,
                "adapter": offset.adapter,
            },
        }
