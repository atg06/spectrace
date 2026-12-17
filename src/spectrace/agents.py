# OZ-017: agent integration - `spectrace init --agents [FILE]` inserts or refreshes a marked snippet block
from __future__ import annotations

import os

from .util import atomic_write_bytes

START = "<!-- spectrace:start -->"
END = "<!-- spectrace:end -->"
DEFAULT_FILE = "AGENTS.md"

# Must stay identical to the ```markdown block in docs/integrations/AGENTS-snippet.md
# (tests/test_agents.py checks this).
SNIPPET = """\
## Requirement traceability (spectrace)

- This project uses spectrace. Requirements are defined in the spec files under `docs/` (see `spectrace.toml`).
- Every feature has a requirement ID. Put the ID in a comment on the code and on each test that implements or covers it.
- Before you say a task is done, run `spectrace check` from the project root and fix every reported issue.
- Use `spectrace show ID` to confirm that a requirement has status `done`.
- Do not invent IDs that the spec does not define.
"""


class AgentsFileError(Exception):
    """The target file has unusable markers or cannot be handled safely."""


def _block(newline: str) -> bytes:
    body = SNIPPET.rstrip("\n").split("\n")
    lines = [START] + body + [END]
    return newline.join(lines).encode("utf-8")


def merge_snippet(data: bytes) -> bytes:
    """Return `data` with the spectrace block inserted or refreshed; everything else is kept byte for byte."""
    start_b, end_b = START.encode(), END.encode()
    n_start, n_end = data.count(start_b), data.count(end_b)
    newline = "\r\n" if b"\r\n" in data else "\n"
    nl = newline.encode()
    if n_start == 0 and n_end == 0:
        if not data:
            return _block(newline) + nl
        sep = b"" if data.endswith(b"\n") else nl
        return data + sep + nl + _block(newline) + nl
    if n_start != 1 or n_end != 1:
        raise AgentsFileError(
            "expected exactly one %s and one %s marker, found %d and %d" % (START, END, n_start, n_end)
        )
    i = data.index(start_b)
    j = data.index(end_b)
    if j < i:
        raise AgentsFileError("%s appears before %s" % (END, START))
    return data[:i] + _block(newline) + data[j + len(end_b) :]


def _atomic_write_bytes(path: str, data: bytes) -> None:
    target = os.path.realpath(path)
    atomic_write_bytes(target, data, copy_mode_from=target)


def apply_agents(path: str) -> str:
    """Write the snippet into `path`. Returns 'created', 'updated' or 'unchanged'."""
    existed = os.path.exists(path)
    if existed and not os.path.isfile(path):
        raise AgentsFileError("not a regular file: %s" % path)
    old = b""
    if existed:
        with open(path, "rb") as fh:
            old = fh.read()
    new = merge_snippet(old)
    if not existed:
        parent = os.path.dirname(os.path.abspath(path))
        if not os.path.isdir(parent):
            raise AgentsFileError("directory does not exist: %s" % parent)
        _atomic_write_bytes(path, new)
        return "created"
    if new == old:
        return "unchanged"
    _atomic_write_bytes(path, new)
    return "updated"

