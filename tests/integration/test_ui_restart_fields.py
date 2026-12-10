"""The Settings page marks sections whose fields need a restart.

``schemaMeta.ts`` is generated from ``ui/openapi.json`` (which comes from the
Pydantic models via ``export_openapi.py``). Verify the generated set and
``config_diff._RESTART_REQUIRED_FIELDS`` stay identical with no hardcoded copy.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from sendspin_bridge.services.infrastructure.config_diff import iter_restart_required_fields

REPO_ROOT = Path(__file__).resolve().parents[2]
OPENAPI = REPO_ROOT / "ui" / "openapi.json"
SCHEMA_META = REPO_ROOT / "ui" / "src" / "settings" / "schemaMeta.ts"
LAYOUT = REPO_ROOT / "ui" / "src" / "settings" / "layout.ts"


def test_the_ui_restart_field_list_matches_the_backend() -> None:
    spec = json.loads(OPENAPI.read_text())
    bridge_props = spec["components"]["schemas"]["BridgeConfig"]["properties"]
    openapi_restart = {k for k, v in bridge_props.items() if v.get("x-reconfig-scope") == "restart_required"}

    meta_text = SCHEMA_META.read_text()
    start = meta_text.index("export const RESTART_REQUIRED_FIELDS")
    end = meta_text.index("])", start)
    ui_keys = set(re.findall(r"'([A-Z0-9_]+)'", meta_text[start:end]))

    backend_keys = set(iter_restart_required_fields())
    assert openapi_restart == backend_keys
    assert ui_keys == backend_keys

    layout_text = LAYOUT.read_text()
    assert "from './schemaMeta'" in layout_text
    assert "export { RESTART_REQUIRED_FIELDS }" in layout_text
