# OZ-004: reference extraction and test/doc/code file classification
from __future__ import annotations

import re
from typing import Iterable, List, Set, Tuple

from .gitignore import glob_match
from .model import Config, FileRef

_TOKEN = re.compile(r"(?<![A-Za-z0-9_-])([A-Z][A-Z0-9]{0,11})-\d{1,6}(?![A-Za-z0-9_])")
DOC_SUFFIXES = (".md", ".rst", ".txt", ".adoc")
IGNORE_MARK = "spectrace:ignore"
SKELETON_MARK = "spectrace-skeleton"  # OZ-020: files carrying this near the top are not scanned for refs
SKELETON_SNIFF = 400


def is_test_file(path: str, config: Config) -> bool:
    return any(glob_match(g, path) for g in config.tests)


def classify(path: str, config: Config) -> str:
    if is_test_file(path, config):
        return "test"
    if path.lower().endswith(DOC_SUFFIXES):
        return "doc"
    return "code"


def extract_refs(path: str, text: str, prefixes: Iterable[str], config: Config) -> List[FileRef]:
    known = set(prefixes)
    if not known:
        return []
    kind = classify(path, config)
    seen: Set[Tuple[int, str]] = set()
    out: List[FileRef] = []
    for lineno, raw in enumerate(text.split("\n"), 1):
        if "-" not in raw or IGNORE_MARK in raw:
            continue
        for m in _TOKEN.finditer(raw):
            if m.group(1) not in known:
                continue
            ident = m.group(0)
            key = (lineno, ident)
            if key in seen:
                continue
            seen.add(key)
            out.append(FileRef(id=ident, file=path, line=lineno, kind=kind))
    return out
