from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from sendspin_bridge.services.bluetooth import device_registry
from sendspin_bridge.services.diagnostics import device_events
from sendspin_bridge.services.lifecycle import bridge_runtime_state
from sendspin_bridge.services.lifecycle.lifecycle_state import BridgeLifecycleState
from sendspin_bridge.services.music_assistant import ma_runtime_state


@pytest.fixture(autouse=True)
def _reset_shared_state():
    bridge_runtime_state.reset_startup_progress()
    bridge_runtime_state.set_runtime_mode_info(None)
    device_registry.set_active_clients([])
    device_registry.set_disabled_devices([])
    bridge_runtime_state.set_main_loop(None)
    ma_runtime_state.set_ma_api_credentials("", "")
    ma_runtime_state.set_ma_groups({}, [])
    ma_runtime_state.set_ma_connected(False)


def test_begin_startup_sets_runtime_mode_and_progress():
    lifecycle_state = BridgeLifecycleState(startup_steps=7)

    lifecycle_state.begin_startup(demo_mode=True)

    progress = bridge_runtime_state.get_startup_progress()
    runtime_info = bridge_runtime_state.get_runtime_mode_info()
    assert progress["status"] == "running"
    assert progress["phase"] == "config"
    assert progress["total_steps"] == 7
    assert progress["details"]["demo_mode"] is True
    assert runtime_info["mode"] == "demo"
    assert runtime_info["is_mocked"] is True
    assert runtime_info["simulator_active"] is True


def test_publish_ma_integration_sets_credentials_groups_and_progress():
    lifecycle_state = BridgeLifecycleState()

    lifecycle_state.publish_ma_integration(
        ma_api_url="http://ma.local:8095",
        ma_api_token="token",
        groups_loaded=True,
        name_map={"sendspin-kitchen": {"id": "syncgroup_1", "name": "Kitchen Group"}},
        all_groups=[{"id": "syncgroup_1", "name": "Kitchen Group", "members": []}],
        monitor_enabled=True,
    )

    progress = bridge_runtime_state.get_startup_progress()
    url, token = ma_runtime_state.get_ma_api_credentials()
    groups = ma_runtime_state.get_ma_groups()
    assert url == "http://ma.local:8095"
    assert token == "token"
    assert groups[0]["name"] == "Kitchen Group"
    assert ma_runtime_state.get_ma_group_for_player_id("sendspin-kitchen")["id"] == "syncgroup_1"
    assert ma_runtime_state.is_ma_connected() is True
    assert progress["phase"] == "integrations"
    assert progress["details"]["ma_configured"] is True
    assert progress["details"]["ma_monitor_enabled"] is True


def test_publish_main_loop_and_complete_startup_updates_shared_progress():
    lifecycle_state = BridgeLifecycleState()
    loop = asyncio.new_event_loop()
    try:
        lifecycle_state.publish_main_loop(loop, web_thread_name="WebServer")
        lifecycle_state.complete_startup(
            active_clients=[object(), object()],
            demo_mode=False,
            monitor_enabled=False,
        )

        progress = bridge_runtime_state.get_startup_progress()
        assert bridge_runtime_state.get_main_loop() is loop
        assert progress["status"] == "ready"
        assert progress["phase"] == "ready"
        assert progress["details"]["active_clients"] == 2
        assert progress["details"]["demo_mode"] is False
    finally:
        loop.close()


def test_publish_startup_failure_marks_phase_and_error_details():
    lifecycle_state = BridgeLifecycleState()

    lifecycle_state.publish_startup_failure("Failed to boot web", phase="web", details={"error_type": "RuntimeError"})

    progress = bridge_runtime_state.get_startup_progress()
    assert progress["status"] == "error"
    assert progress["phase"] == "idle"
    assert progress["message"] == "Failed to boot web"
    assert progress["details"]["startup_phase"] == "web"
    assert progress["details"]["error_type"] == "RuntimeError"


def test_publish_shutdown_updates_progress_and_clears_main_loop():
    lifecycle_state = BridgeLifecycleState(startup_steps=6)
    loop = asyncio.new_event_loop()
    try:
        bridge_runtime_state.set_main_loop(loop)
        lifecycle_state.publish_shutdown_started(active_clients=2)
        progress = bridge_runtime_state.get_startup_progress()
        assert progress["phase"] == "shutdown"
        assert progress["status"] == "stopping"
        assert progress["details"]["active_clients"] == 2

        lifecycle_state.publish_shutdown_complete(stopped_clients=2)
        progress = bridge_runtime_state.get_startup_progress()
        assert progress["phase"] == "shutdown"
        assert progress["status"] == "stopped"
        assert progress["details"]["stopped_clients"] == 2
        assert bridge_runtime_state.get_main_loop() is None
    finally:
        loop.close()


def test_lifecycle_state_publishes_bridge_events(monkeypatch):
    lifecycle_state = BridgeLifecycleState()
    events = []
    monkeypatch.setattr(
        device_events, "publish_bridge_event", lambda event_type, payload=None: events.append((event_type, payload))
    )

    lifecycle_state.begin_startup(demo_mode=False)
    lifecycle_state.complete_startup(active_clients=[object()], demo_mode=False, monitor_enabled=True)
    lifecycle_state.publish_shutdown_started(active_clients=1)
    lifecycle_state.publish_shutdown_complete(stopped_clients=1)

    assert [event_type for event_type, _payload in events] == [
        "bridge.startup.started",
        "bridge.startup.completed",
        "bridge.shutdown.started",
        "bridge.shutdown.completed",
    ]


def test_lifecycle_failure_contract_publishes_structured_bridge_event(monkeypatch):
    lifecycle_state = BridgeLifecycleState()
    published = []

    def _capture_internal_event(*, event_type, category, subject_id, payload=None):
        published.append(
            {
                "event_type": event_type,
                "category": category,
                "subject_id": subject_id,
                "payload": payload,
            }
        )
        return SimpleNamespace(at="2026-03-20T00:00:00+00:00")

    monkeypatch.setattr(device_events, "publish_internal_event", _capture_internal_event)

    lifecycle_state.begin_startup(demo_mode=False)
    lifecycle_state.publish_startup_failure(
        "Failed to boot web",
        phase="web",
        details={"error_type": "RuntimeError", "component": "waitress"},
    )

    progress = bridge_runtime_state.get_startup_progress()
    assert progress["status"] == "error"
    assert progress["message"] == "Failed to boot web"
    assert progress["details"]["startup_phase"] == "web"
    assert progress["details"]["error_type"] == "RuntimeError"
    assert published[-1] == {
        "event_type": "bridge.startup.failed",
        "category": "bridge_event",
        "subject_id": "bridge",
        "payload": {
            "message": "Failed to boot web",
            "startup_phase": "web",
            "error_type": "RuntimeError",
            "component": "waitress",
        },
    }
