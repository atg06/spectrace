# OZ-011: HTML report
"""Single-file, self-contained HTML report. Pure stdlib, zero external requests."""
from __future__ import annotations

import json
import re
from html import escape as _esc

# OZ-011: control characters (CR, LF, C0, DEL, NEL, LS/PS) are shown as a visible "?"
_CTRL = re.compile("[\x00-\x1f\x7f\x85\u2028\u2029]")


def root_name(root) -> str:
    """Folder name only (handles / and \\ separators, ignores trailing ones)."""
    parts = [p for p in re.split(r"[\\/]+", str(root or "")) if p]
    return parts[-1] if parts else ""

_ORDER = ("done", "untested", "unimplemented", "deprecated")
_LABEL = {"done": "Done", "untested": "Untested", "unimplemented": "Unimplemented", "deprecated": "Deprecated"}
_KIND_TITLES = {
    "unimplemented": "Unimplemented", "untested": "Untested", "orphan": "Orphan reference",
    "duplicate": "Duplicate definition", "claimed_untested": "Checked but not done",
    "deprecated_referenced": "Deprecated but referenced",
}


def esc(v) -> str:
    return _esc(_CTRL.sub("?", "" if v is None else str(v)), quote=True)


def json_for_script(data) -> str:
    """JSON safe to embed inside <script type="application/json">."""
    if isinstance(data, dict) and "root" in data:  # OZ-011: never embed the absolute root path
        data = dict(data, root=root_name(data["root"]))
    s = json.dumps(data, ensure_ascii=False, sort_keys=False)
    return (s.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
             .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def _loc(ref) -> str:
    f = (ref or {}).get("file", "")
    line = (ref or {}).get("line")
    return f"{f}:{line}" if line else str(f)


def _pct(v) -> float:
    try:
        return max(0.0, min(100.0, float(v)))
    except (TypeError, ValueError):
        return 0.0


def _ref_list(title: str, refs) -> str:
    if not refs:
        return f'<div class="refs"><h4>{title} <span class="n">0</span></h4><p class="none">none</p></div>'
    items = "".join(f"<li><code>{esc(_loc(r))}</code></li>" for r in refs)
    return f'<div class="refs"><h4>{title} <span class="n">{len(refs)}</span></h4><ul>{items}</ul></div>'


def _row(i: int, r: dict) -> str:
    status = str(r.get("status", ""))
    code, tests, docs = r.get("code_refs") or [], r.get("test_refs") or [], r.get("doc_refs") or []
    d = r.get("defined_at") or {}
    hay = " ".join([str(r.get("id", "")), str(r.get("title", "")), status]
                   + [_loc(x) for x in code + tests + docs]).lower()
    checked = r.get("checked")
    chk = "" if checked is None else (" · checked" if checked else " · unchecked")
    return (
        f'<tr class="req" data-status="{esc(status)}" data-q="{esc(hay)}">'
        f'<td class="c-id"><button type="button" class="tog" aria-expanded="false" aria-controls="d{i}">'
        f'<span class="chev" aria-hidden="true"></span><span class="rid">{esc(r.get("id"))}</span></button></td>'
        f'<td class="c-title">{esc(r.get("title"))}</td>'
        f'<td><span class="pill s-{esc(status)}">{esc(_LABEL.get(status, status))}</span></td>'
        f'<td class="num">{len(code)}</td><td class="num">{len(tests)}</td></tr>'
        f'<tr class="detail" id="d{i}" data-status="{esc(status)}" hidden><td colspan="5">'
        f'<p class="def">Defined at <code>{esc(_loc(d))}</code>{esc(chk)}</p>'
        f'<div class="refgrid">{_ref_list("Code", code)}{_ref_list("Tests", tests)}{_ref_list("Docs", docs)}</div>'
        f'</td></tr>'
    )


def _bar(label: str, pct) -> str:
    p = _pct(pct)
    return (f'<div class="bar"><div class="bl"><span>{label}</span><b>{p:.1f}%</b></div>'
            f'<div class="track" role="progressbar" aria-label="{label}" aria-valuemin="0" '
            f'aria-valuemax="100" aria-valuenow="{p:.1f}"><div class="fill" style="width:{p:.1f}%"></div></div></div>')


def render(report: dict, *, color: bool = False) -> str:
    """Render ``report`` as a self-contained HTML page. ``color`` is ignored."""
    report = report or {}
    s = report.get("summary") or {}
    reqs = report.get("requirements") or []
    issues = report.get("issues") or []
    counts = {k: sum(1 for r in reqs if r.get("status") == k) for k in _ORDER}
    n_issues = len(issues)
    version = report.get("version", "")
    gen = report.get("generated") or ""
    foot_when = f"on {esc(gen)}" if gen else (f"for <code>{esc(root_name(report.get('root')))}</code>" if root_name(report.get("root")) else "")

    cards = [
        ("Requirements", s.get("total", len(reqs)), "total"),
        ("Done", s.get("done", counts["done"]), "done"),
        ("Untested", s.get("untested", counts["untested"]), "untested"),
        ("Unimplemented", s.get("unimplemented", counts["unimplemented"]), "unimplemented"),
        ("Issues", n_issues, "issues" if n_issues else "ok"),
    ]
    cards_html = "".join(
        f'<div class="card k-{k}"><div class="cv">{esc(v)}</div><div class="cl">{esc(l)}</div></div>'
        for l, v, k in cards)

    filters = [("all", "All", len(reqs))] + [(k, _LABEL[k], counts[k]) for k in _ORDER]
    filters_html = "".join(
        f'<button type="button" class="chip" data-filter="{k}" aria-pressed="{"true" if k == "all" else "false"}">'
        f'{l} <span class="n">{n}</span></button>' for k, l, n in filters)

    if reqs:
        rows = "".join(_row(i, r) for i, r in enumerate(reqs))
        table = (
            '<div class="tablewrap"><table id="matrix"><caption class="sr">Traceability matrix</caption>'
            '<thead><tr><th scope="col">ID</th><th scope="col">Title</th><th scope="col">Status</th>'
            '<th scope="col" class="num">Code</th><th scope="col" class="num">Tests</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>'
            '<p id="empty" class="empty" hidden>No requirements match the current filter.</p>')
    else:
        table = '<p class="empty">No requirements found. Add requirement IDs (e.g. <code>REQ-001</code>) to a spec file.</p>'

    if issues:
        lis = "".join(
            f'<li class="iss sev-{esc(i.get("severity"))}"><span class="pill k-{esc(i.get("kind"))}">'
            f'{esc(_KIND_TITLES.get(i.get("kind"), i.get("kind")))}</span> '
            f'<span class="msg">{esc(i.get("message"))}</span>'
            + (f' <code>{esc(_loc(i))}</code>' if i.get("file") else "") + "</li>"
            for i in issues)
        issues_html = f'<ul class="issues">{lis}</ul>'
    else:
        issues_html = '<p class="okmsg">No issues. Every requirement is accounted for.</p>'

    by_spec = report.get("by_spec") or []
    if by_spec:
        brows = "".join(
            f'<tr><td><code>{esc(b.get("file"))}</code></td><td class="num">{esc(b.get("active", 0))}</td>'
            f'<td class="num">{esc(b.get("done", 0))}</td><td class="num">{_pct(b.get("implemented_pct", 100)):.1f}%</td>'
            f'<td class="num">{_pct(b.get("tested_pct", 100)):.1f}%</td></tr>' for b in by_spec)
        spec_html = (
            '<section aria-labelledby="h-spec"><h2 id="h-spec">By spec file</h2><div class="tablewrap"><table>'
            '<caption class="sr">Breakdown per spec file</caption><thead><tr><th scope="col">Spec</th>'
            '<th scope="col" class="num">Active</th><th scope="col" class="num">Done</th>'
            '<th scope="col" class="num">Impl.</th><th scope="col" class="num">Tested</th></tr></thead>'
            f'<tbody>{brows}</tbody></table></div></section>')
    else:
        spec_html = ""
    todo_items = [r for r in reqs if r.get("status") in ("unimplemented", "untested")]
    todo_items.sort(key=lambda r: (0 if r.get("status") == "unimplemented" else 1))
    if todo_items:
        tl = "".join(
            f'<li><span class="pill s-{esc(r.get("status"))}">{esc(_LABEL.get(r.get("status"), r.get("status")))}</span> '
            f'<b>{esc(r.get("id"))}</b> {esc(r.get("title"))}</li>' for r in todo_items[:15])
        todo_html = f'<section aria-labelledby="h-todo"><h2 id="h-todo">Next up</h2><ul class="issues todo">{tl}</ul></section>'
    else:
        todo_html = ""
    spec_files = ", ".join(esc(f) for f in (report.get("spec_files") or []))
    meta = f'{esc(report.get("files_scanned", 0))} files scanned' + (f" · specs: {spec_files}" if spec_files else "")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>spectrace report</title>
<style>
:root{{--bg:#f6f7f9;--panel:#fff;--fg:#14181f;--mut:#5b6573;--line:#e3e6eb;--acc:#4f46e5;--ok:#15803d;--okb:#dcfce7;--warn:#a16207;--warnb:#fef3c7;--bad:#b91c1c;--badb:#fee2e2;--dep:#475569;--depb:#e2e8f0;--code:#f1f3f6;--onacc:#fff;--nbg:#fff;--nfg:#3730a3}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0d1117;--panel:#161b22;--fg:#e6edf3;--mut:#8b96a5;--line:#2a313c;--acc:#8b93ff;--ok:#4ade80;--okb:#10301c;--warn:#fbbf24;--warnb:#33290b;--bad:#f87171;--badb:#3b1515;--dep:#94a3b8;--depb:#242c38;--code:#1d242e;--onacc:#0d1117;--nbg:#0d1117;--nfg:#e6edf3}}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}}
code{{font:12.5px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--code);padding:1px 6px;border-radius:5px;word-break:break-all}}
.wrap{{max-width:1100px;margin:0 auto;padding:28px 16px 48px}}
header h1{{margin:0;font-size:26px;letter-spacing:-.02em}}header h1 span{{color:var(--acc)}}
.sub{{color:var(--mut);margin:4px 0 22px;font-size:13px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;border-top:3px solid var(--line)}}
.cv{{font-size:30px;font-weight:700;line-height:1.1}}.cl{{color:var(--mut);font-size:13px;margin-top:2px}}
.k-done{{border-top-color:var(--ok)}}.k-untested{{border-top-color:var(--warn)}}.k-unimplemented,.k-issues{{border-top-color:var(--bad)}}.k-ok{{border-top-color:var(--ok)}}.k-total{{border-top-color:var(--acc)}}
.bars{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px 24px;margin:20px 0;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px}}
.bl{{display:flex;justify-content:space-between;font-size:13px;margin-bottom:6px}}
.track{{height:10px;background:var(--depb);border-radius:99px;overflow:hidden}}.fill{{height:100%;background:var(--acc);border-radius:99px}}
h2{{font-size:18px;margin:30px 0 12px}}
.tools{{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px}}
.chips{{display:flex;flex-wrap:wrap;gap:6px}}
.chip,.tog,.dl{{font:inherit;color:inherit;cursor:pointer}}
.chip{{background:var(--panel);border:1px solid var(--line);border-radius:99px;padding:5px 12px;font-size:13px}}
.chip[aria-pressed=true]{{background:var(--acc);border-color:var(--acc);color:var(--onacc)}}.chip .n{{margin-left:2px}}
/* OZ-011: contrast (WCAG AA >= 4.5). Light: label #fff on #4f46e5 = 6.29, badge #3730a3 on #fff = 9.93.
   Dark: label #0d1117 on #8b93ff = 6.95, badge #e6edf3 on #0d1117 = 16.02. */
.chip[aria-pressed=true] .n{{background:var(--nbg);color:var(--nfg);padding:0 7px;border-radius:99px;font-weight:600}}
.dl{{background:none;border:1px solid var(--line);border-radius:8px;padding:5px 12px;font-size:13px}}
#q{{flex:1;min-width:180px;font:inherit;padding:7px 12px;border-radius:8px;border:1px solid var(--line);background:var(--panel);color:var(--fg)}}
:focus-visible{{outline:2px solid var(--acc);outline-offset:2px}}
.tablewrap{{overflow-x:auto;background:var(--panel);border:1px solid var(--line);border-radius:12px}}
table{{border-collapse:collapse;width:100%;min-width:560px}}
th,td{{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut)}}.num{{text-align:right;width:70px}}
tr.req:hover{{background:var(--code)}}tbody tr:last-child td{{border-bottom:0}}
.tog{{background:none;border:0;padding:0;display:flex;align-items:center;gap:8px;font-weight:600;text-align:left}}
.chev{{width:7px;height:7px;border-right:2px solid var(--mut);border-bottom:2px solid var(--mut);transform:rotate(-45deg);transition:transform .15s;flex:none}}
.tog[aria-expanded=true] .chev{{transform:rotate(45deg)}}
tr.detail td{{background:var(--bg)}}.def{{margin:0 0 10px;color:var(--mut);font-size:13px}}
.refgrid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}}
.refs h4{{margin:0 0 6px;font-size:13px}}.refs ul{{margin:0;padding:0;list-style:none}}.refs li{{margin:3px 0}}.none{{margin:0;color:var(--mut);font-size:13px}}.n{{color:var(--mut);font-weight:400}}
.pill{{display:inline-block;padding:1px 9px;border-radius:99px;font-size:12px;font-weight:600;background:var(--depb);color:var(--dep);white-space:nowrap}}
.s-done{{background:var(--okb);color:var(--ok)}}.s-untested{{background:var(--warnb);color:var(--warn)}}.s-unimplemented{{background:var(--badb);color:var(--bad)}}
.todo li{{padding:10px 14px;border-bottom:1px solid var(--line)}}
.issues{{list-style:none;margin:0;padding:0;background:var(--panel);border:1px solid var(--line);border-radius:12px}}
.iss{{padding:10px 14px;border-bottom:1px solid var(--line)}}.iss:last-child{{border-bottom:0}}
.sev-error .pill{{background:var(--badb);color:var(--bad)}}.sev-warning .pill{{background:var(--warnb);color:var(--warn)}}
.empty,.okmsg{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px;color:var(--mut)}}.okmsg{{color:var(--ok)}}
footer{{margin-top:36px;color:var(--mut);font-size:13px;border-top:1px solid var(--line);padding-top:14px}}
.sr{{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}}
[hidden]{{display:none!important}}
@media (max-width:600px){{.cv{{font-size:24px}}th,td{{padding:8px}}}}
@media print{{tr.detail[hidden]{{display:table-row!important}}.tools{{display:none}}}}
</style>
<noscript><style>tr.detail[hidden]{{display:table-row!important}}.tools{{display:none}}</style></noscript>
</head>
<body>
<div class="wrap">
<header><h1><span>spec</span>trace</h1><p class="sub">Was every requirement built and tested? &middot; {meta}</p></header>
<section aria-label="Summary"><div class="cards">{cards_html}</div>
<div class="bars">{_bar("Implemented", s.get("implemented_pct", 100.0))}{_bar("Tested", s.get("tested_pct", 100.0))}</div></section>
<section aria-labelledby="h-req"><h2 id="h-req">Requirements</h2>
<div class="tools"><div class="chips" role="group" aria-label="Filter by status">{filters_html}</div>
<label class="sr" for="q">Search requirements</label><input id="q" type="search" placeholder="Search ID, title, file..." autocomplete="off">
<button type="button" class="dl" id="dl">Download JSON</button></div>
<p class="sr" id="live" role="status" aria-live="polite"></p>
{table}</section>
{spec_html}{todo_html}
<section aria-labelledby="h-iss"><h2 id="h-iss">Issues ({n_issues})</h2>{issues_html}</section>
<footer>Generated by spectrace v{esc(version)} {foot_when}</footer>
</div>
<script type="application/json" id="report-data">{json_for_script(report)}</script>
<script>
(function(){{
var rows=[].slice.call(document.querySelectorAll("tr.req")),st="all",q="";
var chips=[].slice.call(document.querySelectorAll(".chip")),live=document.getElementById("live");
function apply(){{var n=0;rows.forEach(function(r){{
var ok=(st==="all"||r.dataset.status===st)&&(!q||r.dataset.q.indexOf(q)>-1);
r.hidden=!ok;var d=r.nextElementSibling;
if(!ok)d.hidden=true;else d.hidden=r.querySelector(".tog").getAttribute("aria-expanded")!=="true";
if(ok)n++;}});
var e=document.getElementById("empty");if(e)e.hidden=n!==0;
live.textContent=n+" of "+rows.length+" requirements shown";}}
chips.forEach(function(c){{c.addEventListener("click",function(){{st=c.dataset.filter;
chips.forEach(function(x){{x.setAttribute("aria-pressed",x===c?"true":"false");}});apply();}});}});
var qi=document.getElementById("q");
if(qi)qi.addEventListener("input",function(){{q=qi.value.trim().toLowerCase();apply();}});
rows.forEach(function(r){{var b=r.querySelector(".tog");b.addEventListener("click",function(){{
var o=b.getAttribute("aria-expanded")==="true";b.setAttribute("aria-expanded",o?"false":"true");
r.nextElementSibling.hidden=o;}});}});
var dl=document.getElementById("dl");
if(dl)dl.addEventListener("click",function(){{
var t=document.getElementById("report-data").textContent;
var a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(JSON.parse(t),null,2)],{{type:"application/json"}}));
a.download="spectrace-report.json";document.body.appendChild(a);a.click();a.remove();}});
apply();
}})();
</script>
</body>
</html>
"""
