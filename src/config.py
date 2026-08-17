"""Configuration loading helpers.

Configuration files may reference environment variables using ``${NAME}``.
Keeping expansion here avoids duplicating path and secret handling in each
entry point.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml


_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _expand(value: Any) -> Any:
    if isinstance(value, str):
        return _ENV_PATTERN.sub(lambda match: os.getenv(match.group(1), ""), value)
    if isinstance(value, dict):
        return {key: _expand(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_expand(item) for item in value]
    return value


def load_config(config_path: str | Path = "config/settings.yaml") -> dict:
    """Load YAML configuration and expand environment variable references."""
    path = Path(config_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {path}")
    with path.open("r", encoding="utf-8") as file:
        return _expand(yaml.safe_load(file) or {})


def get_setting(config: dict, path: str, default: Any = None) -> Any:
    """Read a dotted setting path from a loaded configuration."""
    value: Any = config.get("settings", {})
    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            return default
        value = value[key]
    return default if value is None else value


def resolve_path(config_path: str | Path, configured_path: str) -> Path:
    """Resolve a project-relative path next to the configuration file."""
    path = Path(configured_path).expanduser()
    if path.is_absolute():
        return path
    return Path(config_path).expanduser().resolve().parent.parent / path
