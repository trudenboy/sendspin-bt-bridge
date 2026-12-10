"""The bridge configuration (config.json, schema version 6) as Pydantic models.

Re-exported from :mod:`sendspin_bridge.config.model` so API and application callers
share the single-source config definition.
"""

from __future__ import annotations

from sendspin_bridge.config.model import (
    AUTHTOKEN,
    HAINTEGRATION,
    LOGLEVEL,
    UPDATECHANNEL,
    AdapterArea,
    BluetoothAdapter,
    BridgeConfig,
    ConfigFile,
    Mode,
    Mqtt,
    Rest,
    SourceConfigEntry,
    SourceInputState,
)

__all__ = [
    "AUTHTOKEN",
    "HAINTEGRATION",
    "LOGLEVEL",
    "UPDATECHANNEL",
    "AdapterArea",
    "BluetoothAdapter",
    "BridgeConfig",
    "ConfigFile",
    "Mode",
    "Mqtt",
    "Rest",
    "SourceConfigEntry",
    "SourceInputState",
]
