"""Runtime event bus and per-device operational event ring buffer."""

from __future__ import annotations

import logging
import threading
from collections import deque
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sendspin_bridge.services.diagnostics.event_hooks import dispatch_internal_event_to_hooks
from sendspin_bridge.services.diagnostics.internal_events import (
    DeviceEventType,
    InternalEvent,
    InternalEventPublisher,
    normalize_device_event,
)

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "clear_device_events",
    "get_device_events",
    "get_internal_event_publisher",
    "publish_bridge_event",
    "publish_device_event",
    "publish_internal_event",
    "record_device_event",
    "register_device_event_context_provider",
]

UTC = timezone.utc
logger = logging.getLogger(__name__)

_device_events: dict[str, deque[dict[str, Any]]] = {}
_device_events_lock = threading.Lock()
_DEVICE_EVENT_LIMIT = 25
_internal_event_publisher = InternalEventPublisher()
_context_provider_lock = threading.Lock()
_context_provider: Callable[[str], dict[str, Any]] | None = None


def register_device_event_context_provider(
    provider: Callable[[str], dict[str, Any]] | None,
) -> Callable[[str], dict[str, Any]] | None:
    """Register a callback enriching device events with snapshot context; returns previous provider."""
    global _context_provider
    with _context_provider_lock:
        previous = _context_provider
        _context_provider = provider
        return previous


def _resolve_device_event_context(device_id: str) -> dict[str, Any]:
    with _context_provider_lock:
        provider = _context_provider
    if provider is None:
        return {}
    try:
        return dict(provider(device_id) or {})
    except Exception as exc:
        logger.debug("Could not build device event context for %s: %s", device_id, exc)
        return {}


def _store_device_event(
    device_id: str,
    event_type: str | DeviceEventType,
    *,
    level: str = "info",
    message: str | None = None,
    details: dict[str, Any] | None = None,
    at: str | None = None,
) -> dict[str, Any] | None:
    """Append a structured event directly to the per-device ring buffer."""
    if not device_id:
        return None
    normalized = normalize_device_event(event_type, level=level, message=message, details=details)
    if normalized is None:
        return None
    event = dict(normalized)
    event["at"] = at or datetime.now(tz=UTC).isoformat()
    with _device_events_lock:
        bucket = _device_events.setdefault(device_id, deque(maxlen=_DEVICE_EVENT_LIMIT))
        bucket.append(event)
    return dict(event)


def _persist_internal_device_event(event: InternalEvent) -> None:
    """Default subscriber: persist published device events into the ring buffer."""
    if event.category != "device_event":
        return
    payload = dict(event.payload)
    _store_device_event(
        event.subject_id,
        str(payload.get("event_type") or ""),
        level=str(payload.get("level") or "info"),
        message=str(payload.get("message") or ""),
        details=payload.get("details") if isinstance(payload.get("details"), dict) else None,
        at=event.at,
    )


_internal_event_publisher.subscribe(_persist_internal_device_event)
_internal_event_publisher.subscribe(dispatch_internal_event_to_hooks)


def publish_internal_event(
    *,
    event_type: str,
    category: str,
    subject_id: str,
    payload: dict[str, Any] | None = None,
) -> InternalEvent | None:
    """Publish a structured internal runtime event to all subscribers."""
    return _internal_event_publisher.publish(
        event_type=event_type,
        category=category,
        subject_id=subject_id,
        payload=payload,
    )


def get_internal_event_publisher() -> InternalEventPublisher:
    """Public accessor for subscribers (HA MQTT publisher, custom_component bridge).

    Returns the module-level singleton.  External callers ``subscribe()``
    / ``unsubscribe()`` against this — never construct their own publisher.
    """
    return _internal_event_publisher


def publish_device_event(
    device_id: str,
    event_type: str | DeviceEventType,
    *,
    level: str = "info",
    message: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Publish a per-device operational event through the internal event bus."""
    payload_details = dict(details or {})
    payload_details.update(
        {k: v for k, v in _resolve_device_event_context(device_id).items() if k not in payload_details}
    )
    normalized = normalize_device_event(event_type, level=level, message=message, details=payload_details)
    if normalized is None:
        return None
    event = publish_internal_event(
        event_type="device.event.recorded",
        category="device_event",
        subject_id=device_id,
        payload=normalized,
    )
    if event is None:
        return None
    return {**normalized, "at": event.at}


def publish_bridge_event(event_type: str, *, payload: dict[str, Any] | None = None) -> InternalEvent | None:
    """Publish a bridge-wide lifecycle/telemetry event through the internal event bus."""
    return publish_internal_event(
        event_type=event_type,
        category="bridge_event",
        subject_id="bridge",
        payload=payload,
    )


def record_device_event(
    device_id: str,
    event_type: str | DeviceEventType,
    *,
    level: str = "info",
    message: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Append a structured event to the per-device ring buffer."""
    return _store_device_event(
        device_id,
        event_type,
        level=level,
        message=message,
        details=details,
    )


def get_device_events(device_id: str, limit: int | None = None) -> list[dict[str, Any]]:
    """Return device events ordered newest-first."""
    if not device_id:
        return []
    with _device_events_lock:
        events = list(reversed(_device_events.get(device_id, ())))
    if limit is not None:
        return events[:limit]
    return events


def clear_device_events(device_id: str | None = None) -> None:
    """Clear device event history for one device or for all devices."""
    with _device_events_lock:
        if device_id:
            _device_events.pop(device_id, None)
            return
        _device_events.clear()
