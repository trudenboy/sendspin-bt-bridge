"""Regression tests for PulseAudio hardening and default-sink preservation (#595)."""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from sendspin_bridge.bridge.orchestrator import (
    _PA_FALLBACK_SINK,
    _harden_pulseaudio,
    _should_override_default_sink,
)


@pytest.mark.parametrize(
    ("current_default", "expected"),
    [
        ("alsa_output.pci-0000_0a_00.4.analog-stereo", False),
        ("alsa_output.usb-DAC-00.analog-stereo", False),
        ("sendspin_fallback", False),
        (None, False),
        ("", True),
        ("auto_null", True),
        ("bluez_sink.AA_BB_CC_DD_EE_FF.a2dp_sink", True),
        ("bluez_output.AA_BB_CC_DD_EE_FF.1", True),
    ],
)
def test_should_override_default_sink(current_default: str | None, expected: bool):
    assert _should_override_default_sink(current_default) is expected


def _cp(stdout: str = "", returncode: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr="")


def test_harden_pulseaudio_preserves_host_physical_default_sink():
    calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        calls.append(cmd)
        if cmd[:3] == ["pactl", "list", "short"]:
            return _cp("0\tsendspin_fallback\tmodule-null-sink\n")
        if cmd[:2] == ["pactl", "get-default-sink"]:
            return _cp("alsa_output.pci-0000_0a_00.4.analog-stereo\n")
        return _cp()

    with patch("sendspin_bridge.bridge.orchestrator.subprocess.run", side_effect=fake_run):
        _harden_pulseaudio(disable_rescue_streams=False)

    assert not any(c[:2] == ["pactl", "set-default-sink"] for c in calls)


def test_harden_pulseaudio_overrides_bluetooth_default_sink():
    calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        calls.append(cmd)
        if cmd[:3] == ["pactl", "list", "short"]:
            return _cp("0\tsendspin_fallback\tmodule-null-sink\n")
        if cmd[:2] == ["pactl", "get-default-sink"]:
            return _cp("bluez_output.41_42_72_88_B1_4F.1\n")
        return _cp()

    with patch("sendspin_bridge.bridge.orchestrator.subprocess.run", side_effect=fake_run):
        _harden_pulseaudio(disable_rescue_streams=False)

    assert ["pactl", "set-default-sink", _PA_FALLBACK_SINK] in calls


def test_harden_pulseaudio_falls_back_to_pactl_info_when_get_default_sink_fails():
    calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        calls.append(cmd)
        if cmd[:3] == ["pactl", "list", "short"]:
            return _cp("0\tsendspin_fallback\tmodule-null-sink\n")
        if cmd[:2] == ["pactl", "get-default-sink"]:
            return _cp(returncode=1)
        if cmd[:2] == ["pactl", "info"]:
            return _cp("Server Name: pulseaudio\nDefault Sink: auto_null\n")
        return _cp()

    with patch("sendspin_bridge.bridge.orchestrator.subprocess.run", side_effect=fake_run):
        _harden_pulseaudio(disable_rescue_streams=False)

    assert ["pactl", "set-default-sink", _PA_FALLBACK_SINK] in calls
