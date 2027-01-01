"""Shared helpers for safe Music Assistant artwork proxy URLs."""

from __future__ import annotations

import hashlib
import hmac
import urllib.parse as _up
from functools import lru_cache

from sendspin_bridge.config import ensure_secret_key, load_config
from sendspin_bridge.services.music_assistant import ma_runtime_state


@lru_cache(maxsize=1)
def _fallback_artwork_proxy_secret() -> str:
    """Return a process-stable fallback secret when MA token is unavailable."""
    return ensure_secret_key(load_config())


def _artwork_proxy_secret() -> str:
    """Return the secret used to sign artwork URLs."""
    _ma_url, ma_token = ma_runtime_state.get_ma_api_credentials()
    if ma_token:
        return ma_token
    return _fallback_artwork_proxy_secret()


def sign_artwork_url(raw_url: str) -> str:
    """Return a stable signature for a raw artwork URL/path."""
    trimmed = raw_url.strip()
    secret = _artwork_proxy_secret().encode()
    return hmac.new(secret, trimmed.encode(), hashlib.sha256).hexdigest()


def has_valid_artwork_signature(raw_url: str, signature: str) -> bool:
    """Check whether an artwork signature matches the raw URL/path."""
    if not raw_url or not signature:
        return False
    expected = sign_artwork_url(raw_url)
    return hmac.compare_digest(expected, signature)


_ARTWORK_PROXY_PATH = "api/v1/music-assistant/artwork"


def build_artwork_proxy_url(image_url: str) -> str:
    """Wrap a raw artwork URL/path in a signed same-origin proxy route."""
    if not image_url or not isinstance(image_url, str):
        return ""
    trimmed = image_url.strip()
    if not trimmed:
        return ""
    quoted_url = _up.quote(trimmed, safe="")
    signature = sign_artwork_url(trimmed)
    return f"{_ARTWORK_PROXY_PATH}?url={quoted_url}&sig={signature}"


def unwrap_artwork_proxy_url(image_url: str) -> str:
    """Return the raw artwork URL inside a ``build_artwork_proxy_url`` result; others pass unchanged.

    The signature is not checked, so this is only for values the bridge built itself.
    """
    parsed = _up.urlsplit(image_url)
    if parsed.scheme or parsed.netloc or parsed.path != _ARTWORK_PROXY_PATH:
        return image_url
    return _up.parse_qs(parsed.query).get("url", [""])[0]
