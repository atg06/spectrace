# OZ-002: spec file detection and requirement definition parsing
# OZ-003: deprecated markers and checkbox state
from __future__ import annotations

import re
from typing import List, Optional

from .gitignore import glob_match
from .model import Config, Definition

ID_PATTERN = r"[A-Z][A-Z0-9]{0,11}-\d{1,6}"
EXCLUDED_BASENAMES = ("readme.md", "changelog.md", "contributing.md")

_CORE = (
    r"(?P<open>(?:\*\*|__|`|\[|~~)*)"
    r"(?P<id>" + ID_PATTERN + r")"
    r"(?P<close>(?:\*\*|__|`|\]|~~)*)"
    r"(?![A-Za-z0-9_])"
)
_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+" + _CORE)
_LIST = re.compile(
    r"^[ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+(?:\[(?P<chk>[ xX])\][ \t]+)?" + _CORE
)
_TABLE = re.compile(r"^[ \t]*\|[ \t]*" + _CORE)
_WORDS = r"(?:deprecated|dropped|removed|wontfix)"
# Only explicit markers count: [word], (word), "status: word", "@word".
_DEPRECATED = re.compile(
    r"\[" + _WORDS + r"\]|\(" + _WORDS + r"\)|\bstatus[ \t]*:[ \t]*" + _WORDS + r"\b|(?<![A-Za-z0-9_])@" + _WORDS + r"\b",
    re.IGNORECASE,
)
_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_EMPHASIS = re.compile(r"\*+|`|~~|(?<![A-Za-z0-9])_+|_+(?![A-Za-z0-9])")
_LEAD_SEP = re.compile(r"^[\s:.\-\u2013\u2014)]+")
MAX_TITLE = 120


def is_spec_file(path: str, config: Config) -> bool:
    base = path.rsplit("/", 1)[-1].lower()
    if base in EXCLUDED_BASENAMES:
        return False
    return any(glob_match(g, path) for g in config.specs)


def _clean_title(text: str) -> str:
    text = _LINK.sub(r"\1", text)
    text = _EMPHASIS.sub("", text)
    text = _LEAD_SEP.sub("", text)
    text = re.sub(r"\s+#+\s*$", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_TITLE].rstrip()


def parse_line(line: str) -> Optional[dict]:
    """Return {id, title, checked, deprecated} if the line defines a requirement."""
    m = _HEADING.match(line)
    kind = "heading"
    if not m:
        m = _LIST.match(line)
        kind = "list"
    if not m:
        m = _TABLE.match(line)
        kind = "table"
    if not m:
        return None
    chk = m.groupdict().get("chk")
    checked: Optional[bool] = None
    if chk is not None:
        checked = chk in ("x", "X")
    rest = line[m.end() :]
    if kind == "table":
        parts = rest.split("|")
        title = _clean_title(parts[0])
        if not title and len(parts) > 1:
            title = _clean_title(parts[1])
    else:
        title = _clean_title(rest)
    deprecated = bool(_DEPRECATED.search(line)) or (
        "~~" in m.group("open") and "~~" in m.group("close")
    )
    return {
        "id": m.group("id"),
        "title": title,
        "checked": checked,
        "deprecated": deprecated,
    }


def parse_spec(path: str, text: str) -> List[Definition]:
    defs: List[Definition] = []
    fence: Optional[str] = None
    for lineno, raw in enumerate(text.split("\n"), 1):
        line = raw.rstrip("\r")
        fm = _FENCE.match(line)
        if fm:
            marker = fm.group(1)
            if fence is None:
                fence = marker[0]
            elif marker[0] == fence:
                fence = None
            continue
        if fence is not None:
            continue
        info = parse_line(line)
        if info is None:
            continue
        defs.append(
            Definition(
                id=info["id"],
                title=info["title"],
                file=path,
                line=lineno,
                checked=info["checked"],
                deprecated=info["deprecated"],
            )
        )
    return defs
