"""Security regression tests for config secret isolation and export hygiene."""

from __future__ import annotations

import json

import sendspin_bridge.config as config_module
from sendspin_bridge.web.routes.api_config import _sanitize_download_config


def test_download_config_redacts_auth_tokens_and_secrets():
    cfg = {
        "BRIDGE_NAME": 'Evil"; filename="pwn.exe',
        "SECRET_KEY": "super-secret-key",
        "AUTH_PASSWORD_HASH": "scrypt:hash",
        "MA_API_TOKEN": "ma-secret-token",
        "AUTH_TOKENS": [{"id": "tok1", "label": "HA", "token_hash": "abc123"}],
    }
    sanitized = _sanitize_download_config(cfg)
    for key in ("SECRET_KEY", "AUTH_PASSWORD_HASH", "MA_API_TOKEN", "AUTH_TOKENS"):
        assert key not in sanitized


def test_get_config_redacts_ma_api_token_and_post_blocks_secret_overwrite(tmp_path, monkeypatch):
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
    monkeypatch.setattr("sendspin_bridge.web.routes.api_config.CONFIG_FILE", cfg_file)

    from sendspin_bridge.web.interface import app

    client = app.test_client()

    # GET must redact MA_API_TOKEN and omit SECRET_KEY / AUTH_PASSWORD_HASH / AUTH_TOKENS
    get_resp = client.get("/api/config")
    assert get_resp.status_code == 200
    body = get_resp.get_json()
    assert body["MA_API_TOKEN"] == "***REDACTED***"
    assert "SECRET_KEY" not in body
    assert "AUTH_PASSWORD_HASH" not in body
    assert "AUTH_TOKENS" not in body

    # Download header must sanitize BRIDGE_NAME
    dl_resp = client.get("/api/config/download")
    assert dl_resp.status_code == 200
    cd = dl_resp.headers["Content-Disposition"]
    assert "\r" not in cd and "\n" not in cd and 'filename="My_Bridge_SBB_Config_' in cd

    # POST attempting to overwrite SECRET_KEY / AUTH_PASSWORD_HASH and echoing "***REDACTED***"
    post_payload = {
        "BRIDGE_NAME": "SafeBridge",
        "SECRET_KEY": "attacker-controlled-secret",
        "AUTH_PASSWORD_HASH": "attacker-hash",
        "MA_API_TOKEN": "***REDACTED***",
        "AUTH_TOKENS": [],
        "BLUETOOTH_DEVICES": [],
    }
    post_resp = client.post("/api/config", json=post_payload)
    assert post_resp.status_code == 200

    saved = json.loads(cfg_file.read_text())
    assert saved["SECRET_KEY"] == "original-secret-key"
    assert saved["AUTH_PASSWORD_HASH"] == "original-pw-hash"
    assert saved["MA_API_TOKEN"] == "real-ma-token"
    assert saved["AUTH_TOKENS"] == [{"id": "t1", "token_hash": "h1"}]
