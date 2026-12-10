#!/usr/bin/env python3
"""Write the JSON Schema document for ``config.json`` from the Pydantic models.

uv run python scripts/export_config_schema.py            # write src/sendspin_bridge/config/schema.json
uv run python scripts/export_config_schema.py --check    # fail when it is stale (CI)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = REPO_ROOT / "src" / "sendspin_bridge" / "config" / "schema.json"
SCHEMA_URI = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_ID = "https://github.com/trudenboy/sendspin-bt-bridge/blob/main/config.schema.json"


def _flatten_nullable_scalar(prop: dict[str, Any]) -> dict[str, Any]:
    """Turn Pydantic ``anyOf: [T, {type: null}]`` into a compact Draft 2020-12 schema where simple."""
    any_of = prop.get("anyOf")
    if not isinstance(any_of, list) or len(any_of) != 2:
        return prop
    null_branch = next((b for b in any_of if b == {"type": "null"}), None)
    other_branch = next((b for b in any_of if b != {"type": "null"}), None)
    if null_branch is None or not isinstance(other_branch, dict) or "$ref" in other_branch:
        return prop
    merged = {k: v for k, v in prop.items() if k != "anyOf"}
    if "const" in other_branch:
        merged["type"] = other_branch.get("type", "integer")
        merged["const"] = other_branch["const"]
        return merged
    merged.update(other_branch)
    return merged


def _strip_internal_extras(node: Any) -> Any:
    """Keep the published ``schema.json`` focused on user-facing JSON Schema keys."""
    if isinstance(node, list):
        return [_strip_internal_extras(item) for item in node]
    if not isinstance(node, dict):
        return node
    cleaned: dict[str, Any] = {}
    for key, value in node.items():
        if key.startswith("x-"):
            continue
        cleaned[key] = _strip_internal_extras(value)
    return cleaned


def build_config_schema() -> dict[str, Any]:
    """Generate the normalized JSON Schema dict from :class:`ConfigFile`."""
    sys.path.insert(0, str(REPO_ROOT / "src"))
    from sendspin_bridge.config.model import ConfigFile

    raw = ConfigFile.model_json_schema()
    defs: dict[str, Any] = dict(raw.get("$defs") or {})
    props: dict[str, Any] = dict(raw.get("properties") or {})

    # Flatten simple optional scalars on top-level ConfigFile properties so
    # ``CONFIG_SCHEMA_VERSION`` keeps ``const: 6`` and ``PLAYOUT_SYNC`` keeps ``enum``.
    for key, prop in list(props.items()):
        if isinstance(prop, dict):
            props[key] = _flatten_nullable_scalar(prop)

    if isinstance(props.get("CONFIG_SCHEMA_VERSION"), dict):
        props["CONFIG_SCHEMA_VERSION"].pop("default", None)
        props["CONFIG_SCHEMA_VERSION"]["const"] = 6
        props["CONFIG_SCHEMA_VERSION"]["type"] = "integer"

    # Inline ``PlayerState`` into ``PLAYER_STATE.additionalProperties`` and collapse nullable fields.
    player_state_def = defs.pop("PlayerState", None)
    if isinstance(player_state_def, dict) and isinstance(props.get("PLAYER_STATE"), dict):
        ps_props: dict[str, Any] = {}
        for k, v in (player_state_def.get("properties") or {}).items():
            flattened = _flatten_nullable_scalar(dict(v))
            flattened.pop("default", None)
            flattened.pop("title", None)
            if flattened.get("type") == "object" or "additionalProperties" in flattened:
                flattened = {"type": "object"}
            ps_props[k] = flattened
        props["PLAYER_STATE"]["additionalProperties"] = {"type": "object", "properties": ps_props}

    # Preserve JSON Schema documentation default for playout_sync_enabled (anyOf stays intact).
    player_def = defs.get("Player")
    if isinstance(player_def, dict):
        pse = (player_def.get("properties") or {}).get("playout_sync_enabled")
        if isinstance(pse, dict):
            pse["default"] = True

    schema: dict[str, Any] = {
        "$schema": SCHEMA_URI,
        "$id": SCHEMA_ID,
        "title": "Sendspin BT Bridge Configuration",
        "description": "Machine-readable schema for /config/config.json used by the Sendspin BT Bridge.",
        "type": "object",
        "properties": _strip_internal_extras(props),
        "additionalProperties": True,
        "$defs": _strip_internal_extras(defs),
    }
    return schema


def render() -> str:
    return json.dumps(build_config_schema(), indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="exit 1 when src/sendspin_bridge/config/schema.json is stale"
    )
    args = parser.parse_args()
    document = render()
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != document:
            print(
                "src/sendspin_bridge/config/schema.json is stale: run `uv run python scripts/export_config_schema.py`",
                file=sys.stderr,
            )
            return 1
        return 0
    OUTPUT.write_text(document, encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
