# OZ-001: file discovery (default excludes, config exclude, root .gitignore, binary/large skip, no symlinked dirs)
# OZ-001: loop guard (resolved path + device/inode), no Windows junctions/reparse points, utf-8-sig text
from __future__ import annotations

import os
import stat
from typing import List, Optional, Set, Tuple

from .gitignore import GitIgnore
from .model import Config

DEFAULT_EXCLUDES = frozenset(
    [
        ".git",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "dist",
        "build",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        "target",
        ".next",
        "coverage",
        "spectrace-skeletons",  # OZ-020: generated test skeletons never count as references
    ]
)
MAX_FILE_SIZE = 2 * 1024 * 1024
BINARY_SNIFF = 8192


def _excluded_dir_name(name: str) -> bool:
    return name in DEFAULT_EXCLUDES or name.endswith(".egg-info")


def load_gitignore(root: str) -> GitIgnore:
    path = os.path.join(root, ".gitignore")
    try:
        with open(path, "rb") as fh:
            text = fh.read().decode("utf-8-sig", errors="replace")
    except OSError:
        return GitIgnore()
    return GitIgnore(text.split("\n"))


def _is_reparse_point(entry: "os.DirEntry[str]") -> bool:
    """True for Windows junctions / reparse points (never entered). Always False for plain POSIX dirs."""
    try:
        isjunction = getattr(entry, "is_junction", None)  # Python >= 3.12
        if isjunction is not None and isjunction():
            return True
        st = entry.stat(follow_symlinks=False)
    except OSError:
        return False
    return bool(getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _dir_identity(path: str) -> Tuple[str, Tuple[int, int]]:
    real = os.path.normcase(os.path.realpath(path))
    try:
        st = os.stat(path)
        return real, (st.st_dev, st.st_ino) if st.st_ino else (0, 0)
    except OSError:
        return real, (0, 0)


def walk(root: str, config: Config) -> List[str]:
    """Return sorted POSIX-style relative paths of candidate files under root."""
    gi = load_gitignore(root)
    ex = GitIgnore(config.exclude)
    found: List[str] = []
    seen_paths: Set[str] = set()
    seen_ids: Set[Tuple[int, int]] = set()

    def first_visit(path: str) -> bool:
        real, ident = _dir_identity(path)
        if real in seen_paths or (ident != (0, 0) and ident in seen_ids):
            return False
        seen_paths.add(real)
        if ident != (0, 0):
            seen_ids.add(ident)
        return True

    def visit(abs_dir: str, rel_dir: str) -> None:
        if not first_visit(abs_dir):
            return
        try:
            entries = sorted(os.scandir(abs_dir), key=lambda e: e.name)
        except OSError:
            return
        for entry in entries:
            rel = rel_dir + entry.name
            try:
                if entry.is_symlink():
                    if entry.is_dir():
                        continue  # never follow symlinked directories
                    is_dir = False
                    if not entry.is_file():
                        continue
                else:
                    is_dir = entry.is_dir(follow_symlinks=False)
                    if not is_dir and not entry.is_file(follow_symlinks=False):
                        continue
            except OSError:
                continue
            if is_dir:
                if _excluded_dir_name(entry.name) or _is_reparse_point(entry):
                    continue
                if gi.ignored(rel, True) or ex.ignored(rel, True):
                    continue
                visit(entry.path, rel + "/")
            else:
                if entry.name == ".git":
                    continue
                if gi.ignored(rel, False) or ex.ignored(rel, False):
                    continue
                found.append(rel)

    visit(root, "")
    found.sort()
    return found


def read_text(root: str, rel: str) -> Optional[str]:
    """Read a file as text. None when binary (NUL in first 8 KiB), too large, or unreadable."""
    path = os.path.join(root, *rel.split("/"))
    try:
        if os.path.getsize(path) > MAX_FILE_SIZE:
            return None
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    if b"\x00" in data[:BINARY_SNIFF]:
        return None
    return data.decode("utf-8-sig", errors="replace")
