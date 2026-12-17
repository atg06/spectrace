# OZ-022: completion over git history (one scan per commit, exported with `git archive`)
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
from html import escape
from typing import Any, Dict, List

from .analyze import scan_project
from .config import ConfigError, load_config
from .util import clean_control

MAX_COMMITS = 500
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
_SHA = re.compile(r"^[0-9a-f]{40,64}$")


class HistoryError(Exception):
    """Git is missing, the folder is not a repository, or an archive is unsafe."""


def _git(root: str, *args: str) -> bytes:
    try:
        p = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.pager=cat", "-C", root, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           shell=False, timeout=120,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HistoryError("cannot run git: %s" % exc)
    if p.returncode != 0:
        raise HistoryError("git failed: %s" % p.stderr.decode("utf-8", "replace").strip()[:200])
    return p.stdout


def list_commits(root: str, limit: int) -> List[Dict[str, str]]:
    if not isinstance(limit, int) or not (1 <= limit <= MAX_COMMITS):
        raise HistoryError("limit must be between 1 and %d" % MAX_COMMITS)
    raw = _git(root, "log", "--first-parent", "-n", str(limit), "--format=%H%x1f%cs%x1f%s%x1e").decode("utf-8", "replace")
    out: List[Dict[str, str]] = []
    for rec in raw.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        parts = rec.split("\x1f", 2)
        if len(parts) != 3 or not _SHA.match(parts[0]):
            continue
        out.append({"sha": parts[0], "date": clean_control(parts[1]), "subject": clean_control(parts[2])[:100]})
    out.reverse()  # oldest first
    return out


def safe_extract(data: bytes, dest: str) -> None:
    """Extract regular files only; refuse names that leave dest, links, devices and oversized archives."""
    base = os.path.realpath(dest)
    total = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        for m in tar:
            if not (m.isreg() or m.isdir()):
                continue  # skip symlinks, hardlinks, devices
            total += m.size
            if total > MAX_ARCHIVE_BYTES:
                raise HistoryError("archive too large")
            target = os.path.realpath(os.path.join(base, m.name))
            try:
                inside = os.path.commonpath([base, target]) == base
            except ValueError:
                inside = False
            if not inside:
                raise HistoryError("unsafe path in archive: %r" % m.name)
            if m.isdir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            src = tar.extractfile(m)
            if src is None:
                continue
            with open(target, "wb") as fh:
                fh.write(src.read())


def collect(root: str, limit: int = 20) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    for c in list_commits(root, limit):
        data = _git(root, "archive", "--format=tar", c["sha"])
        with tempfile.TemporaryDirectory(prefix="spectrace-hist-") as tmp:
            safe_extract(data, tmp)
            try:
                config, _w, _s = load_config(tmp, None)
            except ConfigError:
                config = None
            if config is None:
                continue
            s = scan_project(tmp, config).summary
        done_pct = round(s.done * 100.0 / s.active, 1) if s.active else 100.0
        entries.append({"commit": c["sha"][:8], "sha": c["sha"], "date": c["date"], "subject": c["subject"],
                        "total": s.total, "active": s.active, "done": s.done, "done_pct": done_pct,
                        "implemented_pct": s.implemented_pct, "tested_pct": s.tested_pct})
    return entries


def render_json(entries: List[Dict[str, Any]]) -> str:
    return json.dumps({"tool": "spectrace", "kind": "history", "commits": entries}, indent=2) + "\n"


def render_text(entries: List[Dict[str, Any]]) -> str:
    if not entries:
        return "No commits to show.\n"
    out = ["%-8s  %-10s  %5s  %-22s  %s" % ("COMMIT", "DATE", "DONE", "CHART", "SUBJECT")]
    for e in entries:
        n = int(round(20 * e["done_pct"] / 100.0))
        out.append("%-8s  %-10s  %4.0f%%  [%s]  %s" % (e["commit"], e["date"], e["done_pct"],
                                                      "#" * n + "-" * (20 - n), clean_control(e["subject"])[:50]))
    return "\n".join(out).encode("ascii", "replace").decode("ascii") + "\n"


def render_html(entries: List[Dict[str, Any]]) -> str:
    w, h, pad = 640, 240, 36
    pts = []
    n = len(entries)
    for i, e in enumerate(entries):
        x = pad + (w - 2 * pad) * (i / (n - 1) if n > 1 else 0.5)
        y = h - pad - (h - 2 * pad) * e["done_pct"] / 100.0
        pts.append((x, y, e))
    line = " ".join("%.1f,%.1f" % (x, y) for x, y, _ in pts)
    dots = "".join('<circle cx="%.1f" cy="%.1f" r="4"><title>%s</title></circle>'
                   % (x, y, escape("%s %s: %s%% done - %s" % (e["commit"], e["date"], e["done_pct"], e["subject"])))
                   for x, y, e in pts)
    rows = "".join("<tr><td><code>%s</code></td><td>%s</td><td>%s%%</td><td>%s%%</td><td>%s%%</td><td>%s</td></tr>"
                   % tuple(escape(str(v)) for v in (e["commit"], e["date"], e["done_pct"], e["implemented_pct"],
                                                    e["tested_pct"], e["subject"])) for e in entries)
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>spectrace history</title>'
        '<style>body{font:15px system-ui,sans-serif;margin:24px;max-width:900px}td,th{padding:4px 10px;text-align:left}'
        'polyline{fill:none;stroke:#4f46e5;stroke-width:2}circle{fill:#4f46e5}</style></head><body>'
        "<h1>spectrace history</h1><p>Share of active requirements that are done, per commit (oldest left).</p>"
        '<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="Completion per commit">'
        '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#888"/><text x="4" y="%d" font-size="11">100%%</text>'
        '<text x="4" y="%d" font-size="11">0%%</text><polyline points="%s"/>%s</svg>'
        "<table><thead><tr><th>Commit</th><th>Date</th><th>Done</th><th>Implemented</th><th>Tested</th><th>Subject</th></tr></thead>"
        "<tbody>%s</tbody></table></body></html>\n"
    ) % (w, h, pad, h - pad, w - pad, h - pad, pad + 4, h - pad, line, dots, rows)
