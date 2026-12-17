# OZ-007: reporter registry; format name -> module, loaded lazily via importlib
from __future__ import annotations

import importlib
from types import ModuleType
from typing import Any, Dict

FORMATS = {
    "text": "text",
    "json": "json_",
    "markdown": "markdown",
    "html": "html",
    "github": "github",
    "sarif": "sarif",
    "badge": "badge",
}


class ReporterUnavailable(Exception):
    """The requested reporter module cannot be loaded."""


def get_reporter(name: str) -> ModuleType:
    try:
        module_name = FORMATS[name]
    except KeyError:
        raise ReporterUnavailable("unknown format %r" % name)
    try:
        return importlib.import_module("%s.%s" % (__name__, module_name))
    except ImportError as exc:
        raise ReporterUnavailable("format %r is unavailable: %s" % (name, exc))


def render(name: str, report: Dict[str, Any], *, color: bool = False) -> str:
    return get_reporter(name).render(report, color=color)
