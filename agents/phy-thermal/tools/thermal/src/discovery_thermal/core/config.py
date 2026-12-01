"""Read-only operator configuration, independent of case bundles and physics settings.

``%LOCALAPPDATA%/DiscoveryThermal/config.json`` (or ``DISCOVERY_THERMAL_CONFIG``)::

    {"allow_unenforced_limits": false, "max_concurrent_runs": 2, "queue_timeout_s": 21600}

``DISCOVERY_THERMAL_ALLOW_UNENFORCED_LIMITS`` (0 or 1),
``DISCOVERY_THERMAL_MAX_CONCURRENT``, ``DISCOVERY_THERMAL_QUEUE_TIMEOUT_S``,
``DISCOVERY_THERMAL_IMAGE`` and ``DISCOVERY_THERMAL_RUNTIME`` override the file.
Only an operator may change these settings. This module never writes them.

Thermal data and keys use DiscoveryThermal. Solve slots deliberately use the
physics operator's existing directory, unless DISCOVERY_THERMAL_SLOTS is set.
Sharing a directory requires both adapters to use the same operator capacity;
this loader neither reads nor rewrites the physics configuration or its caps.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

DEFAULT_IMAGE = "localhost/phy-thermal:0.1.0"
DEFAULTS = {"allow_unenforced_limits": False, "max_concurrent_runs": 2,
            "queue_timeout_s": 21600, "image": DEFAULT_IMAGE, "runtime": "auto"}


def _environment_path(name: str) -> Path | None:
    value = os.environ.get(name)
    if not value:
        return None
    if not value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(f"{name} must be a nonempty path without control characters")
    return Path(value).expanduser()


def home() -> Path:
    override = _environment_path("DISCOVERY_THERMAL_HOME")
    if override is not None:
        return override
    return (_environment_path("LOCALAPPDATA") or Path.home()) / "DiscoveryThermal"


def config_path() -> Path:
    override = _environment_path("DISCOVERY_THERMAL_CONFIG")
    return override if override is not None else home() / "config.json"


def slot_directory() -> Path:
    """Select the existing physics-compatible slot namespace without creating it."""
    override = _environment_path("DISCOVERY_THERMAL_SLOTS")
    if override is not None:
        return override
    physics_home = _environment_path("DISCOVERY_PHYSICS_HOME")
    if physics_home is not None:
        return physics_home / "slots"
    return (_environment_path("LOCALAPPDATA") or Path.home()) / "DiscoveryPhysics" / "slots"


def _reject_constant(value: str) -> None:
    raise ValueError(f"operator configuration cannot contain non-finite JSON value {value}")


def _integer(cfg: dict, key: str, env_name: str) -> int:
    override = os.environ.get(env_name)
    if override is not None:
        if not re.fullmatch(r"[+-]?[0-9]+", override.strip()):
            raise ValueError(f"{env_name} must be an integer")
        return int(override)
    value = cfg[key]
    if type(value) is not int:
        raise ValueError(f"operator configuration {key} must be an integer, not a boolean or string")
    return value


def load() -> dict:
    """Validate file and environment values; fail closed without modifying either.

    Unknown file keys are ignored, as in the source loader. Integer limits retain
    its clamping: 1..64 concurrent solves and a queue timeout of at least 1 s.
    Booleans are never coerced from strings or numbers; file values must be bool.
    """
    cfg = dict(DEFAULTS)
    try:
        text = config_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        pass
    else:
        data = json.loads(text, parse_constant=_reject_constant)
        if not isinstance(data, dict):
            raise ValueError("operator configuration must be a JSON object")
        cfg.update({k: data[k] for k in DEFAULTS if k in data})
    override = os.environ.get("DISCOVERY_THERMAL_ALLOW_UNENFORCED_LIMITS")
    if override is not None:
        if override not in {"0", "1"}:
            raise ValueError("DISCOVERY_THERMAL_ALLOW_UNENFORCED_LIMITS must be 0 or 1")
        cfg["allow_unenforced_limits"] = override == "1"
    if type(cfg["allow_unenforced_limits"]) is not bool:
        raise ValueError("operator configuration allow_unenforced_limits must be a boolean")
    cfg["max_concurrent_runs"] = max(1, min(_integer(
        cfg, "max_concurrent_runs", "DISCOVERY_THERMAL_MAX_CONCURRENT"), 64))
    cfg["queue_timeout_s"] = max(1, _integer(cfg, "queue_timeout_s", "DISCOVERY_THERMAL_QUEUE_TIMEOUT_S"))
    for key in ("image", "runtime"):
        value = os.environ.get(f"DISCOVERY_THERMAL_{key.upper()}", cfg[key])
        if (not isinstance(value, str) or not value.strip()
                or any(ord(c) < 32 or ord(c) == 127 for c in value)):
            raise ValueError(f"operator configuration {key} must be a nonempty string without control characters")
        cfg[key] = value.strip()
    return cfg