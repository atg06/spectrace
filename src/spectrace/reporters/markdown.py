# OZ-010: Markdown report
"""Markdown report: summary table, traceability matrix, issues. Pure stdlib."""
from __future__ import annotations

import re

_CTRL = re.compile("[\x00-\x1f\x7f\x85\u2028\u2029]")
MAX_REFS_IN_CELL = 3

_STATUS = {
    "done": "✅ done",
    "untested": "⚠️ untested",
    "unimplemented": "❌ unimplemented",
    "deprecated": "➖ deprecated",
}
_KIND_TITLES = {
    "unimplemented": "Unimplemented",
    "untested": "Untested",
    "orphan": "Orphan references",
    "duplicate": "Duplicate definitions",
    "claimed_untested": "Checked but not done",
    "deprecated_referenced": "Deprecated but still referenced",
}
_KIND_ORDER = list(_KIND_TITLES)


def _safe(text) -> str:
    """Replace control characters (CR, LF, C0, DEL, NEL, LS/PS) with a visible ``?``."""
    return _CTRL.sub("?", "" if text is None else str(text))


def esc(text) -> str:
    """Escape text for a Markdown table cell / inline use."""
    s = _safe(text)
    s = s.replace("\\", "\\\\").replace("|", "\\|").replace("`", "\\`")
    s = s.replace("<", "&lt;").replace(">", "&gt;")
    for ch in "*_[]":
        s = s.replace(ch, "\\" + ch)
    return s


def _code(text, table: bool = True) -> str:
    """Code span that survives backticks and pipes (fence longer than any backtick run)."""
    s = _safe(text)
    if table:
        s = s.replace("|", "\\|")
    runs = re.findall("`+", s)
    fence = "`" * (max(map(len, runs)) + 1 if runs else 1)
    pad = " " if s.startswith("`") or s.endswith("`") else ""
    return f"{fence}{pad}{s}{pad}{fence}"


def root_name(root) -> str:
    """Folder name only (handles / and \\ separators, ignores trailing ones)."""
    parts = [p for p in re.split(r"[\\/]+", str(root or "")) if p]
    return parts[-1] if parts else ""


def _loc(ref) -> str:
    f = (ref or {}).get("file", "")
    line = (ref or {}).get("line")
    return f"{f}:{line}" if line else str(f)


def _refs_cell(refs) -> str:
    refs = refs or []
    if not refs:
        return "–"
    shown = "<br>".join(_code(_loc(r)) for r in refs[:MAX_REFS_IN_CELL])
    extra = len(refs) - MAX_REFS_IN_CELL
    if extra > 0:
        shown += f"<br>+{extra} more"
    return shown


def _pct(v) -> str:
    try:
        return f"{float(v):.1f}%"
    except (TypeError, ValueError):
        return "n/a"


def render(report: dict, *, color: bool = False) -> str:
    """Render ``report`` as GitHub-flavoured Markdown. ``color`` is ignored."""
    report = report or {}
    s = report.get("summary") or {}
    issues_count = s.get("issues") or {}
    reqs = report.get("requirements") or []
    issues = report.get("issues") or []
    out = ["# spectrace report", ""]

    errors, warnings = s.get("errors", 0), s.get("warnings", 0)
    if not reqs:
        out += ["_No requirements found. Add requirement IDs (e.g. `REQ-001`) to a spec file._", ""]
    elif not errors and not warnings:
        out += ["✅ **Every requirement is implemented and tested.**", ""]
    elif errors:
        out += [f"❌ **{errors} error(s), {warnings} warning(s).**", ""]
    else:
        out += [f"⚠️ **{warnings} warning(s).**", ""]

    out += [
        "## Summary",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Requirements | {s.get('total', len(reqs))} |",
        f"| ✅ Done | {s.get('done', 0)} |",
        f"| ⚠️ Untested | {s.get('untested', 0)} |",
        f"| ❌ Unimplemented | {s.get('unimplemented', 0)} |",
        f"| ➖ Deprecated | {s.get('deprecated', 0)} |",
        f"| Implemented | {_pct(s.get('implemented_pct', 100.0))} |",
        f"| Tested | {_pct(s.get('tested_pct', 100.0))} |",
        f"| Errors / warnings | {errors} / {warnings} |",
        "",
        "## Traceability matrix",
        "",
    ]
    if reqs:
        out += ["| ID | Title | Status | Code | Tests |", "| --- | --- | --- | --- | --- |"]
        for r in reqs:
            status = str(r.get("status", ""))
            out.append(
                "| {id} | {title} | {status} | {code} | {tests} |".format(
                    id=f"`{esc(r.get('id', '')).replace(chr(92), '')}`",
                    title=esc(r.get("title", "")),
                    status=_STATUS.get(status, esc(status)),
                    code=_refs_cell(r.get("code_refs")),
                    tests=_refs_cell(r.get("test_refs")),
                )
            )
    else:
        out.append("_No requirements._")
    specs = report.get("by_spec") or []
    if specs:
        out += ["", "## By spec file", "", "| Spec | Active | Done | Untested | Unimplemented | Implemented | Tested |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for b in specs:
            out.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                _code(b.get("file", "")), b.get("active", 0), b.get("done", 0), b.get("untested", 0),
                b.get("unimplemented", 0), _pct(b.get("implemented_pct", 100.0)), _pct(b.get("tested_pct", 100.0))))
    out += ["", "## Issues", ""]
    if not issues:
        out.append("No issues. ✅")
    else:
        by_kind = {}
        for i in issues:
            by_kind.setdefault(i.get("kind", "other"), []).append(i)
        kinds = [k for k in _KIND_ORDER if k in by_kind] + [k for k in by_kind if k not in _KIND_ORDER]
        for k in kinds:
            items = by_kind[k]
            out += [f"### {_KIND_TITLES.get(k, esc(k))} ({len(items)})", ""]
            for i in items:
                mark = "❌" if i.get("severity") == "error" else "⚠️"
                loc = _loc(i) if i.get("file") else ""
                out.append(f"- {mark} {(_code(loc, table=False) + ' – ') if loc else ''}{esc(i.get('message', ''))}")
            out.append("")
        if out[-1] == "":
            out.pop()
    foot = f"Generated by spectrace v{esc(report.get('version', ''))}"
    if report.get("generated"):
        foot += f" on {esc(report['generated'])}"
    elif root_name(report.get("root")):
        foot += f" for {_code(root_name(report['root']), table=False)}"  # OZ-010: folder name only
    out += ["", "---", f"<sub>{foot}</sub>", ""]
    return "\n".join(out)
