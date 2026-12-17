# OZ-015
import xml.etree.ElementTree as ET

import importlib



def _load(name):
    # import through the package so coverage attributes the module to spectrace
    return importlib.import_module("spectrace.reporters." + name)


def make_report(n=0, **over):
    reqs, issues = [], []
    statuses = ["done", "untested", "unimplemented", "deprecated"]
    for i in range(n):
        st = statuses[i % 4]
        code = [{"file": f"src/m{i}.py", "line": i + 1}] if st in ("done", "untested", "deprecated") else []
        tests = [{"file": f"tests/test_m{i}.py", "line": 2}] if st == "done" else []
        reqs.append({"id": f"REQ-{i + 1}", "prefix": "REQ", "title": f"Title {i}", "status": st,
                     "checked": None, "defined_at": {"file": "docs/spec.md", "line": i + 1},
                     "code_refs": code, "test_refs": tests, "doc_refs": []})
        if st in ("untested", "unimplemented"):
            issues.append({"kind": st, "severity": "error", "id": f"REQ-{i + 1}",
                           "message": f"REQ-{i + 1} (Title {i}) problem", "file": "docs/spec.md", "line": i + 1})
    done = sum(r["status"] == "done" for r in reqs)
    active = [r for r in reqs if r["status"] != "deprecated"]
    pct = lambda k: round(100.0 * sum(bool(r[k]) for r in active) / len(active), 1) if active else 100.0
    rep = {"tool": "spectrace", "version": "1.0.0", "schema": 1, "root": "/proj",
           "config": {}, "files_scanned": 7, "spec_files": ["docs/spec.md"],
           "summary": {"total": n, "active": len(active), "deprecated": n - len(active), "done": done,
                       "untested": sum(r["status"] == "untested" for r in reqs),
                       "unimplemented": sum(r["status"] == "unimplemented" for r in reqs),
                       "implemented_pct": pct("code_refs"), "tested_pct": pct("test_refs"),
                       "issues": {}, "errors": len(issues), "warnings": 0},
           "requirements": reqs, "issues": issues}
    rep.update(over)
    return rep


def clean_report():
    r = make_report(0)
    r["requirements"] = [{"id": "FR-1", "prefix": "FR", "title": "Ok", "status": "done", "checked": True,
                          "defined_at": {"file": "s.md", "line": 1},
                          "code_refs": [{"file": "a.py", "line": 1}], "test_refs": [{"file": "t.py", "line": 1}],
                          "doc_refs": []}]
    r["summary"].update(total=1, active=1, done=1, implemented_pct=100.0, tested_pct=100.0, errors=0)
    return r


bd = _load("badge")
NS = "{http://www.w3.org/2000/svg}"


def test_color_thresholds():  # OZ-015
    assert bd.color_for(100) == bd.color_for(90) == "#4c1"
    assert bd.color_for(89.9) == bd.color_for(70) == "#a4a61d"
    assert bd.color_for(69.9) == bd.color_for(50) == "#dfb317"
    assert bd.color_for(49.9) == bd.color_for(0) == "#e05d44"


def test_render_valid_svg_and_text():  # OZ-015
    rep = make_report(0)
    rep["summary"]["tested_pct"] = 87.0
    svg = bd.render(rep)
    root = ET.fromstring(svg)
    assert root.tag == NS + "svg"
    texts = [t.text for t in root.iter(NS + "text")]
    assert "spectrace" in texts and "87% tested" in texts
    assert "#a4a61d" in svg
    assert root.get("aria-label") == "spectrace: 87% tested"


def test_decimal_and_bounds():  # OZ-015
    rep = make_report(0)
    rep["summary"]["tested_pct"] = 66.7
    assert "66.7% tested" in bd.render(rep)
    rep["summary"]["tested_pct"] = 100.0
    assert "100% tested" in bd.render(rep) and "#4c1" in bd.render(rep)
    rep["summary"]["tested_pct"] = 0.0
    assert "0% tested" in bd.render(rep) and "#e05d44" in bd.render(rep)


def test_empty_report_is_green():  # OZ-015
    assert "100% tested" in bd.render(make_report(0))


def test_xml_escape():  # OZ-015
    svg = bd.badge_svg('a<b>&"', "x</text><script>", '"/><x a="')
    root = ET.fromstring(svg)
    assert [t.text for t in root.iter(NS + "text")][0] == 'a<b>&"'
    assert all(el.tag.split("}")[1] != "script" for el in root.iter())
    assert "<script>" not in svg


def test_width_scales_with_text():  # OZ-015
    w = lambda s: int(ET.fromstring(s).get("width"))
    assert w(bd.badge_svg("a", "iiii", "#4c1")) < w(bd.badge_svg("a", "WWWW", "#4c1"))
    assert bd.text_width("spectrace") > bd.text_width("ii")
    assert w(bd.badge_svg("spectrace", "87% tested", "#4c1")) > 100


def test_no_external_refs_and_color_flag():  # OZ-015
    rep = make_report(5)
    svg = bd.render(rep, color=True)
    assert "http" not in svg.replace("http://www.w3.org/2000/svg", "")
    assert svg == bd.render(rep)
