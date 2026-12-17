# OZ-008: control characters in titles, paths and messages are shown as '?' (no forged report lines)
# OZ-008: human-readable terminal report (colors opt-in, ASCII fallback for non-Unicode consoles)
from __future__ import annotations

import sys
from typing import Any, Dict, List, Optional

from ..util import clean_control as _c

_CODES = {"green": "32", "yellow": "33", "red": "31", "dim": "2", "bold": "1", "cyan": "36"}
_STATUS_COLOR = {"done": "green", "untested": "yellow", "unimplemented": "red", "deprecated": "dim"}
BAR_WIDTH = 20
TITLE_MAX = 60


def supports_unicode(stream=None) -> bool:
    stream = stream if stream is not None else sys.stdout
    enc = getattr(stream, "encoding", None) or "ascii"
    try:
        "\u2588\u2591\u2022".encode(enc)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def _bar(pct: float, uni: bool) -> str:
    filled = int(round(BAR_WIDTH * pct / 100.0))
    full, empty = ("\u2588", "\u2591") if uni else ("#", "-")
    return "[" + full * filled + empty * (BAR_WIDTH - filled) + "]"


def render(report: Dict[str, Any], *, color: bool = False, unicode: Optional[bool] = None) -> str:
    uni = supports_unicode() if unicode is None else unicode

    def paint(text: str, name: str) -> str:
        if not color:
            return text
        return "\x1b[%sm%s\x1b[0m" % (_CODES[name], text)

    s = report["summary"]
    out: List[str] = []
    out.append(paint("spectrace %s" % report["version"], "bold") + " - " + _c(report["root"]))
    specs = report["spec_files"]
    out.append(
        "Specs: %s | %d files scanned" % (", ".join(_c(x) for x in specs) if specs else "(none found)", report["files_scanned"])
    )
    out.append("")
    out.append(paint("Summary", "bold"))
    out.append(
        "  Requirements  %d (%d active, %d deprecated)" % (s["total"], s["active"], s["deprecated"])
    )
    out.append(
        "  Status        %s  %s  %s"
        % (
            paint("%d done" % s["done"], "green"),
            paint("%d untested" % s["untested"], "yellow"),
            paint("%d unimplemented" % s["unimplemented"], "red"),
        )
    )
    out.append("  Implemented   %s %5.1f%%" % (_bar(s["implemented_pct"], uni), s["implemented_pct"]))
    out.append("  Tested        %s %5.1f%%" % (_bar(s["tested_pct"], uni), s["tested_pct"]))
    err = paint("%d error%s" % (s["errors"], "" if s["errors"] == 1 else "s"), "red" if s["errors"] else "green")
    warn = paint(
        "%d warning%s" % (s["warnings"], "" if s["warnings"] == 1 else "s"), "yellow" if s["warnings"] else "green"
    )
    out.append("  Issues        %s, %s" % (err, warn))
    out.append("")

    specs = report.get("by_spec") or []
    if specs:
        out.append(paint("By spec file", "bold"))
        for b in specs:
            out.append("  %s  %d active, %d done, impl %.0f%%, tested %.0f%%"
                       % (_c(b["file"]), b["active"], b["done"], b["implemented_pct"], b["tested_pct"]))
        out.append("")

    reqs = report["requirements"]
    if not reqs:
        out.append("No requirements found. Define IDs in a spec file (run `spectrace init` for help).")
    else:
        idw = max(2, max(len(r["id"]) for r in reqs))
        out.append(paint("Requirements", "bold"))
        out.append("  %-*s  %-13s  %4s  %4s  %s" % (idw, "ID", "STATUS", "CODE", "TEST", "TITLE"))
        for r in reqs:
            title = _c(r["title"])
            if len(title) > TITLE_MAX:
                title = title[: TITLE_MAX - 3].rstrip() + "..."
            status = r["status"]
            out.append(
                "  %-*s  %s  %4d  %4d  %s"
                % (
                    idw,
                    r["id"],
                    paint("%-13s" % status, _STATUS_COLOR.get(status, "dim")),
                    len(r["code_refs"]),
                    len(r["test_refs"]),
                    title,
                )
            )
    issues = report["issues"]
    if issues:
        out.append("")
        out.append(paint("Issues", "bold"))
        kinds: List[str] = []
        for i in issues:
            if i["kind"] not in kinds:
                kinds.append(i["kind"])
        for kind in kinds:
            group = [i for i in issues if i["kind"] == kind]
            sev = group[0]["severity"]
            out.append(
                "  " + paint("%s (%d)" % (kind, len(group)), "red" if sev == "error" else "yellow")
            )
            for i in group:
                loc = "%s:%s" % (_c(i["file"]), i["line"]) if i.get("file") else "-"
                out.append("    %s  %s" % (loc, _c(i["message"])))
    text = "\n".join(out) + "\n"
    if not uni:
        text = text.encode("ascii", "replace").decode("ascii")
    return text
