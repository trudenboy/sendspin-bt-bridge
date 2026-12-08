"""HTTP proxy client for creating GitHub issues without shipping App keys in images."""

from __future__ import annotations

import json
import logging
import os
import ssl
import threading
import time
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

# Built-in anonymous bug-report submission is disabled by default; users download
# the diagnostics bundle and open a GitHub issue directly. Operators may still
# point SENDSPIN_BUGREPORT_PROXY_URL at a self-hosted proxy if desired.
DEFAULT_PROXY_URL: str | None = None

# Local UX rate limits (the Worker enforces authoritative server-side limits too).
_PER_IP_MAX = 3
_PER_IP_WINDOW_SECS = 3600  # 1 hour
_GLOBAL_MAX = 20
_GLOBAL_WINDOW_SECS = 86400  # 24 hours


def _compat_ssl_ctx() -> ssl.SSLContext:
    """SSL context compatible with middleboxes that drop post-quantum TLS."""
    ctx = ssl.create_default_context()
    try:
        ctx.set_ecdh_curve("prime256v1")
    except (ValueError, ssl.SSLError):
        pass
    return ctx


def _resolve_proxy_url() -> str | None:
    """Return the configured bug-report proxy URL, or None if explicitly disabled."""
    raw = os.environ.get("SENDSPIN_BUGREPORT_PROXY_URL")
    if raw is None:
        return DEFAULT_PROXY_URL
    cleaned = raw.strip()
    if not cleaned or cleaned.lower() in ("0", "false", "off", "none", "disabled"):
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        logger.warning("Ignoring invalid SENDSPIN_BUGREPORT_PROXY_URL: %r", cleaned)
        return None
    return cleaned


class GitHubIssueProxy:
    """Submits bug reports to the hosted Cloudflare Worker proxy."""

    def __init__(self, proxy_url: str | None = None):
        self._proxy_url = proxy_url
        # Rate limiting
        self._ip_hits: dict[str, list[float]] = {}
        self._global_hits: list[float] = []
        self._rate_lock = threading.Lock()

    @property
    def available(self) -> bool:
        """Return True if a proxy URL is configured."""
        return bool(self._proxy_url)

    def check_rate_limit(self, client_ip: str) -> str | None:
        """Return error message if rate-limited, None if OK."""
        now = time.monotonic()
        with self._rate_lock:
            # Clean expired entries
            self._global_hits = [t for t in self._global_hits if now - t < _GLOBAL_WINDOW_SECS]
            if len(self._global_hits) >= _GLOBAL_MAX:
                return "Global rate limit reached. Please try again later."

            hits = self._ip_hits.get(client_ip, [])
            hits = [t for t in hits if now - t < _PER_IP_WINDOW_SECS]
            self._ip_hits[client_ip] = hits
            if len(hits) >= _PER_IP_MAX:
                return f"Rate limit reached ({_PER_IP_MAX} reports per hour). Please try again later."

            # Record hit
            hits.append(now)
            self._ip_hits[client_ip] = hits
            self._global_hits.append(now)

            # Periodic sweep of stale IPs
            if len(self._ip_hits) > 200:
                stale = [ip for ip, h in self._ip_hits.items() if not h or now - h[-1] > _PER_IP_WINDOW_SECS]
                for ip in stale:
                    del self._ip_hits[ip]

        return None

    def create_issue(
        self,
        title: str,
        body: str,
        labels: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a GitHub issue via the hosted proxy. Returns dict with 'number', 'html_url', 'id'."""
        if not self._proxy_url:
            raise RuntimeError("Bug-report proxy is not configured")

        payload: dict[str, Any] = {"title": title, "body": body}
        if labels:
            payload["labels"] = labels

        req = Request(
            self._proxy_url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
        )
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", "sendspin-bt-bridge")
        req.add_header("Content-Type", "application/json")

        with urlopen(req, timeout=20, context=_compat_ssl_ctx()) as resp:
            issue = json.loads(resp.read())
        logger.info("Created GitHub issue #%s: %s", issue["number"], issue["html_url"])
        return {
            "number": issue["number"],
            "html_url": issue["html_url"],
            "id": issue["id"],
        }


# Module-level singleton
_proxy: GitHubIssueProxy | None = None
_proxy_lock = threading.Lock()


def get_issue_proxy() -> GitHubIssueProxy:
    """Return the module-level GitHubIssueProxy singleton."""
    global _proxy
    if _proxy is None:
        with _proxy_lock:
            if _proxy is None:
                url = _resolve_proxy_url()
                _proxy = GitHubIssueProxy(url)
                if url:
                    logger.info("GitHub issue proxy initialized (%s)", url)
                else:
                    logger.debug("GitHub issue proxy disabled")
    return _proxy
