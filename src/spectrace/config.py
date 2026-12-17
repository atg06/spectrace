# OZ-006: configuration loading (spectrace.toml, .spectrace.json, pyproject.toml) and validation
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from .model import ISSUE_KINDS, Config

KNOWN_KEYS = (
    "specs",
    "tests",
    "exclude",
    "prefixes",
    "require",
    "fail_on",
    "min_tested",
    "min_implemented",
)
_PREFIX_RE = re.compile(r"^[A-Z][A-Z0-9]{0,11}$")


class ConfigError(Exception):
    """Invalid or unreadable configuration (exit code 2)."""


def _toml_loader():
    try:
        import tomllib  # type: ignore

        return tomllib
    except ImportError:
        pass
    try:
        import tomli  # type: ignore

        return tomli
    except ImportError:
        return None


def _parse_toml(path: str, text: str) -> Dict[str, Any]:
    loader = _toml_loader()
    if loader is None:
        raise ConfigError(
            "cannot read %s: TOML needs Python 3.11+ or the 'tomli' package; "
            "use a .spectrace.json file instead" % path
        )
    try:
        return loader.loads(text)
    except Exception as exc:  # tomllib.TOMLDecodeError
        raise ConfigError("invalid TOML in %s: %s" % (path, exc))


def _read(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            return fh.read().decode("utf-8-sig", errors="replace")
    except OSError as exc:
        raise ConfigError("cannot read config file %s: %s" % (path, exc.strerror or exc))


def _load_file(path: str, explicit: bool) -> Optional[Dict[str, Any]]:
    """Return the raw settings table from path, or None when it has no spectrace settings."""
    name = os.path.basename(path).lower()
    text = _read(path)
    if name == "pyproject.toml":
        if explicit or "[tool.spectrace" in text:
            data = _parse_toml(path, text)
            table = data.get("tool", {}).get("spectrace") if isinstance(data.get("tool"), dict) else None
            if table is None:
                if explicit:
                    raise ConfigError("%s has no [tool.spectrace] section" % path)
                return None
            if not isinstance(table, dict):
                raise ConfigError("[tool.spectrace] in %s must be a table" % path)
            return table
        return None
    if name.endswith(".toml"):
        return _parse_toml(path, text)
    try:
        data = json.loads(text) if text.strip() else {}
    except ValueError as exc:
        raise ConfigError("invalid JSON in %s: %s" % (path, exc))
    if not isinstance(data, dict):
        raise ConfigError("config in %s must be an object" % path)
    return data


def _str_list(key: str, value: Any, source: str) -> List[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError("config key '%s' must be a list of strings (in %s)" % (key, source))
    return list(value)


def _percent(key: str, value: Any, source: str):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError("config key '%s' must be a number from 0 to 100 (in %s)" % (key, source))
    if value < 0 or value > 100 or value != value:
        raise ConfigError("config key '%s' must be between 0 and 100 (in %s)" % (key, source))
    return value


def validate_choice(key: str, values: List[str], allowed: Tuple[str, ...], source: str) -> None:
    for v in values:
        if v not in allowed:
            raise ConfigError(
                "config key '%s' has invalid value %r (allowed: %s) (in %s)"
                % (key, v, ", ".join(allowed), source)
            )


def build_config(table: Dict[str, Any], source: str, warnings: List[str]) -> Config:
    cfg = Config()
    for key in table:
        if key not in KNOWN_KEYS:
            warnings.append("unknown config key '%s' in %s (ignored)" % (key, source))
    for key in ("specs", "tests", "exclude"):
        if key in table:
            # OZ-006: config globs always use "/"; any "\\" is normalised on load
            setattr(cfg, key, [g.replace("\\", "/") for g in _str_list(key, table[key], source)])
    if "prefixes" in table:
        prefixes = _str_list("prefixes", table["prefixes"], source)
        for p in prefixes:
            if not _PREFIX_RE.match(p):
                raise ConfigError(
                    "config key 'prefixes' has invalid prefix %r (use e.g. \"REQ\") (in %s)" % (p, source)
                )
        cfg.prefixes = prefixes
    if "require" in table:
        cfg.require = _str_list("require", table["require"], source)
        validate_choice("require", cfg.require, ("code", "test"), source)
    if "fail_on" in table:
        cfg.fail_on = _str_list("fail_on", table["fail_on"], source)
        validate_choice("fail_on", cfg.fail_on, ISSUE_KINDS, source)
    for key in ("min_tested", "min_implemented"):
        if key in table:
            setattr(cfg, key, _percent(key, table[key], source))
    return cfg


def load_config(root: str, explicit: Optional[str] = None) -> Tuple[Config, List[str], Optional[str]]:
    """Return (config, warnings, source path or None)."""
    warnings: List[str] = []
    if explicit:
        if not os.path.isfile(explicit):
            raise ConfigError("config file not found: %s" % explicit)
        table = _load_file(explicit, True)
        return build_config(table or {}, explicit, warnings), warnings, explicit
    for name in ("spectrace.toml", ".spectrace.json", "pyproject.toml"):
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            continue
        table = _load_file(path, False)
        if table is None:
            continue
        return build_config(table, name, warnings), warnings, path
    return Config(), warnings, None
