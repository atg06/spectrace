# OZ-008: text report tests (layout, ASCII fallback, colors)
# OZ-009: JSON report tests (schema, determinism)
# OZ-012: GitHub annotation tests (escaping)
import json

from spectrace.model import Config
from spectrace.reporters import FORMATS, ReporterUnavailable, get_reporter, render
from spectrace.reporters import github, json_, text

import pytest

SPEC = "- [x] REQ-1 One\n- REQ-2 Two\n- REQ-3 Three\n"
FILES = {"docs/spec.md": SPEC, "src/a.py": "# REQ-1\n# REQ-2\n# REQ-9\n", "tests/test_a.py": "# REQ-1\n# REQ-5\n"}


def report_dict(scan, files=None, **cfg):
    return scan(files or FILES, **cfg).to_dict()


# ---- JSON (OZ-009) -----------------------------------------------------

def test_json_schema_keys(scan):
    d = json.loads(json_.render(report_dict(scan)))
    assert list(d) == ["tool", "version", "schema", "root", "config", "files_scanned", "spec_files",
                       "summary", "requirements", "issues", "by_spec"]
    assert d["tool"] == "spectrace" and d["schema"] == 1 and d["version"] == "2.0.0"
    assert set(d["config"]) == {"specs", "tests", "exclude", "prefixes", "require", "fail_on", "min_tested", "min_implemented"}
    assert list(d["summary"]) == ["total", "active", "deprecated", "done", "untested", "unimplemented",
                                  "implemented_pct", "tested_pct", "issues", "errors", "warnings"]
    assert list(d["summary"]["issues"]) == ["unimplemented", "untested", "orphan", "duplicate",
                                            "claimed_untested", "deprecated_referenced"]
    req = d["requirements"][0]
    assert list(req) == ["id", "prefix", "title", "status", "checked", "defined_at", "code_refs", "test_refs", "doc_refs"]
    assert req["defined_at"] == {"file": "docs/spec.md", "line": 1} and req["checked"] is True
    assert list(d["issues"][0]) == ["kind", "severity", "id", "message", "file", "line"]


def test_json_deterministic(scan, tmp_path):
    a = json_.render(report_dict(scan))
    b = json_.render(report_dict(scan))
    assert a == b


def test_json_non_ascii_safe(scan):
    out = json_.render(report_dict(scan, {"docs/spec.md": "- REQ-1 Caf\u00e9\n"}))
    out.encode("ascii")
    assert json.loads(out)["requirements"][0]["title"] == "Caf\u00e9"


# ---- GitHub (OZ-012) ---------------------------------------------------

def test_github_lines(scan):
    out = github.render(report_dict(scan)).splitlines()
    assert out
    assert all(l.startswith(("::error ", "::warning ")) for l in out)
    assert any(l.startswith("::error file=tests/test_a.py,line=2,title=spectrace::REQ-5") for l in out)
    assert any(l.startswith("::error file=docs/spec.md,line=3,title=spectrace::") for l in out)


def test_github_warning_level(scan):
    rep = report_dict(scan, {"docs/spec.md": "- [x] REQ-1 a\n", "src/a.py": "# REQ-1\n"})
    assert "::warning file=docs/spec.md,line=1,title=spectrace::" in github.render(rep)


def test_github_escaping_functions():
    assert github.escape_data("100%\r\nnext") == "100%25%0D%0Anext"
    assert github.escape_property("a:b,c%d\n") == "a%3Ab%2Cc%25d%0A"
    assert github.escape_data("a:b,c") == "a:b,c"


def test_github_escapes_file_and_message():
    rep = {"issues": [{"kind": "orphan", "severity": "error", "id": "X-1",
                       "message": "50% bad\nline2", "file": "we,ird:name.py", "line": 3}]}
    out = github.render(rep)
    assert out == "::error file=we%2Cird%3Aname.py,line=3,title=spectrace::50%25 bad%0Aline2\n"


def test_github_no_issues_empty(scan):
    rep = report_dict(scan, {"docs/spec.md": "- REQ-1 a\n", "src/a.py": "# REQ-1\n", "tests/test_a.py": "# REQ-1\n"})
    assert github.render(rep) == ""


def test_github_multiline_title_escaped(scan):
    rep = report_dict(scan, {"docs/spec.md": "- REQ-1 100% done\n"})
    out = github.render(rep)
    assert "100%25 done" in out and "\n" == out[-1]


# ---- text (OZ-008) -----------------------------------------------------

def test_text_contents(scan):
    out = text.render(report_dict(scan), color=False, unicode=False)
    for needle in ("Summary", "Requirements", "REQ-1", "REQ-2", "REQ-3", "Issues", "unimplemented (1)",
                   "untested (1)", "orphan (2)", "docs/spec.md:3", "tests/test_a.py:2", "src/a.py:3", "Implemented", "Tested"):
        assert needle in out, needle
    assert "\x1b[" not in out


def test_text_ascii_fallback_is_pure_ascii(scan):
    rep = report_dict(scan, {"docs/spec.md": "- REQ-1 Caf\u00e9 \u2713\n"})
    out = text.render(rep, unicode=False)
    out.encode("ascii")
    assert "[" in out and "-" * 20 in out
    assert "\u2588" not in out


def test_text_unicode_bars(scan):
    out = text.render(report_dict(scan), unicode=True)
    assert "\u2588" in out or "\u2591" in out


def test_text_colors_only_when_enabled(scan):
    rep = report_dict(scan)
    assert "\x1b[" in text.render(rep, color=True, unicode=False)
    assert "\x1b[" not in text.render(rep, color=False, unicode=False)


def test_text_empty_project(scan):
    out = text.render(report_dict(scan, {"a.txt": "x"}), unicode=False)
    assert "No requirements found" in out and "100.0%" in out


def test_text_long_title_truncated(scan):
    rep = report_dict(scan, {"docs/spec.md": "- REQ-1 " + "w" * 100 + "\n"})
    out = text.render(rep, unicode=False)
    row = [l for l in out.splitlines() if "REQ-1" in l and "unimplemented" in l][0]
    assert row.endswith("...") and "w" * 100 not in row


def test_supports_unicode_detection():
    import io

    class S:
        encoding = "cp1252"

    class U:
        encoding = "utf-8"

    class N:
        encoding = None

    assert text.supports_unicode(S()) is False
    assert text.supports_unicode(U()) is True
    assert text.supports_unicode(N()) is False


# ---- registry ----------------------------------------------------------

def test_registry_lazy_and_mapping():
    assert FORMATS["json"] == "json_" and FORMATS["text"] == "text"
    assert get_reporter("text") is text
    with pytest.raises(ReporterUnavailable):
        get_reporter("nope")


def test_registry_render(scan):
    out = render("json", report_dict(scan))
    assert json.loads(out)["tool"] == "spectrace"


def test_registry_does_not_import_unused_modules():
    import subprocess
    import sys

    code = "import sys, spectrace.reporters as r; r.get_reporter('text'); print('spectrace.reporters.html' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip()
    assert out == "False"
