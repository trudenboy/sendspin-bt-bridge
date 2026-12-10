"""Per-device binary artwork cache shared safely between daemon and API."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

MAX_ARTWORK_BYTES = 512 * 1024


def default_artwork_cache_dir() -> str:
    """Return the per-user temporary directory for cached Sendspin artwork frames."""
    uid = os.getuid() if hasattr(os, "getuid") else 0
    return str(Path(tempfile.gettempdir()) / f"sendspin-bt-artwork-{uid}")


def safe_key(device_id: str) -> str:
    """Derive a collision-resistant filesystem key without user-controlled path segments."""
    return hashlib.sha256(device_id.encode("utf-8", errors="replace")).hexdigest()[:24]


def detect_image_mime(data: bytes) -> str | None:
    """Detect supported raster image MIME type from magic bytes."""
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) >= 2 and data[:2] == b"BM":
        return "image/bmp"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _path_for(cache_dir: str, device_id: str) -> Path:
    return Path(cache_dir) / f"{safe_key(device_id)}.bin"


def write_artwork(cache_dir: str, device_id: str, data: bytes) -> tuple[str, str] | None:
    """Atomically store a validated artwork frame and return ``(revision, mime_type)``."""
    if not data or len(data) > MAX_ARTWORK_BYTES:
        return None
    mime = detect_image_mime(data)
    if mime is None:
        return None
    os.makedirs(cache_dir, mode=0o700, exist_ok=True)
    target = _path_for(cache_dir, device_id)
    tmp = target.with_suffix(f".tmp.{os.getpid()}")
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.chmod(tmp, 0o600)
    os.replace(tmp, target)
    revision = hashlib.sha256(data).hexdigest()[:12]
    return revision, mime


def read_artwork(cache_dir: str, device_id: str) -> tuple[bytes, str] | None:
    """Load cached artwork bytes and MIME type for *device_id*, if present and valid."""
    target = _path_for(cache_dir, device_id)
    try:
        data = target.read_bytes()
    except OSError:
        return None
    if not data or len(data) > MAX_ARTWORK_BYTES:
        return None
    mime = detect_image_mime(data)
    if mime is None:
        return None
    return data, mime


def clear_artwork(cache_dir: str, device_id: str) -> None:
    """Remove cached artwork for *device_id* if it exists."""
    target = _path_for(cache_dir, device_id)
    try:
        target.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass
