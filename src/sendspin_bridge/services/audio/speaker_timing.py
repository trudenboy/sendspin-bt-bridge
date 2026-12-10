"""One per-speaker owner for timing commands, provenance and persistence.

The daemon command is the output adapter; the config id is the persistence identity. HTTP,
Home Assistant and the one-shot initializer use change(), while config reconfiguration uses
apply_runtime() after its own atomic config write. Server observations never echo a command.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import logging
import math
import threading
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sendspin_bridge.application.errors import UseCaseError
from sendspin_bridge.bridge.exceptions import IPCError
from sendspin_bridge.services.ipc.commands import SetMinBufferMs, SetRequiredLeadTimeMs, SetStaticDelayMs

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)
_CALIBRATION_MEASUREMENT_TTL_S = 600.0

FIELDS = frozenset({"static_delay_ms", "required_lead_time_ms", "min_buffer_ms"})
_COMMANDS = {
    "static_delay_ms": SetStaticDelayMs,
    "required_lead_time_ms": SetRequiredLeadTimeMs,
    "min_buffer_ms": SetMinBufferMs,
}


def validate_timing(field: str, value: object) -> float:
    maximum = 5000 if field == "static_delay_ms" else 30000
    if field not in FIELDS or isinstance(value, bool):
        raise ValueError("Unknown timing field or non-numeric value")
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError("Timing value must be numeric") from exc
    if not math.isfinite(number) or not 0 <= number <= maximum:
        raise ValueError(f"{field} must be between 0 and {maximum}")
    return number


def recommendation_context(host: Any) -> dict[str, Any]:
    """The facts that make an absolute report inappropriate; no host probes or network calls."""
    from sendspin_bridge.services.music_assistant.ma_runtime_state import (
        get_ma_group_for_player_id,
        get_ma_player_id,
        is_ma_connected,
    )

    player_id = str(getattr(host, "player_id", "") or "")
    ma_id = str(getattr(host, "ma_player_id", "") or get_ma_player_id(player_id) or player_id)
    group = get_ma_group_for_player_id(ma_id)
    if group is None and player_id != ma_id:
        group = get_ma_group_for_player_id(player_id)
    return {
        "current_delay_ms": host.status.get("static_delay_ms", getattr(host, "static_delay_ms", 0)),
        "current_source": host.status.get("static_delay_source"),
        "grouped": group is not None,
        "group_membership_known": bool(get_ma_player_id(player_id)) and is_ma_connected(),
    }


class SpeakerTiming:
    def __init__(
        self,
        host: Any,
        *,
        persist: Callable[..., None] | None = None,
        busy: Callable[[], bool] | None = None,
        calibration_checker: Callable[[set[str]], Awaitable[bool]] | None = None,
    ):
        self.host = host
        self._persist_adapter = persist
        self._busy = busy
        self._calibration_checker = calibration_checker
        self._lock = asyncio.Lock()
        self._applying = False
        self._pending_server: tuple[float, str] | None = None
        self._server_generation = 0
        self._write_epoch = 0
        self._write_lock = threading.Lock()
        self._epoch_lock = threading.Lock()
        self._calibration_measurement_mode = False
        self._calibration_session_active = False
        self._skipped_zero_during_calibration: tuple[str, int] | None = None
        self._zero_check_task: asyncio.Task[None] | None = None

    def invalidate_pending_writes(self) -> int:
        """A newer accepted command/config write supersedes delayed observations."""
        with self._epoch_lock:
            self._write_epoch += 1
            return self._write_epoch

    def _current_epoch(self) -> int:
        with self._epoch_lock:
            return self._write_epoch

    def _persist_current(
        self, epoch: int, field: str, value: int, source: str, codec: str | None, *, set_at: str | None = None
    ) -> None:
        from sendspin_bridge.config import config_lock

        with self._write_lock, config_lock:
            if field != "static_delay_ms" or epoch == self._current_epoch():
                self._persist(field, value, source, codec, set_at=set_at)

    def _check(self) -> None:
        if self._busy is not None and self._busy():
            raise UseCaseError(409, "session_active", "A tuning session owns this speaker's timing")

    def _identities(self) -> set[str]:
        ids = {
            str(getattr(self.host, key, "") or "")
            for key in ("player_id", "config_id", "ma_player_id", "sendspin_client_id")
        }
        return ids - {""}

    def _persist(self, field: str, value: int, source: str, codec: str | None, *, set_at: str | None = None) -> None:
        if self._persist_adapter is not None:
            self._persist_adapter(field, value, source, codec)
            return
        from sendspin_bridge import config

        config_id = getattr(self.host, "config_id", None)
        mac = getattr(getattr(self.host, "bt_manager", None), "mac_address", None)
        if field == "static_delay_ms":
            if config_id:
                config.save_player_static_delay(
                    config_id, value, source=source, codec=codec, set_at=set_at, strict=True
                )
            elif mac:
                config.save_device_static_delay(mac, value, source=source, codec=codec, strict=True)
            else:
                raise ValueError("The speaker has no configuration identity")
        else:
            config.save_device_buffer_setting(mac, field, value, player_id=config_id, strict=True)

    async def _apply(self, field: str, value: float) -> None:
        self._applying = True
        try:
            if self.host.is_running():
                await self.host._send_subprocess_command(_COMMANDS[field](value=value))
            setattr(self.host, field, value if field == "static_delay_ms" else round(value))
            self.host._update_status({field: round(value)})
        finally:
            self._applying = False
            if self._pending_server is not None:
                pending, self._pending_server = self._pending_server, None
                self._observe(*pending)

    async def apply_runtime(self, field: str, value: object) -> None:
        number = validate_timing(field, 0 if value is None else value)
        async with self._lock:
            self._check()
            observed = self._server_generation
            await self._apply(field, number)
            if field == "static_delay_ms" and observed == self._server_generation:
                self.invalidate_pending_writes()

    async def change(self, field: str, value: object, *, source: str = "manual", codec: str | None = None) -> int:
        try:
            number = validate_timing(field, value)
        except ValueError as exc:
            raise UseCaseError(400, "out_of_range", str(exc)) from exc
        async with self._lock:
            return await self._change(field, number, source, codec)

    async def _change(self, field: str, number: float, source: str, codec: str | None) -> int:
        self._check()
        if source == "recommendation":
            from sendspin_bridge.services.audio.latency_recommendation import build_latency_recommendation

            policy = build_latency_recommendation(
                reported_bt_delay_ms=number, codec_name=codec, **recommendation_context(self.host)
            )
            if policy.value_ms is None or self.host.status.get("suggested_static_delay_ms") != round(number):
                raise UseCaseError(409, "stale_recommendation", "This speaker is already tuned; refresh its timing")
        observed = self._server_generation
        await self._apply(field, number)
        if field == "static_delay_ms" and observed != self._server_generation:
            if self.host.status.get(field) != round(number):
                raise UseCaseError(409, "timing_changed", "Music Assistant changed the delay during this operation")
            return round(number)
        if field == "static_delay_ms":
            self.invalidate_pending_writes()
            self.host._update_status(
                {
                    "static_delay_source": source,
                    "static_delay_codec": codec,
                    "static_delay_calibrated_at": datetime.now(timezone.utc).isoformat(),
                }
            )
        try:
            await asyncio.to_thread(self._persist_current, self._current_epoch(), field, round(number), source, codec)
        except (OSError, ValueError) as exc:
            raise UseCaseError(
                500,
                "config_write_failed",
                "Timing was applied but could not be saved; retry after checking configuration storage",
            ) from exc
        if field == "static_delay_ms" and observed != self._server_generation:
            if self.host.status.get(field) != round(number):
                raise UseCaseError(409, "timing_changed", "Music Assistant changed the delay during persistence")
            return round(number)
        return round(number)

    async def initialize(self, recommendation: Any, codec: str | None) -> bool:
        from sendspin_bridge.services.audio.latency_recommendation import build_latency_recommendation

        async with self._lock:
            if self.host.status.get("static_delay_source") != "auto_pending" or recommendation.value_ms is None:
                return False
            policy = build_latency_recommendation(
                reported_bt_delay_ms=recommendation.value_ms, codec_name=codec, **recommendation_context(self.host)
            )
            if policy.value_ms is None:
                return False
            try:
                await self._change("static_delay_ms", float(recommendation.value_ms), recommendation.source, codec)
            except IPCError:
                return False
            except UseCaseError as exc:
                if exc.code == "session_active":
                    return False
                raise
            return True

    def observe_server(self, value: float, set_at: str | None = None) -> None:
        """Mirror a server value without echoing IPC; a concurrent command settles before the observation."""
        number = validate_timing("static_delay_ms", value)
        self._server_generation += 1
        at = set_at or datetime.now(timezone.utc).isoformat()
        if self._applying:
            self._pending_server = number, at
        else:
            self._observe(number, at)

    def _observe(self, value: float, set_at: str) -> None:
        self.host.static_delay_ms = value
        epoch = self.invalidate_pending_writes()
        if self._zero_check_task is not None and not self._zero_check_task.done():
            self._zero_check_task.cancel()
            self._zero_check_task = None
        if round(value) == 0:
            self.host._update_status({"static_delay_ms": 0})
            if self._calibration_session_active:
                self._skipped_zero_during_calibration = (set_at, epoch)
                return
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                self._apply_observed_status_and_persist(value, set_at, epoch)
                return
            self._zero_check_task = loop.create_task(self._finish_zero_observation(value, set_at, epoch))
            return

        self._skipped_zero_during_calibration = None
        self._apply_observed_status_and_persist(value, set_at, epoch)
        if self._calibration_measurement_mode and not self._calibration_session_active:
            self._calibration_measurement_mode = False
            setter = getattr(self.host, "set_measurement_mode", None)
            if callable(setter):
                try:
                    loop = asyncio.get_running_loop()
                except RuntimeError:
                    return
                loop.create_task(self._set_host_measurement_mode(setter, False))

    async def _set_host_measurement_mode(
        self, setter: Callable[..., Awaitable[None]], enabled: bool, *, ttl_s: float | None = None
    ) -> None:
        with contextlib.suppress(Exception):
            if enabled and ttl_s is not None:
                await setter(True, ttl_s=ttl_s)
            else:
                await setter(enabled)

    async def _is_ma_calibration_active(self) -> bool:
        ids = self._identities()
        if self._calibration_checker is not None:
            return bool(await self._calibration_checker(ids))
        from sendspin_bridge.services.music_assistant.ma_monitor import is_sendspin_calibration_active

        if not ids:
            return await is_sendspin_calibration_active()
        for pid in sorted(ids):
            if await is_sendspin_calibration_active(pid):
                return True
        return False

    async def on_calibration_session_started(self) -> None:
        """Freeze playout sync for a speaker participating in an MA calibration session."""
        self._calibration_session_active = True
        self._calibration_measurement_mode = True
        setter = getattr(self.host, "set_measurement_mode", None)
        if callable(setter):
            await self._set_host_measurement_mode(setter, True, ttl_s=_CALIBRATION_MEASUREMENT_TTL_S)

    async def on_calibration_session_ended(self, *, persist_if_zero: bool = True) -> None:
        """Unfreeze playout sync when MA calibration finishes, persisting 0 ms if finalized at 0."""
        self._calibration_session_active = False
        if self._calibration_measurement_mode:
            self._calibration_measurement_mode = False
            setter = getattr(self.host, "set_measurement_mode", None)
            if callable(setter):
                await self._set_host_measurement_mode(setter, False)
        skipped = self._skipped_zero_during_calibration
        self._skipped_zero_during_calibration = None
        if persist_if_zero and skipped is not None and round(float(getattr(self.host, "static_delay_ms", 0.0))) == 0:
            set_at, epoch = skipped
            if epoch == self._current_epoch():
                self._apply_observed_status_and_persist(0.0, set_at, epoch)
                logger.info("Persisted finalized static_delay_ms = 0 after MA calibration session ended")

    async def _finish_zero_observation(self, value: float, set_at: str, epoch: int) -> None:
        try:
            active = await self._is_ma_calibration_active()
        except Exception:
            active = False
        if epoch != self._current_epoch():
            return
        if active:
            self._calibration_measurement_mode = True
            self._skipped_zero_during_calibration = (set_at, epoch)
            setter = getattr(self.host, "set_measurement_mode", None)
            if callable(setter):
                await self._set_host_measurement_mode(setter, True, ttl_s=_CALIBRATION_MEASUREMENT_TTL_S)
            logger.info("Skipping static_delay_ms = 0 persistence during active MA Sendspin calibration")
            return
        self._skipped_zero_during_calibration = None
        self._apply_observed_status_and_persist(value, set_at, epoch)

    def _apply_observed_status_and_persist(self, value: float, set_at: str, epoch: int) -> None:
        self.host._update_status(
            {
                "static_delay_ms": round(value),
                "static_delay_source": "music_assistant",
                "static_delay_calibrated_at": set_at,
                "static_delay_codec": None,
            }
        )
        save = functools.partial(self._persist_observed, set_at=set_at, epoch=epoch)
        owner = str(getattr(self.host, "config_id", None) or getattr(self.host, "player_id", ""))
        self.host._schedule_persist("static_delay", save, owner, round(value))

    def _persist_observed(self, _owner: str, value: int, *, set_at: str, epoch: int) -> None:
        self._persist_current(epoch, "static_delay_ms", value, "music_assistant", None, set_at=set_at)


def timing_for(host: Any) -> SpeakerTiming:
    timing = getattr(host, "_speaker_timing", None)
    if timing is None:
        timing = SpeakerTiming(host)
        host._speaker_timing = timing
    return timing


def refuse_config_timing_changes(before: list[dict], after: list[dict]) -> list[SpeakerTiming]:
    """Identify running SpeakerTiming owners whose ``static_delay_ms`` changed on full config save."""
    from sendspin_bridge.config import _player_id_from_mac
    from sendspin_bridge.services.bluetooth.device_registry import get_device_registry_snapshot

    old = {p.get("id"): p for p in before if isinstance(p, dict)}
    superseded: list[SpeakerTiming] = []
    for player in after:
        previous = old.get(player.get("id"))
        if previous is None or (previous.get("static_delay_ms") or 0) == (player.get("static_delay_ms") or 0):
            continue
        ids = {str(player.get("id") or "")}
        mac = (player.get("backend") or {}).get("mac")
        if mac:
            ids.add(_player_id_from_mac(mac))
        for client in get_device_registry_snapshot().active_clients:
            if getattr(client, "config_id", None) in ids or getattr(client, "player_id", None) in ids:
                superseded.append(timing_for(client))
    return superseded
