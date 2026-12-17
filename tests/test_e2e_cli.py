# OZ-007: end-to-end CLI tests using the real reporter modules (no fakes)
# OZ-010: markdown report end to end
# OZ-011: html report end to end
# OZ-012: github annotations end to end
# OZ-015: badge end to end
import json
import os
import re
import xml.etree.ElementTree as ET

import pytest

from spectrace.cli import main

FILES = {
    "docs/spec.md": "# Spec\n\n- REQ-1 Login\n- REQ-2 Logout | pipe\n- REQ-3 Export\n- ~~REQ-4~~ Old\n",
    "src/auth.py": "# REQ-1\n# REQ-2\ndef f(): pass\n# REQ-9 unknown\n",
    "tests/test_auth.py": "# REQ-1\n",
}


@pytest.fixture
def proj(project):
    return project(FILES)


def test_scan_html_to_file(proj, tmp_path, capsys):
    out = str(tmp_path / "r.html")
    assert main(["scan", proj, "--format", "html", "-o", out]) == 0
    html = open(out, encoding="utf-8").read()
    assert html.lstrip().lower().startswith("<!doctype html")
    assert "REQ-1" in html and "REQ-9" in html
    assert "http://" not in html.replace("http://www.w3.org", "") and "https://" not in html
    m = re.search(r'<script type="application/json"[^>]*>(.*?)</script>', html, re.S)
    assert m and "<" not in m.group(1)
    data = json.loads(m.group(1))
    assert data["summary"]["total"] == 4
    assert "wrote" in capsys.readouterr().err


def test_scan_markdown(proj, capsys):
    assert main(["scan", proj, "--format", "markdown"]) == 0
    out = capsys.readouterr().out
    assert "REQ-1" in out and "| ID |" in out
    assert "Logout \\| pipe" in out
    assert "### Unimplemented (1)" in out and "### Orphan references (1)" in out


def test_badge_svg_parses(proj, tmp_path, capsys):
    out = str(tmp_path / "b.svg")
    assert main(["badge", proj, "-o", out]) == 0
    root = ET.parse(out).getroot()
    assert root.tag.endswith("svg")
    text = "".join(root.itertext())
    assert "spectrace" in text and "%" in text
    assert "wrote" in capsys.readouterr().out


def test_badge_default_name_in_cwd(proj, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["badge", proj, "-q"]) == 0
    ET.parse(str(tmp_path / "spectrace-badge.svg"))


def test_check_github_annotations(proj, capsys):
    assert main(["check", proj, "--format", "github"]) == 1
    cap = capsys.readouterr()
    lines = [l for l in cap.out.splitlines() if l]
    assert lines and all(re.match(r"::(error|warning) file=[^,]+,line=\d+,title=spectrace::", l) for l in lines)
    assert any("REQ-3" in l for l in lines) and any("REQ-9" in l for l in lines)
    assert "check FAILED" in cap.err


def test_check_github_clean_project_empty_and_ok(project, capsys):
    root = project({"docs/spec.md": "- REQ-1 a\n", "src/a.py": "# REQ-1\n", "tests/test_a.py": "# REQ-1\n"})
    assert main(["check", root, "--format", "github"]) == 0
    assert capsys.readouterr().out.strip() == ""


def test_scan_json_matches_html_embedded_data(proj, capsys, tmp_path):
    assert main(["scan", proj, "--format", "json"]) == 0
    js = json.loads(capsys.readouterr().out)
    out = str(tmp_path / "r.html")
    main(["scan", proj, "--format", "html", "-o", out, "-q"])
    html = open(out, encoding="utf-8").read()
    embedded = json.loads(re.search(r'<script type="application/json"[^>]*>(.*?)</script>', html, re.S).group(1))
    assert embedded["summary"] == js["summary"]
    assert [r["id"] for r in embedded["requirements"]] == [r["id"] for r in js["requirements"]]


def test_html_escapes_hostile_spec_text(project, tmp_path):
    root = project({"docs/spec.md": "- REQ-1 <script>alert(1)</script> & \"q\"\n"})
    out = str(tmp_path / "x.html")
    assert main(["scan", root, "--format", "html", "-o", out, "-q"]) == 0
    html = open(out, encoding="utf-8").read()
    assert "<script>alert(1)</script>" not in html


def test_text_to_file_is_unicode_safe(proj, tmp_path):
    out = str(tmp_path / "t.txt")
    assert main(["scan", proj, "-o", out, "-q"]) == 0
    assert "REQ-1" in open(out, encoding="utf-8").read()


def test_markdown_step_summary_use_case(proj, tmp_path):
    summary = str(tmp_path / "summary.md")
    assert main(["scan", proj, "--format", "markdown", "-o", summary, "-q"]) == 0
    assert os.path.getsize(summary) > 100
