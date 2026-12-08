"""Unit tests for the Cloudflare Worker bug-report proxy client."""

from __future__ import annotations

import io
import json
from unittest.mock import patch

import pytest

from sendspin_bridge.services.diagnostics import github_issue_proxy as mod


def test_resolve_proxy_url_defaults_to_disabled(monkeypatch):
    monkeypatch.delenv("SENDSPIN_BUGREPORT_PROXY_URL", raising=False)
    assert mod._resolve_proxy_url() is None
    assert mod.GitHubIssueProxy(mod._resolve_proxy_url()).available is False


@pytest.mark.parametrize("value", ["", "disabled", "off", "false", "0", "none", "not-a-url"])
def test_resolve_proxy_url_disables_on_empty_or_invalid(monkeypatch, value):
    monkeypatch.setenv("SENDSPIN_BUGREPORT_PROXY_URL", value)
    assert mod._resolve_proxy_url() is None


def test_resolve_proxy_url_honors_custom_url(monkeypatch):
    monkeypatch.setenv("SENDSPIN_BUGREPORT_PROXY_URL", "https://custom.example.com/v1/issues")
    assert mod._resolve_proxy_url() == "https://custom.example.com/v1/issues"


def test_create_issue_posts_to_proxy_without_private_key():
    captured: dict[str, object] = {}

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=20, context=None):
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _Resp(json.dumps({"number": 700, "html_url": "https://github.com/o/r/issues/700", "id": 42}).encode())

    proxy = mod.GitHubIssueProxy("https://proxy.example.com/v1/issues")
    assert proxy.available is True

    with patch.object(mod, "urlopen", side_effect=fake_urlopen):
        result = proxy.create_issue("Test title", "Test body", labels=["submitted-via-bridge"])

    assert captured["url"] == "https://proxy.example.com/v1/issues"
    assert captured["method"] == "POST"
    assert captured["body"] == {"title": "Test title", "body": "Test body", "labels": ["submitted-via-bridge"]}
    assert result == {"number": 700, "html_url": "https://github.com/o/r/issues/700", "id": 42}


def test_create_issue_raises_when_disabled():
    proxy = mod.GitHubIssueProxy(None)
    assert proxy.available is False
    with pytest.raises(RuntimeError, match="not configured"):
        proxy.create_issue("Title", "Body")
