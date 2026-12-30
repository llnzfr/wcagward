"""Configuration loading and validation for wcagward."""

from __future__ import annotations

from fnmatch import fnmatch
import json
from pathlib import Path
from typing import Any

from .rules import FAIL_ON_VALUES, RULE_IDS

CONFIG_NAME = ".wcagward.json"
DEFAULT_FAIL_ON = "serious"
ALLOWED_KEYS = {"ignore", "disable_rules", "fail_on"}


class ConfigError(ValueError):
    """Raised when a configuration file is missing, invalid or malformed."""


def default_config() -> dict[str, Any]:
    return {"ignore": [], "disable_rules": [], "fail_on": DEFAULT_FAIL_ON}


def validate_config(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ConfigError("config must be a JSON object")
    unknown = sorted(set(data) - ALLOWED_KEYS)
    if unknown:
        raise ConfigError(f"unknown config key(s): {', '.join(unknown)}")
    config = default_config()
    ignore = data.get("ignore", [])
    if not isinstance(ignore, list) or not all(
        isinstance(item, str) and item.strip() for item in ignore
    ):
        raise ConfigError("'ignore' must be a list of non-empty strings")
    config["ignore"] = [item.strip() for item in ignore]
    disable_rules = data.get("disable_rules", [])
    if not isinstance(disable_rules, list) or not all(
        isinstance(item, str) for item in disable_rules
    ):
        raise ConfigError("'disable_rules' must be a list of rule ids")
    bad = sorted(set(disable_rules) - RULE_IDS)
    if bad:
        raise ConfigError(f"unknown rule id(s) in disable_rules: {', '.join(bad)}")
    config["disable_rules"] = list(disable_rules)
    fail_on = data.get("fail_on", DEFAULT_FAIL_ON)
    if fail_on not in FAIL_ON_VALUES:
        raise ConfigError(
            f"'fail_on' must be one of: {', '.join(FAIL_ON_VALUES)}"
        )
    config["fail_on"] = fail_on
    return config


def _read_config(target: Path) -> dict[str, Any]:
    try:
        raw = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config {target}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {target}: {exc}") from exc
    return validate_config(data)


def load_config(path: str | None = None, base: Path | None = None) -> dict[str, Any]:
    if path:
        target = Path(path)
        if not target.is_file():
            raise ConfigError(f"config file not found: {target}")
        return _read_config(target)
    if base is not None:
        target = Path(base) / CONFIG_NAME
        if target.is_file():
            return _read_config(target)
    return default_config()


def _normalise(path: str) -> str:
    value = path.replace("\\", "/").strip()
    while value.startswith("./"):
        value = value[2:]
    return value


def glob_match(rel_path: str, pattern: str) -> bool:
    rel = _normalise(rel_path)
    pat = _normalise(pattern).rstrip("/")
    if not pat:
        return False
    base = rel.rsplit("/", 1)[-1]
    if fnmatch(rel, pat) or fnmatch(base, pat):
        return True
    if not any(char in pat for char in "*?["):
        return rel == pat or rel.startswith(pat + "/") or base == pat
    if pat.endswith("/**"):
        prefix = pat[:-3].rstrip("/")
        return rel == prefix or rel.startswith(prefix + "/")
    return False


def is_ignored(rel_path: str, patterns: list[str]) -> bool:
    return any(glob_match(rel_path, pattern) for pattern in patterns)
