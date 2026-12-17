# OZ-001: gitignore subset matcher and glob translation (**, *, ?, negation, anchoring, dir-only)
from __future__ import annotations

import re
from functools import lru_cache
from typing import Iterable, List, Pattern


def translate(pat: str) -> str:
    """Translate a glob (with ** support) to a regex fragment. '/' is never matched by * or ?."""
    i, n = 0, len(pat)
    out: List[str] = []
    while i < n:
        c = pat[i]
        if c == "*":
            if pat[i : i + 2] == "**":
                j = i + 2
                while j < n and pat[j] == "*":
                    j += 1
                prev_slash = i == 0 or pat[i - 1] == "/"
                if prev_slash and j < n and pat[j] == "/":
                    out.append("(?:.*/)?")
                    i = j + 1
                    continue
                if prev_slash and j == n:
                    out.append(".*")
                    i = j
                    continue
                out.append("[^/]*")
                i = j
                continue
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c == "[":
            j = i + 1
            if j < n and pat[j] in "!^":
                j += 1
            if j < n and pat[j] == "]":
                j += 1
            while j < n and pat[j] != "]":
                j += 1
            if j >= n:
                out.append(re.escape(c))
                i += 1
            else:
                body = pat[i + 1 : j]
                if body and body[0] in "!^":
                    body = "^" + body[1:]
                body = body.replace("\\", "\\\\")
                out.append("[" + body + "]")
                i = j + 1
        elif c == "\\" and i + 1 < n:
            out.append(re.escape(pat[i + 1]))
            i += 2
        else:
            out.append(re.escape(c))
            i += 1
    return "".join(out)


@lru_cache(maxsize=512)
def _glob_regex(pattern: str) -> Pattern[str]:
    p = pattern.replace("\\", "/") if "\\" in pattern and "[" not in pattern else pattern
    while p.startswith("./"):
        p = p[2:]
    p = p.lstrip("/")
    return re.compile(translate(p) + r"\Z", re.DOTALL | re.IGNORECASE)  # OZ-001: spec/test globs ignore case


def glob_match(pattern: str, path: str) -> bool:
    """Match a POSIX relative path against a root-anchored glob (supports **)."""
    return _glob_regex(pattern).match(path) is not None


class _Rule:
    __slots__ = ("rx", "neg", "dir_only")

    def __init__(self, rx: Pattern[str], neg: bool, dir_only: bool) -> None:
        self.rx = rx
        self.neg = neg
        self.dir_only = dir_only


class GitIgnore:
    """Subset of .gitignore: comments, blanks, * ? ** [..], trailing / (dir only), leading / (anchored), ! negation."""

    def __init__(self, lines: Iterable[str] = ()) -> None:
        self.rules: List[_Rule] = []
        for raw in lines:
            rule = self._compile(raw)
            if rule is not None:
                self.rules.append(rule)

    @staticmethod
    def _compile(raw: str):
        line = raw.rstrip("\r\n")
        stripped = line.rstrip(" ")
        if stripped.endswith("\\") and len(stripped) < len(line):
            stripped += " "
        line = stripped
        if not line or line.startswith("#"):
            return None
        neg = False
        if line.startswith("!"):
            neg = True
            line = line[1:]
        dir_only = False
        if line.endswith("/"):
            dir_only = True
            line = line.rstrip("/")
        if not line:
            return None
        anchored = "/" in line
        line = line.lstrip("/")
        if not line:
            return None
        body = translate(line)
        rx = re.compile(("" if anchored else "(?:.*/)?") + body + r"\Z", re.DOTALL)
        return _Rule(rx, neg, dir_only)

    def _match(self, path: str, is_dir: bool) -> bool:
        result = False
        for rule in self.rules:
            if rule.dir_only and not is_dir:
                continue
            if rule.rx.match(path):
                result = not rule.neg
        return result

    def ignored(self, path: str, is_dir: bool = False, check_parents: bool = False) -> bool:
        if not self.rules:
            return False
        if check_parents:
            parts = path.split("/")
            for k in range(1, len(parts)):
                if self._match("/".join(parts[:k]), True):
                    return True
        return self._match(path, is_dir)
