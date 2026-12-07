"""Security regression tests for v3 config secret isolation and export hygiene."""

from __future__ import annotations

import json

import sendspin_bridge.application.config as app_config
import sendspin_bridge.config as config_module


def test_download_config_redacts_auth_tokens_and_secrets():
    cfg = {
        "BRIDGE_NAME": 'Evil"; filename="pwn.exe',
        "SECRET_KEY": "super-secret-key",
        "AUTH_PASSWORD_HASH": "scrypt:hash",
        "MA_API_TOKEN": "ma-secret-token",
        "AUTH_TOKENS": [{"id": "tok1", "label": "HA", "token_hash": "abc123"}],
    }
    sanitized = app_config._sanitize_download_config(cfg)
    for key in ("SECRET_KEY", "AUTH_PASSWORD_HASH", "MA_API_TOKEN", "AUTH_TOKENS"):
        assert key not in sanitized


def test_get_and_save_config_protect_secrets_and_redact_ma_api_token(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    initial = {
        "BRIDGE_NAME": 'My "Bridge";\r\n',
        "SECRET_KEY": "original-secret-key",
        "AUTH_PASSWORD_HASH": "original-pw-hash",
        "MA_API_TOKEN": "real-ma-token",
        "AUTH_TOKENS": [{"id": "t1", "token_hash": "h1"}],
        "BLUETOOTH_DEVICES": [],
    }
    cfg_file.write_text(json.dumps(initial))
    monkeypatch.setattr(config_module, "CONFIG_FILE", cfg_file)
    monkeypatch.setattr(app_config, "CONFIG_FILE", cfg_file)

    got = app_config.get_config()
    assert got["MA_API_TOKEN"] == "***REDACTED***"
    assert "SECRET_KEY" not in got
    assert "AUTH_PASSWORD_HASH" not in got
    assert "AUTH_TOKENS" not in got

    _, filename = app_config.export_config()
    assert "\r" not in filename and "\n" not in filename and filename.startswith("My_Bridge_SBB_Config_")

    app_config.save_config(
        {
            "BRIDGE_NAME": "SafeBridge",
            "SECRET_KEY": "attacker-controlled-secret",
            "AUTH_PASSWORD_HASH": "attacker-hash",
            "MA_API_TOKEN": "***REDACTED***",
            "AUTH_TOKENS": [],
        }
    )

    saved = json.loads(cfg_file.read_text())
    assert saved["SECRET_KEY"] == "original-secret-key"
    assert saved["AUTH_PASSWORD_HASH"] == "original-pw-hash"
    assert saved["MA_API_TOKEN"] == "real-ma-token"
    assert saved["AUTH_TOKENS"] == [{"id": "t1", "token_hash": "h1"}]
