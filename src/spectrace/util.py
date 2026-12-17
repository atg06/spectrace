# OZ-014: atomic file writes (temp file + rename), shared by init, badge and --output
# OZ-015: badge output is written atomically through this helper
# OZ-007: output errors name the requested target, replace retries on Windows locks
# OZ-008: display-safe path and text helpers (invalid UTF-8 names, control characters)
from __future__ import annotations

import os
import re
import tempfile
import time
from typing import Optional

REPLACE_RETRIES = 5
REPLACE_DELAY = 0.05
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class OutputError(OSError):
    """An output file could not be written; str() is 'cannot write <target>: <reason>'."""

    def __init__(self, target: str, reason: str) -> None:
        super().__init__("cannot write %s: %s" % (target, reason))
        self.target = target
        self.reason = reason


def _reason(exc: BaseException) -> str:
    return getattr(exc, "strerror", None) or str(exc) or exc.__class__.__name__


def display_path(path: str) -> str:
    """Make a path safe to show and write as UTF-8: undecodable bytes become backslash escapes (bad\\xff.py)."""
    try:
        path.encode("utf-8")
        return path
    except UnicodeEncodeError:
        pass
    try:
        raw = path.encode("utf-8", "surrogateescape")
    except UnicodeEncodeError:
        raw = path.encode("utf-8", "backslashreplace")
    return raw.decode("utf-8", "backslashreplace")


def clean_control(text: str) -> str:
    """Replace control characters (C0 and DEL) with '?'."""
    return _CONTROL.sub("?", text)


def atomic_write_bytes(path: str, data: bytes, *, copy_mode_from: Optional[str] = None) -> None:
    """Write data to path via a temp file next to it and os.replace; raises OutputError(path, reason)."""
    directory = os.path.dirname(os.path.abspath(path))
    try:
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".spectrace-", suffix=".tmp")
    except OSError as exc:
        raise OutputError(path, _reason(exc))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        if copy_mode_from and os.path.exists(copy_mode_from):
            import shutil

            shutil.copymode(copy_mode_from, tmp)
        for attempt in range(REPLACE_RETRIES):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == REPLACE_RETRIES - 1:
                    raise
                time.sleep(REPLACE_DELAY)
    except BaseException as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        if isinstance(exc, OutputError) or not isinstance(exc, OSError):
            raise
        raise OutputError(path, _reason(exc))


def atomic_write(path: str, text: str, encoding: str = "utf-8") -> None:
    """Write text to path atomically (UTF-8 by default; unencodable characters never abort the write)."""
    atomic_write_bytes(path, text.encode(encoding, "backslashreplace"))


class UnsafePath(ValueError):
    """A user supplied relative path escapes the project root."""


def safe_join(root: str, rel: str) -> str:
    """Join rel under root; reject absolute paths, drive letters, '..' escapes and symlink escapes."""
    if not rel or "\x00" in rel or os.path.isabs(rel) or os.path.splitdrive(rel)[0]:
        raise UnsafePath("path must be relative to the project: %r" % rel)
    base = os.path.realpath(root)
    full = os.path.realpath(os.path.join(base, rel))
    try:
        common = os.path.commonpath([base, full])
    except ValueError:  # different drives
        raise UnsafePath("path escapes the project directory: %r" % rel)
    if os.path.normcase(common) != os.path.normcase(base) or os.path.normcase(full) == os.path.normcase(base):
        raise UnsafePath("path escapes the project directory: %r" % rel)
    return full
