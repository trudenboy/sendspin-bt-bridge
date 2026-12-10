"""System logs, version metadata, HA areas lookup, and software update control."""

from __future__ import annotations

import functools
import logging
import os
import subprocess
from datetime import datetime, timezone

from sendspin_bridge.application.errors import UseCaseError
from sendspin_bridge.application.jobs import Job, JobContext, jobs
from sendspin_bridge.config import (
    BUILD_DATE,
    CONFIG_SCHEMA_VERSION,
    get_runtime_version,
    load_config,
    normalize_update_channel,
)
from sendspin_bridge.services.diagnostics.log_analysis import summarize_issue_logs
from sendspin_bridge.services.diagnostics.sendspin_compat import get_runtime_dependency_versions
from sendspin_bridge.services.diagnostics.update_checker import (
    _is_newer_version,
    _start_upgrade_job,
    channel_image_tag,
    check_latest_version,
)
from sendspin_bridge.services.ha.ha_addon import detect_delivery_channel_from_slug, get_self_addon_info
from sendspin_bridge.services.ha.ha_core_api import HaCoreApiError, fetch_ha_area_catalog
from sendspin_bridge.services.ipc.ipc_protocol import IPC_PROTOCOL_VERSION
from sendspin_bridge.services.lifecycle.async_job_state import get_update_available, set_update_available

logger = logging.getLogger(__name__)


@functools.lru_cache(maxsize=1)
def _detect_runtime() -> str:
    """Detect whether running under systemd, HA addon, or Docker. Result is cached."""
    if os.path.exists("/etc/systemd/system/sendspin-client.service") or os.path.exists(
        "/run/systemd/system/sendspin-client.service"
    ):
        return "systemd"
    if os.path.exists("/data/options.json"):
        return "ha_addon"
    return "docker"


def _detect_ha_addon_delivery_channel_from_slug(slug: str) -> str | None:
    return detect_delivery_channel_from_slug(slug)


def _get_ha_addon_delivery_details() -> dict[str, str] | None:
    if _detect_runtime() != "ha_addon":
        return None
    token = os.environ.get("SUPERVISOR_TOKEN", "").strip()
    if not token:
        return None
    try:
        data = get_self_addon_info(timeout=10)
    except OSError as exc:
        logger.warning("Failed to query HA addon self info: %s", exc)
        return None
    if not isinstance(data, dict):
        return None
    slug = str(data.get("slug") or "")
    return {
        "slug": slug,
        "name": str(data.get("name") or ""),
        "channel": _detect_ha_addon_delivery_channel_from_slug(slug) or "",
    }


def _update_channel_warning(channel: str) -> str | None:
    if channel == "beta":
        return "Beta channel tracks preview builds from the beta branch and may contain unfinished or unstable changes."
    if channel == "rc":
        return "RC channel tracks release candidates from main before stable publication and may still contain regressions."
    return None


def _docker_update_command(_channel: str) -> str:
    return "docker compose pull && docker compose up -d"


def _docker_update_instructions(channel: str) -> tuple[str, str]:
    image_tag = channel_image_tag(channel)
    image = f"ghcr.io/trudenboy/sendspin-bt-bridge:{image_tag}"
    return (
        "Make sure your docker-compose.yml uses this image, then run the command below in the same directory.",
        image,
    )


def _ha_addon_update_instructions(channel: str, delivery: dict[str, str] | None) -> str:
    delivery_channel = (delivery or {}).get("channel", "")
    addon_name = (delivery or {}).get("name") or "Sendspin Bluetooth Bridge"
    if delivery_channel:
        if channel != delivery_channel:
            return (
                f"Selected update channel is `{channel}`, but the installed Home Assistant addon track is "
                f"`{delivery_channel}` ({addon_name}). To actually switch tracks, install the matching addon "
                "variant from the Home Assistant store; saving the setting only changes prerelease preference "
                "inside the app."
            )
        return f"Update via Home Assistant → Add-ons → {addon_name} → Update."

    if channel == "stable":
        return "Update via Home Assistant → Add-ons → Sendspin Bluetooth Bridge → Update."
    return (
        "Install the matching prerelease addon variant from the Home Assistant store. Saving `update_channel` "
        "alone does not switch the installed addon track."
    )


def ha_areas(ha_token: str, adapters: list | None = None, *, include_devices: bool = False) -> dict:
    """Home Assistant areas (and suggestions per adapter), read with a transient HA token."""
    ha_token = (ha_token or "").strip()
    if not ha_token:
        raise UseCaseError(400, "ha_token_required", "ha_token is required")
    try:
        return fetch_ha_area_catalog(ha_token, include_devices=include_devices, adapters=list(adapters or []))
    except HaCoreApiError as exc:
        raise UseCaseError(502, "ha_unavailable", str(exc)) from exc


def _read_log_lines(runtime: str, lines: int) -> list[str]:
    """Read service log lines for the given runtime."""
    if runtime == "systemd":
        result = subprocess.run(
            [
                "journalctl",
                "-u",
                "sendspin-client",
                "-n",
                str(lines),
                "--no-pager",
                "--output=short-iso",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        log_lines = result.stdout.splitlines()
        if not log_lines and result.stderr:
            log_lines = result.stderr.splitlines()
    elif runtime == "ha_addon":
        import urllib.request as _ur

        token = os.environ.get("SUPERVISOR_TOKEN", "")
        if token:
            req = _ur.Request(
                "http://supervisor/addons/self/logs",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "text/plain",
                },
            )
            with _ur.urlopen(req, timeout=10) as resp:
                text = resp.read().decode("utf-8", errors="replace")
            log_lines = text.splitlines()[-lines:]
        else:
            log_lines = ["(SUPERVISOR_TOKEN not available — check addon permissions)"]
    else:
        log_lines = []
        try:
            from sendspin_bridge.bridge.client import _ring_log_handler

            log_lines = list(_ring_log_handler.records)[-lines:]
        except Exception:
            log_lines = []
        if not log_lines:
            try:
                result = subprocess.run(
                    ["docker", "logs", "--tail", str(lines), "sendspin-client"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                log_lines = (result.stdout + result.stderr).splitlines()
            except FileNotFoundError:
                pass
        if not log_lines:
            log_lines = ["(no log lines yet — bridge just started)"]

    return log_lines or ["(No logs available)"]


def service_logs(lines: int = 150) -> dict:
    """The service's own log (journalctl, Supervisor, or the in-memory ring)."""
    lines = max(1, min(int(lines), 500))
    runtime = _detect_runtime()
    log_lines = _read_log_lines(runtime, lines)
    issue_summary = summarize_issue_logs(log_lines, tail_lines=20)
    return {
        "logs": log_lines,
        "runtime": runtime,
        "has_recent_issues": issue_summary["has_issues"],
        "recent_issue_count": issue_summary["issue_count"],
        "recent_issue_level": issue_summary["highest_level"],
    }


def service_logs_text() -> tuple[str, str]:
    """The last 500 log lines as a text file, and its name."""
    log_lines = _read_log_lines(_detect_runtime(), 500)
    ts = datetime.now(tz=timezone.utc).strftime("%Y%m%d-%H%M%S")
    return "\n".join(log_lines), f"sendspin-logs-{ts}.txt"


def version_info() -> dict:
    """Version, git revision when running from a checkout, contract versions, dependencies."""
    cwd = os.path.dirname(os.path.abspath(__file__))
    info = {
        "version": get_runtime_version(),
        "git_sha": "unknown",
        "built_at": BUILD_DATE,
        "config_schema_version": CONFIG_SCHEMA_VERSION,
        "ipc_protocol_version": IPC_PROTOCOL_VERSION,
        "dependencies": get_runtime_dependency_versions(),
    }

    def _git(*args: str) -> str:
        return subprocess.run(["git", *args], capture_output=True, text=True, timeout=3, cwd=cwd).stdout.strip()

    try:
        sha, desc, date = (
            _git("rev-parse", "--short", "HEAD"),
            _git("describe", "--tags", "--always"),
            _git("log", "-1", "--format=%ci"),
        )
    except Exception:
        return info
    info["version"] = desc or info["version"]
    info["git_sha"] = sha or "unknown"
    info["built_at"] = date.split(" ")[0] if date else BUILD_DATE
    return info


def start_update_check(channel: str | None = None) -> Job:
    """Ask GitHub for the newest release on *channel* (default: the configured one)."""
    from sendspin_bridge.application.runtime import run_on_loop

    resolved = normalize_update_channel(channel or load_config().get("UPDATE_CHANNEL"))

    def _work(_ctx: JobContext):
        latest = run_on_loop(check_latest_version(resolved), timeout=20, description="update check")
        if not latest:
            raise UseCaseError(502, "github_unreachable", "Could not reach GitHub API")
        runtime_version = get_runtime_version()
        if _is_newer_version(latest["tag"], runtime_version):
            latest["current_version"] = runtime_version
            set_update_available(latest)
            return {"update_available": True, **latest}
        set_update_available(None)
        return {"update_available": False, "latest": latest["version"], "channel": resolved}

    return jobs.start("updates.check", _work, subject=resolved, progress={"channel": resolved})


def update_info() -> dict:
    """The cached update availability and how to update on this runtime."""
    info = get_update_available()
    runtime = _detect_runtime()
    cfg = load_config()
    channel = normalize_update_channel(cfg.get("UPDATE_CHANNEL"))
    delivery = _get_ha_addon_delivery_details() if runtime == "ha_addon" else None
    result: dict = {
        "update_available": info is not None,
        "runtime": runtime,
        "auto_update": cfg.get("AUTO_UPDATE", False),
        "channel": channel,
        "channel_warning": _update_channel_warning(channel),
    }
    if delivery:
        result["delivery_channel"] = delivery.get("channel") or None
        result["delivery_slug"] = delivery.get("slug") or None
        result["delivery_name"] = delivery.get("name") or None
        result["channel_switch_required"] = bool(delivery.get("channel")) and delivery.get("channel") != channel
    if info:
        result.update(info)
    if runtime == "systemd":
        result["update_method"] = "one_click"
        result["instructions"] = "Click 'Update Now' to install the latest selected channel build automatically."
    elif runtime == "ha_addon":
        result["update_method"] = "ha_store"
        result["instructions"] = _ha_addon_update_instructions(channel, delivery)
    else:
        result["update_method"] = "manual"
        result["command"] = _docker_update_command(channel)
        instructions_text, docker_image = _docker_update_instructions(channel)
        result["instructions"] = instructions_text
        result["docker_image"] = docker_image
    return result


def apply_update(*, channel: str | None = None, ref: str | None = None) -> dict:
    """Start ``upgrade.sh`` in a transient systemd unit (LXC / bare metal only)."""
    runtime = _detect_runtime()
    resolved = normalize_update_channel(channel or load_config().get("UPDATE_CHANNEL"))
    if runtime != "systemd":
        if runtime == "ha_addon":
            message = _ha_addon_update_instructions(resolved, _get_ha_addon_delivery_details())
        else:
            message = " ".join(_docker_update_instructions(resolved))
        raise UseCaseError(409, "manual_update", message)
    result = _start_upgrade_job(ref)
    if result.get("success"):
        result["message"] = "Upgrade already in progress." if result.get("already_running") else "Upgrade started."
        return result
    if result.get("error") == "upgrade.sh not found":
        raise UseCaseError(404, "upgrade_script_missing", "upgrade.sh not found")
    raise UseCaseError(500, "upgrade_failed", str(result.get("error") or "Upgrade failed"))
