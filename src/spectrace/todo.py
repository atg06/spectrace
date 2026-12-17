# OZ-019: `todo` command - prioritised work list built from a report dict
from __future__ import annotations

from typing import Any, Dict, List

from .model import natural_key
from .util import clean_control

PRIORITY_LABEL = {1: "P1 critical", 2: "P2 normal"}


def build_todo(report: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Work items sorted by priority, then requirement ID.

    P1: unimplemented requirement, requirement checked [x] but not done, duplicate definition, orphan reference.
    P2: implemented requirement that has no test yet.
    """
    items: List[Dict[str, Any]] = []
    for r in report.get("requirements", []):
        status = r.get("status")
        if status not in ("unimplemented", "untested"):
            continue
        claimed = r.get("checked") is True
        if status == "unimplemented":
            action, prio, reason = "implement", 1, "no code implements it"
        else:
            action, prio, reason = "write test", 2, "has code but no tests"
        if claimed:
            prio, reason = 1, reason + "; spec says it is done ([x])"
        d = r.get("defined_at") or {}
        items.append({"id": r["id"], "title": clean_control(r.get("title", "")), "priority": prio,
                      "action": action, "reason": reason, "file": d.get("file"), "line": d.get("line")})
    for i in report.get("issues", []):
        if i.get("kind") in ("duplicate", "orphan"):
            items.append({"id": i["id"], "title": clean_control(i.get("message", "")), "priority": 1,
                          "action": "fix duplicate" if i["kind"] == "duplicate" else "fix orphan reference",
                          "reason": i["kind"], "file": i.get("file"), "line": i.get("line")})
    items.sort(key=lambda x: (x["priority"], natural_key(x["id"]), x["action"], x["file"] or "", x["line"] or 0))
    return items


def render_text(items: List[Dict[str, Any]]) -> str:
    if not items:
        return "Nothing to do. Every active requirement is implemented and tested.\n"
    out = ["%d item%s to do" % (len(items), "" if len(items) == 1 else "s"), ""]
    for it in items:
        loc = "%s:%s" % (clean_control(str(it["file"])), it["line"]) if it["file"] else "-"
        out.append("[P%d] %-8s %s  %s" % (it["priority"], it["id"], it["action"], clean_control(it["title"])))
        out.append("       %s  (%s)" % (loc, it["reason"]))
    return "\n".join(out) + "\n"


def _md(s: str) -> str:
    s = clean_control(str(s)).replace("|", "\\|").replace("`", "'")
    return s.replace("<", "&lt;").replace(">", "&gt;")


def render_markdown(items: List[Dict[str, Any]]) -> str:
    if not items:
        return "# spectrace todo\n\nNothing to do.\n"
    out = ["# spectrace todo", "", "| Priority | ID | Action | Title | Where |", "|---|---|---|---|---|"]
    for it in items:
        loc = "%s:%s" % (it["file"], it["line"]) if it["file"] else "-"
        out.append("| P%d | %s | %s | %s | %s |" % (it["priority"], _md(it["id"]), it["action"], _md(it["title"]), _md(loc)))
    return "\n".join(out) + "\n"
