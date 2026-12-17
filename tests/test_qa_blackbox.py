# QA: OZ-001..OZ-015 black-box
"""Independent black-box QA tests (G5a).

Everything here talks to spectrace only through ``python -m spectrace`` and fake
projects built in ``tmp_path``.  Expectations come from docs/spec.md and
docs/README.md.  Former defects (BUG-n) are now regular tests per the spec Clarifications.
by QA (BUG-n); they flip to a failure as soon as the defect is fixed, so the
marker must then be removed.

Determinism note: the JSON report has no timestamp field, so the whole output is
compared byte for byte.
"""
import json
import os
import re
import subprocess
import sys

import pytest

T = "# REQ-1\n"


# --------------------------------------------------------------------------- helpers
def run(args, cwd=None, env=None, text=True):
    e = dict(os.environ)
    e.pop("NO_COLOR", None)
    if env:
        e.update(env)
    kw = {"errors": "replace"} if text else {}
    return subprocess.run(
        [sys.executable, "-m", "spectrace", *map(str, args)],
        cwd=cwd, env=e, capture_output=True, text=text, timeout=120, **kw,
    )


def make(root, files):
    for name, content in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return root


def scan(root, *extra):
    r = run(["scan", "--format", "json", *extra, root])
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def spec_scan(tmp_path, spec, extra=None):
    files = {"docs/spec.md": spec}
    files.update(extra or {})
    return scan(make(tmp_path, files))


def reqs(d):
    return {r["id"]: r for r in d["requirements"]}


def kinds(d):
    return [(i["kind"], i["id"]) for i in d["issues"]]


def no_traceback(r):
    assert "Traceback" not in r.stderr, r.stderr
    assert "Traceback" not in r.stdout


# --------------------------------------------------------------------------- OZ-002 definition forms
@pytest.mark.parametrize("line", [
    "# REQ-1: h1", "## REQ-1: h2", "### REQ-1 h3", "#### REQ-1 h4", "##### REQ-1 h5", "###### REQ-1 h6",
    "### [REQ-1] bracket", "- **REQ-1**: bold", "* __REQ-1__ underscores", "- `REQ-1` backtick",
    "1. REQ-1 numbered", "10. REQ-1 numbered ten", "1) REQ-1 paren", "+ REQ-1 plus",
    "- [x] REQ-1 done", "- [X] REQ-1 done", "- [ ] REQ-1 todo", "* [ ] **REQ-1** bold box",
    "| REQ-1 | title |", "|REQ-1|title|", "| `REQ-1` | title |", "| **REQ-1** | t |",
    "   - REQ-1 indented", "\t- REQ-1 tab indented", "## **REQ-1**: bold heading",
])
def test_definition_forms(tmp_path, line):
    d = spec_scan(tmp_path, "intro\n" + line + "\n")
    assert list(reqs(d)) == ["REQ-1"]
    assert reqs(d)["REQ-1"]["defined_at"] == {"file": "docs/spec.md", "line": 2}


@pytest.mark.parametrize("line", [
    "text REQ-1 in the middle", "see REQ-1", "## Title REQ-1", "- item about REQ-1", "REQ-1 plain paragraph",
    "> REQ-1 quote", "    REQ-1 code block indent", "| title | REQ-1 |", "- see `REQ-1`",
    "- *REQ-1* single star", "- _REQ-1_ single underscore", "[x] REQ-1 no list marker", "#REQ-1 no space",
])
def test_not_a_definition(tmp_path, line):
    assert reqs(spec_scan(tmp_path, line + "\n")) == {}


def test_fenced_code_never_defines(tmp_path):
    spec = "```\n- REQ-1 in backticks\n## REQ-2\n```\n~~~\n- REQ-3 tilde\n~~~\n- REQ-4 real\n```md\n- REQ-5\n```\n"
    assert list(reqs(spec_scan(tmp_path, spec))) == ["REQ-4"]


def test_checkbox_state(tmp_path):
    d = spec_scan(tmp_path, "- [x] REQ-1 a\n- [X] REQ-2 b\n- [ ] REQ-3 c\n- REQ-4 d\n| REQ-5 | e |\n")
    assert [reqs(d)[f"REQ-{i}"]["checked"] for i in range(1, 6)] == [True, True, False, None, None]


def test_title_extraction(tmp_path):
    d = spec_scan(tmp_path, "## REQ-1: Title one\n- REQ-2 \u2014 **bold** _it_ `code` end\n- REQ-3: - . ) sep\n"
                  "- REQ-4 \u2013 en dash\n- REQ-5 " + "x" * 300 + "\n")
    r = reqs(d)
    assert r["REQ-1"]["title"] == "Title one"
    assert r["REQ-2"]["title"] == "bold it code end"
    assert r["REQ-3"]["title"] == "sep"
    assert r["REQ-4"]["title"] == "en dash"
    assert len(r["REQ-5"]["title"]) == 120


def test_utf8_title_preserved(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 Kullan\u0131c\u0131 giri\u015fi \u00fc \u011f \u65e5\u672c\u8a9e\n")
    assert reqs(d)["REQ-1"]["title"] == "Kullan\u0131c\u0131 giri\u015fi \u00fc \u011f \u65e5\u672c\u8a9e"


def test_spec_with_crlf(tmp_path):
    d = spec_scan(tmp_path, "## REQ-1: a\r\n- [x] REQ-2 b\r\n")
    assert reqs(d)["REQ-1"]["title"] == "a"
    assert reqs(d)["REQ-2"]["checked"] is True


# --------------------------------------------------------------------------- OZ-002 ID boundaries
def test_id_boundaries_in_refs(tmp_path):
    code = "# XREQ-1 REQ-1a REQ-1_ my-REQ-1 REQ-1234567 req-1 UTF-8 SHA-256 ISO-9001 X\n"
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"src/a.py": code})
    assert reqs(d)["REQ-1"]["code_refs"] == []
    assert kinds(d) == [("unimplemented", "REQ-1")]


def test_unknown_prefixes_are_not_orphans(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"src/a.py": "# REQ-1 UTF-8 SHA-256 ISO-9001 X-1 foo-3\n"})
    assert not [i for i in d["issues"] if i["kind"] == "orphan"]


def test_adjacent_chars_still_match(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"src/a.py": "# REQ-1-2 (REQ-1) [REQ-1] `REQ-1` REQ-1.5 REQ-1:\n"})
    assert reqs(d)["REQ-1"]["code_refs"] == [{"file": "src/a.py", "line": 1}]


@pytest.mark.parametrize("ident,defined", [
    ("A-1", True), ("ABCDEFGHIJKL-1", True), ("ABCDEFGHIJKLM-1", False), ("1ABC-1", False),
    ("AB1-4", True), ("REQ-123456", True), ("REQ-1234567", False), ("req-1", False), ("REQ-", False),
])
def test_id_pattern(tmp_path, ident, defined):
    d = spec_scan(tmp_path, f"- {ident} t\n")
    assert (ident in reqs(d)) is defined


def test_leading_zeros_are_distinct_text_ids(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n- REQ-0001 b\n")
    assert set(reqs(d)) == {"REQ-1", "REQ-0001"}


def test_ref_recorded_once_per_file_line_id(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"src/a.py": "# REQ-1 REQ-1 REQ-1\nREQ-1\n"})
    assert reqs(d)["REQ-1"]["code_refs"] == [{"file": "src/a.py", "line": 1}, {"file": "src/a.py", "line": 2}]


def test_spectrace_ignore_line(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"src/a.py": "# REQ-1 spectrace:ignore\nx\n# REQ-1\n"})
    assert reqs(d)["REQ-1"]["code_refs"] == [{"file": "src/a.py", "line": 3}]


def test_spec_file_mentions_are_not_refs(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n\nSee also REQ-1 and REQ-99 in text.\n")
    assert reqs(d)["REQ-1"]["status"] == "unimplemented"
    assert not [i for i in d["issues"] if i["kind"] == "orphan"]


# --------------------------------------------------------------------------- OZ-003 lifecycle
@pytest.mark.parametrize("line", [
    "## REQ-1 [deprecated]", "## REQ-1 (deprecated)", "## REQ-1 status: deprecated", "## REQ-1 @deprecated",
    "## REQ-1 [dropped]", "## REQ-1 (dropped)", "## REQ-1 status: removed", "## REQ-1 @wontfix",
    "## REQ-1 [DEPRECATED]", "## REQ-1 @Deprecated", "## REQ-1 Status: Removed", "## REQ-1 (WONTFIX)",
    "- ~~REQ-1~~ old", "## ~~REQ-1~~", "- [x] ~~REQ-1~~ gone", "## REQ-1 status:dropped",
    "## REQ-1 [removed] title", "## REQ-1 Title [wontfix]",
])
def test_deprecated_markers(tmp_path, line):
    d = spec_scan(tmp_path, line + "\n")
    assert reqs(d)["REQ-1"]["status"] == "deprecated"
    assert d["issues"] == [] and d["summary"]["deprecated"] == 1 and d["summary"]["active"] == 0


@pytest.mark.parametrize("line", [
    "## REQ-1 deprecated", "- REQ-1 Deprecated flags", "- REQ-1 Removed flags", "- REQ-1 dropped packets",
    "## REQ-1 wontfix", "## REQ-1 ~~old title~~", "## REQ-1 status deprecated", "- REQ-1 the deprecated API",
])
def test_bare_word_is_not_a_marker(tmp_path, line):
    d = spec_scan(tmp_path, line + "\n")
    assert reqs(d)["REQ-1"]["status"] == "unimplemented"


def test_heading_with_bare_deprecated_word_before_id_defines_nothing(tmp_path):
    assert reqs(spec_scan(tmp_path, "## Deprecated flags REQ-1\n")) == {}


def test_deprecated_referenced_only_for_code_refs(tmp_path):
    d = spec_scan(tmp_path, "- ~~REQ-1~~ a\n- ~~REQ-2~~ b\n- ~~REQ-3~~ c\n",
                  {"src/a.py": "# REQ-1\n", "tests/test_a.py": "# REQ-2\n", "README.md": "REQ-3\n"})
    assert kinds(d) == [("deprecated_referenced", "REQ-1")]
    assert d["issues"][0]["severity"] == "warning"


def test_deprecated_not_orphan_and_not_counted(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n- ~~REQ-2~~ b\n", {"src/a.py": "# REQ-1 REQ-2\n", "tests/test_a.py": "# REQ-1\n"})
    assert ("orphan", "REQ-2") not in kinds(d)
    assert d["summary"]["total"] == 2 and d["summary"]["active"] == 1
    assert d["summary"]["implemented_pct"] == 100.0 and d["summary"]["tested_pct"] == 100.0


# --------------------------------------------------------------------------- OZ-004 refs & test file classification
def test_ref_classification(tmp_path):
    files = {
        "docs/spec.md": "- REQ-1 a\n",
        "src/code.py": T, "tests/helper.py": T, "src/test_foo.py": T, "src/foo_test.go": T,
        "a.spec.ts": T, "a.test.js": T, "src/__tests__/x.js": T, "README.md": "REQ-1\n",
        "notes.txt": "REQ-1\n", "guide.rst": "REQ-1\n", "x.adoc": "REQ-1\n", "app/src/test/java/A.java": T,
        "spec/foo/x_spec.rb": T, "test/t.py": T,
    }
    r = reqs(scan(make(tmp_path, files)))["REQ-1"]
    assert [x["file"] for x in r["code_refs"]] == ["src/code.py"]
    assert sorted(x["file"] for x in r["test_refs"]) == sorted([
        "tests/helper.py", "src/test_foo.py", "src/foo_test.go", "a.spec.ts", "a.test.js", "src/__tests__/x.js",
        "app/src/test/java/A.java", "spec/foo/x_spec.rb", "test/t.py"])
    assert sorted(x["file"] for x in r["doc_refs"]) == ["README.md", "guide.rst", "notes.txt", "x.adoc"]


def test_doc_refs_never_orphan(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"README.md": "REQ-99\n", "x.rst": "REQ-98\n"})
    assert ("orphan", "REQ-99") not in kinds(d) and ("orphan", "REQ-98") not in kinds(d)


def test_spec_exclusions(tmp_path):
    files = {"docs/spec.md": "- REQ-1 a\n", "docs/sub/README.md": "- REQ-2 no\n", "CHANGELOG.md": "- REQ-3 no\n",
             "CONTRIBUTING.md": "- REQ-4 no\n", "SPEC.md": "- REQ-5 yes\n", "REQUIREMENTS.md": "- REQ-6 yes\n",
             "specs/x/y.md": "- REQ-7 yes\n", "spec/z.md": "- REQ-8 yes\n", "requirements/r.md": "- REQ-9 yes\n",
             ".kiro/specs/k.md": "- REQ-10 yes\n", "docs/notes.txt": "- REQ-11 no\n", "other/x.md": "- REQ-12 no\n"}
    assert sorted(reqs(scan(make(tmp_path, files)))) == sorted(
        ["REQ-1", "REQ-5", "REQ-6", "REQ-7", "REQ-8", "REQ-9", "REQ-10"])


def test_duplicate_across_spec_files_first_wins(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 first\n", {"docs/zz.md": "- REQ-1 second\n"})
    assert reqs(d)["REQ-1"]["title"] == "first"
    dups = [i for i in d["issues"] if i["kind"] == "duplicate"]
    assert len(dups) == 1 and dups[0]["file"] == "docs/zz.md" and "docs/spec.md:1" in dups[0]["message"]


# --------------------------------------------------------------------------- OZ-005 analysis
def test_issue_order_and_severity(tmp_path):
    spec = "- REQ-10 ten\n- REQ-2 two\n- [x] REQ-3 three\n- ~~REQ-4~~ four\n- REQ-2 dup\n- FR-1 fr\n- AUTH-1 a\n"
    files = {"src/a.py": "# REQ-4 REQ-9 REQ-3 REQ-2\n", "src/b.py": "# AUTH-1\n", "tests/test_a.py": "# AUTH-1 REQ-2 REQ-77\n"}
    d = spec_scan(tmp_path, spec, files)
    assert kinds(d) == [
        ("unimplemented", "FR-1"), ("unimplemented", "REQ-10"), ("untested", "REQ-3"),
        ("orphan", "REQ-9"), ("orphan", "REQ-77"), ("duplicate", "REQ-2"),
        ("claimed_untested", "REQ-3"), ("deprecated_referenced", "REQ-4"),
    ]
    sev = {i["kind"]: i["severity"] for i in d["issues"]}
    assert sev == {"unimplemented": "error", "untested": "error", "orphan": "error", "duplicate": "error",
                   "claimed_untested": "warning", "deprecated_referenced": "warning"}
    s = d["summary"]
    assert (s["errors"], s["warnings"]) == (6, 2)
    assert s["issues"] == {"unimplemented": 2, "untested": 1, "orphan": 2, "duplicate": 1,
                           "claimed_untested": 1, "deprecated_referenced": 1}
    assert [r["id"] for r in d["requirements"]] == ["AUTH-1", "FR-1", "REQ-2", "REQ-3", "REQ-4", "REQ-10"]


def test_natural_id_order(tmp_path):
    d = spec_scan(tmp_path, "".join(f"- REQ-{n} t\n" for n in (100, 20, 3, 1000)) + "- AA-9 x\n- ZZ-1 y\n- B-5 z\n")
    assert [r["id"] for r in d["requirements"]] == ["AA-9", "B-5", "REQ-3", "REQ-20", "REQ-100", "REQ-1000", "ZZ-1"]


def test_orphan_location(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"src/a.py": "x\n# REQ-5\n", "tests/test_a.py": "# REQ-6\n"})
    o = [i for i in d["issues"] if i["kind"] == "orphan"]
    assert [(i["id"], i["file"], i["line"]) for i in o] == [("REQ-5", "src/a.py", 2), ("REQ-6", "tests/test_a.py", 1)]


def test_claimed_untested_only_when_not_done(tmp_path):
    d = spec_scan(tmp_path, "- [x] REQ-1 a\n- [x] REQ-2 b\n- [ ] REQ-3 c\n",
                  {"src/a.py": "# REQ-1 REQ-2\n", "tests/test_a.py": "# REQ-1\n"})
    assert [(k, i) for k, i in kinds(d) if k == "claimed_untested"] == [("claimed_untested", "REQ-2")]


def test_percentages_and_rounding(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n- REQ-2 b\n- REQ-3 c\n", {"src/a.py": "# REQ-1\n"})
    assert d["summary"]["implemented_pct"] == 33.3 and d["summary"]["tested_pct"] == 0.0
    d = spec_scan(tmp_path, "- REQ-1 a\n- REQ-2 b\n- REQ-3 c\n", {"src/a.py": "# REQ-1 REQ-2\n"})
    assert d["summary"]["implemented_pct"] == 66.7


def test_zero_requirements(tmp_path):
    d = scan(make(tmp_path, {"src/a.py": "x = 1\n"}))
    s = d["summary"]
    assert (s["total"], s["active"], s["implemented_pct"], s["tested_pct"], s["errors"]) == (0, 0, 100.0, 100.0, 0)
    assert run(["check", tmp_path]).returncode == 0
    assert run(["check", tmp_path, "--min-tested", "100", "--min-implemented", "100"]).returncode == 0


def test_all_deprecated_is_100_percent(tmp_path):
    d = spec_scan(tmp_path, "- ~~REQ-1~~ a\n")
    assert d["summary"]["implemented_pct"] == 100.0 and d["summary"]["tested_pct"] == 100.0


@pytest.mark.parametrize("require,expected,issues", [
    ('["test"]', {"REQ-1": "untested", "REQ-2": "done", "REQ-3": "untested"}, [("untested", "REQ-1"), ("untested", "REQ-3")]),
    ('["code"]', {"REQ-1": "done", "REQ-2": "unimplemented", "REQ-3": "unimplemented"},
     [("unimplemented", "REQ-2"), ("unimplemented", "REQ-3")]),
    ('["code", "test"]', {"REQ-1": "untested", "REQ-2": "unimplemented", "REQ-3": "unimplemented"},
     [("unimplemented", "REQ-2"), ("unimplemented", "REQ-3"), ("untested", "REQ-1")]),
])
def test_require_modes(tmp_path, require, expected, issues):
    d = spec_scan(tmp_path, "- REQ-1 a\n- REQ-2 b\n- REQ-3 c\n",
                  {"spectrace.toml": f"require = {require}\n", "src/a.py": "# REQ-1\n", "tests/test_a.py": "# REQ-2\n"})
    assert {k: v["status"] for k, v in reqs(d).items()} == expected
    assert kinds(d) == issues


# --------------------------------------------------------------------------- OZ-001 discovery
def refs_of(tmp_path, files):
    f = {"docs/spec.md": "- REQ-1 a\n"}
    f.update(files)
    d = scan(make(tmp_path, f))
    r = reqs(d)["REQ-1"]
    return sorted(x["file"] for x in r["code_refs"] + r["test_refs"] + r["doc_refs"])


def test_default_excludes(tmp_path):
    dirs = [".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".tox", ".mypy_cache",
            ".pytest_cache", "target", ".next", "coverage", "x.egg-info", "src/node_modules", "src/pkg.egg-info"]
    files = {f"{x}/a.py": T for x in dirs}
    files["ok.py"] = T
    assert refs_of(tmp_path, files) == ["ok.py"]


def test_config_exclude(tmp_path):
    files = {"spectrace.toml": 'exclude = ["vendor/**", "*.gen.py"]\n', "vendor/a.py": T, "x.gen.py": T, "ok.py": T,
             "sub/y.gen.py": T}
    assert refs_of(tmp_path, files) == ["ok.py"]


@pytest.mark.parametrize("gi,files,expected", [
    ("*.log\n!keep.log\n", ["a.log", "keep.log", "b.py"], ["b.py", "keep.log"]),
    ("**/gen/\n", ["gen/a.py", "x/y/gen/a.py", "ok.py"], ["ok.py"]),
    ("/top.py\n", ["top.py", "sub/top.py"], ["sub/top.py"]),
    ("out_dir/\n", ["out_dir/a.py", "sub/out_dir/a.py", "out_dir.py"], ["out_dir.py"]),
    ("foo/\n", ["foo", "x/foo"], ["foo", "x/foo"]),
    ("#a.py\n", ["a.py", "b.py"], ["a.py", "b.py"]),
    ("\n   \nc.py\n", ["c.py", "d.py"], ["d.py"]),
    ("e.py   \n", ["e.py", "d.py"], ["d.py"]),
    ("f?.py\n", ["fa.py", "fab.py"], ["fab.py"]),
    ("a/**/b.py\n", ["a/b.py", "a/x/y/b.py", "a/c.py"], ["a/c.py"]),
    ("d/**\n", ["d/a.py", "e.py"], ["e.py"]),
    ("s/t.py\n", ["s/t.py", "x/s/t.py"], ["x/s/t.py"]),
    ("out/\n!out/keep.py\n", ["out/keep.py", "out/o.py", "z.py"], ["z.py"]),
    ("*.py\n!keep.py\n", ["a.py", "keep.py", "sub/keep.py", "sub/b.py"], ["keep.py", "sub/keep.py"]),
    ("g.py\r\nh.py\r\n", ["g.py", "h.py", "i.py"], ["i.py"]),
    ("**/cache\n", ["cache/a.py", "x/cache/a.py", "ok.py"], ["ok.py"]),
    ("tmp*\n", ["tmp1.py", "tmp/a.py", "x/tmpfile.py", "ok.py"], ["ok.py"]),
])
def test_gitignore(tmp_path, gi, files, expected):
    f = {n: T for n in files}
    f[".gitignore"] = gi.encode()
    assert refs_of(tmp_path, f) == sorted(expected)


def test_no_gitignore(tmp_path):
    assert refs_of(tmp_path, {"a.py": T, "b/c.py": T}) == ["a.py", "b/c.py"]


def test_binary_and_size_limits(tmp_path):
    big = b"# REQ-1\n" + b"a" * (2 * 1024 * 1024)
    files = {
        "bin.py": b"\x00\x01# REQ-1\n",
        "nul_late.py": b"# REQ-1\n" + b"a" * 9000 + b"\x00",     # NUL after the first 8 KiB -> text
        "nul_early.py": b"# REQ-1\n" + b"a" * 8000 + b"\x00\n",  # NUL inside the first 8 KiB -> binary
        "exact.py": big[: 2 * 1024 * 1024],                       # exactly 2 MiB -> scanned
        "over.py": big[: 2 * 1024 * 1024 + 1],                    # > 2 MiB -> skipped
        "u16.py": "# REQ-1\n".encode("utf-16"),                   # UTF-16 has NULs -> binary
        "empty.py": b"",
    }
    assert refs_of(tmp_path, files) == ["exact.py", "nul_late.py"]


def test_invalid_utf8_is_replaced_not_fatal(tmp_path):
    files = {"bad.py": b"\xff\xfe# REQ-1 \xc3\x28 \x80\n", "bad_doc.txt": b"\xff REQ-1\n"}
    assert refs_of(tmp_path, files) == ["bad.py", "bad_doc.txt"]


def test_invalid_utf8_in_spec(tmp_path):
    d = spec_scan(tmp_path, b"- REQ-1 caf\xe9 \xff title\n- REQ-2 ok\n")
    assert set(reqs(d)) == {"REQ-1", "REQ-2"}


def test_one_megabyte_single_line(tmp_path):
    files = {"long.py": b"# REQ-1 " + b"x" * 1_000_000 + b"\n", "long2.py": b"x" * 1_000_000 + b" REQ-1\n",
             "soup.py": b"REQ-" * 250_000 + b"\n"}
    assert refs_of(tmp_path, files) == ["long.py", "long2.py"]


def test_long_spec_line(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 " + "y" * 1_000_000 + "\n- REQ-2 b\n")
    assert len(reqs(d)["REQ-1"]["title"]) == 120 and "REQ-2" in reqs(d)


def test_crlf_code_file(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"c.py": b"x\r\n# REQ-1\r\n"})
    assert reqs(d)["REQ-1"]["code_refs"] == [{"file": "c.py", "line": 2}]


def test_posix_relative_sorted_paths(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"b/z.py": T, "a/y.py": T, "a/b/c.py": T, "m.py": T})
    files = [x["file"] for x in reqs(d)["REQ-1"]["code_refs"]]
    assert files == sorted(files) and all("\\" not in f and not f.startswith("/") for f in files)


def test_refs_sorted_by_file_then_line(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"b.py": "x\n# REQ-1\n# REQ-1\n", "a.py": "\n\n# REQ-1\n"})
    assert [(x["file"], x["line"]) for x in reqs(d)["REQ-1"]["code_refs"]] == [("a.py", 3), ("b.py", 2), ("b.py", 3)]


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlinks")
def test_symlink_loops_and_dir_symlinks_not_followed(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", "real/a.py": T, "ok.py": T})
    try:
        (tmp_path / "loop").mkdir()
        os.symlink(tmp_path / "loop", tmp_path / "loop" / "self")
        os.symlink(tmp_path, tmp_path / "loop" / "up")
        os.symlink(tmp_path / "real", tmp_path / "linkdir")
        os.symlink(tmp_path / "docs", tmp_path / "docs_link")
        os.symlink("b.py", tmp_path / "a_loop.py")
        os.symlink("a_loop.py", tmp_path / "b.py")
        os.symlink(tmp_path / "nonexistent", tmp_path / "dangling.py")
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symlinks")
    d = scan(tmp_path)  # must terminate (subprocess timeout) and not crash
    r = reqs(d)["REQ-1"]
    assert sorted(x["file"] for x in r["code_refs"]) == ["ok.py", "real/a.py"]
    assert d["spec_files"] == ["docs/spec.md"] and len(d["requirements"]) == 1


# --------------------------------------------------------------------------- OZ-006 config
BASE = {"docs/spec.md": "- REQ-1 a\n", "src/a.py": T, "tests/test_a.py": T}


def with_cfg(tmp_path, name, content, args=("check",)):
    make(tmp_path, {**BASE, name: content})
    return run([*args, tmp_path])


@pytest.mark.parametrize("name,content,needle", [
    (".spectrace.json", "{bad", "JSON"),
    (".spectrace.json", "[1]", "object"),
    ("spectrace.toml", "specs = [", "TOML"),
    ("spectrace.toml", 'specs = "docs/*.md"', "specs"),
    ("spectrace.toml", "specs = [1]", "specs"),
    ("spectrace.toml", "tests = 5", "tests"),
    ("spectrace.toml", 'exclude = "x"', "exclude"),
    ("spectrace.toml", 'prefixes = "REQ"', "prefixes"),
    ("spectrace.toml", "min_tested = 101", "min_tested"),
    ("spectrace.toml", "min_tested = -1", "min_tested"),
    ("spectrace.toml", 'min_tested = "5"', "min_tested"),
    ("spectrace.toml", "min_tested = true", "min_tested"),
    ("spectrace.toml", "min_implemented = 101", "min_implemented"),
    ("spectrace.toml", "min_implemented = -5", "min_implemented"),
    ("spectrace.toml", 'fail_on = ["bogus"]', "bogus"),
    ("spectrace.toml", 'fail_on = "orphan"', "fail_on"),
    ("spectrace.toml", 'require = ["x"]', "require"),
    ("spectrace.toml", 'require = "code"', "require"),
    (".spectrace.json", '{"min_tested": null}', "min_tested"),
    (".spectrace.json", '{"specs": {"a": 1}}', "specs"),
    (".spectrace.json", b"\xff\xfe\x00", "JSON"),
    ("spectrace.toml", b"\xff\xfe\x00", "TOML"),
    ("pyproject.toml", "[tool.spectrace\n", "TOML"),
    ("pyproject.toml", "[tool.spectrace]\nmin_tested = 500\n", "min_tested"),
])
def test_bad_config_exits_2_with_message(tmp_path, name, content, needle):
    r = with_cfg(tmp_path, name, content)
    no_traceback(r)
    assert r.returncode == 2, (r.stdout, r.stderr)
    assert needle in r.stderr and r.stderr.startswith("spectrace: error:")


def test_unknown_key_warns_only(tmp_path):
    r = with_cfg(tmp_path, "spectrace.toml", "foo = 1\n", args=("scan",))
    assert r.returncode == 0 and "foo" in r.stderr and "warning" in r.stderr


def test_unknown_key_in_json_and_pyproject(tmp_path):
    r = with_cfg(tmp_path, ".spectrace.json", '{"zzz": 1}', args=("scan",))
    assert r.returncode == 0 and "zzz" in r.stderr
    p = tmp_path / "p2"
    make(p, {**BASE, "pyproject.toml": "[tool.spectrace]\nbogus = 1\n"})
    r = run(["scan", p])
    assert r.returncode == 0 and "bogus" in r.stderr


def test_config_precedence(tmp_path):
    files = {**BASE, "spectrace.toml": 'prefixes = ["TOMLP"]\n', ".spectrace.json": '{"prefixes": ["JSONP"]}',
             "pyproject.toml": '[tool.spectrace]\nprefixes = ["PYP"]\n', "c.json": '{"prefixes": ["CLIP"]}'}
    make(tmp_path, files)
    assert scan(tmp_path)["config"]["prefixes"] == ["TOMLP"]
    assert scan(tmp_path, "--config", tmp_path / "c.json")["config"]["prefixes"] == ["CLIP"]
    (tmp_path / "spectrace.toml").unlink()
    assert scan(tmp_path)["config"]["prefixes"] == ["JSONP"]
    (tmp_path / ".spectrace.json").unlink()
    assert scan(tmp_path)["config"]["prefixes"] == ["PYP"]


def test_pyproject_without_tool_section_is_ignored(tmp_path):
    make(tmp_path, {**BASE, "pyproject.toml": "[project]\nname = 'x'\n"})
    assert run(["check", tmp_path]).returncode == 0


def test_config_missing_file_and_directory(tmp_path):
    make(tmp_path, BASE)
    for target in (tmp_path / "nope.toml", tmp_path / "docs"):
        r = run(["scan", "--config", target, tmp_path])
        no_traceback(r)
        assert r.returncode == 2 and "config" in r.stderr


def test_config_relative_to_cwd(tmp_path):
    make(tmp_path, {**BASE, "alt.toml": 'prefixes = ["ZZ"]\n'})
    r = run(["scan", "--format", "json", "--config", "alt.toml", "."], cwd=tmp_path)
    assert r.returncode == 0 and json.loads(r.stdout)["config"]["prefixes"] == ["ZZ"]


def test_custom_specs_and_tests_globs(tmp_path):
    make(tmp_path, {"req/a.md": "- REQ-1 a\n", "req/README.md": "- REQ-2 r\n", "docs/spec.md": "- REQ-3 ignored\n",
                    "x/t.py": T, "src/a.py": T, "spectrace.toml": 'specs = ["req/*.md"]\ntests = ["x/**"]\n'})
    d = scan(tmp_path)
    assert list(reqs(d)) == ["REQ-1"] and d["spec_files"] == ["req/a.md"]
    assert reqs(d)["REQ-1"]["status"] == "done"


def test_empty_tests_and_specs_lists(tmp_path):
    make(tmp_path, {**BASE, "spectrace.toml": "tests = []\n"})
    assert reqs(scan(tmp_path))["REQ-1"]["status"] == "untested"
    make(tmp_path, {"spectrace.toml": "specs = []\n"})
    d = scan(tmp_path)
    assert d["summary"]["total"] == 0 and d["issues"] == []


def test_extra_prefixes_make_orphans(tmp_path):
    d = spec_scan(tmp_path, "- REQ-1 a\n", {"spectrace.toml": 'prefixes = ["TODO", "NFR"]\n', "src/a.py": "# TODO-5 NFR-2 REQ-1\n"})
    assert sorted(kinds(d)) == [("orphan", "NFR-2"), ("orphan", "TODO-5"), ("untested", "REQ-1")]


def test_empty_toml_is_fine(tmp_path):
    make(tmp_path, {**BASE, "spectrace.toml": b""})
    assert run(["check", tmp_path]).returncode == 0


def test_json_config_values_reflected(tmp_path):
    make(tmp_path, {**BASE, ".spectrace.json": json.dumps(
        {"min_tested": 12.5, "min_implemented": 3, "fail_on": ["orphan"], "exclude": ["zz/**"]})})
    c = scan(tmp_path)["config"]
    assert (c["min_tested"], c["min_implemented"], c["fail_on"], c["exclude"]) == (12.5, 3, ["orphan"], ["zz/**"])
    assert set(c) == {"specs", "tests", "exclude", "prefixes", "require", "fail_on", "min_tested", "min_implemented"}


# --------------------------------------------------------------------------- OZ-007 CLI
@pytest.fixture
def proj(tmp_path):
    return make(tmp_path / "proj", {"docs/spec.md": "- REQ-1 a\n- REQ-2 b\n", "src/a.py": T, "tests/test_a.py": T})


def test_version():
    r = run(["--version"])
    assert r.returncode == 0 and r.stdout.strip() == "spectrace 2.0.0"


def test_help_and_garbage_command():
    assert run(["--help"]).returncode == 0
    r = run(["frobnicate"])
    assert r.returncode == 2 and "Traceback" not in r.stderr


def test_default_command_is_scan(proj):
    a = run([], cwd=proj)
    b = run(["scan", proj])
    c = run([proj])
    assert a.returncode == b.returncode == c.returncode == 0
    assert a.stdout == b.stdout == c.stdout and "Summary" in a.stdout


def test_scan_never_exits_1_check_does(proj):
    assert run(["scan", proj]).returncode == 0
    r = run(["check", proj])
    assert r.returncode == 1 and "FAILED" in r.stderr
    make(proj, {"spectrace.toml": "min_tested = 100\n"})
    assert run(["scan", proj]).returncode == 0


def test_check_pass_exit_0(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", "a.py": T, "tests/t.py": T})
    r = run(["check", tmp_path])
    assert r.returncode == 0 and "passed" in r.stderr


def test_missing_path_and_file_path(proj):
    for target in (proj / "nope", proj / "docs" / "spec.md"):
        r = run(["scan", target])
        no_traceback(r)
        assert r.returncode == 2 and "not a directory" in r.stderr


def test_show_known_unknown(proj):
    r = run(["show", "REQ-1", proj])
    assert r.returncode == 0
    for needle in ("REQ-1", "done", "docs/spec.md:1", "src/a.py:1", "tests/test_a.py:1"):
        assert needle in r.stdout
    r = run(["show", "REQ-99", proj])
    no_traceback(r)
    assert r.returncode == 2 and "REQ-99" in r.stderr and r.stdout == ""
    r = run(["show", "not an id", proj])
    no_traceback(r)
    assert r.returncode == 2


def test_show_lists_doc_refs(proj):
    make(proj, {"README.md": "REQ-1 documented\n"})
    assert "README.md:1" in run(["show", "REQ-1", proj]).stdout


def test_show_requires_id():
    assert run(["show"]).returncode == 2


def test_invalid_format_is_usage_error(proj):
    r = run(["scan", "--format", "xml", proj])
    assert r.returncode == 2 and "Traceback" not in r.stderr


@pytest.mark.parametrize("fmt", ["text", "json", "markdown", "html", "github"])
def test_every_format_works_on_scan_and_check(proj, fmt):
    assert run(["scan", "--format", fmt, proj]).returncode == 0
    assert run(["check", "--format", fmt, proj]).returncode == 1


@pytest.mark.skipif(os.name == "nt", reason="Windows console encoding differs from the UTF-8 file")
@pytest.mark.parametrize("fmt,ext", [("json", "json"), ("html", "html"), ("markdown", "md"), ("text", "txt"), ("github", "gh")])
def test_output_file(proj, fmt, ext):
    out = proj.parent / f"out.{ext}"  # outside the scanned root so it cannot influence the scan
    r = run(["scan", "--format", fmt, "-o", out, proj])
    assert r.returncode == 0 and out.exists() and out.stat().st_size > 0
    assert r.stdout == ""
    assert not [p for p in proj.parent.iterdir() if p.name.endswith(".tmp")]
    assert out.read_text(encoding="utf-8") == run(["scan", "--format", fmt, proj]).stdout


def test_output_long_form_overwrites(proj):
    out = proj / "o.json"
    out.write_text("old")
    assert run(["scan", "--format", "json", "--output", out, proj]).returncode == 0
    assert json.loads(out.read_text())["tool"] == "spectrace"


def test_output_to_missing_dir_readable_error(proj):
    r = run(["scan", "-o", proj / "no" / "such" / "out.txt", proj])
    no_traceback(r)
    assert r.returncode == 2 and r.stderr.startswith("spectrace: cannot write ") and ".tmp" not in r.stderr


def test_output_to_directory_readable_error(proj):
    r = run(["scan", "-o", proj / "docs", proj])
    no_traceback(r)
    assert r.returncode == 2 and r.stderr.startswith("spectrace: cannot write ") and ".tmp" not in r.stderr
    assert (proj / "docs" / "spec.md").exists()


def test_badge_output_missing_dir_readable_error(proj):
    r = run(["badge", "-o", proj / "no" / "such" / "b.svg", proj])
    no_traceback(r)
    assert r.returncode == 2 and r.stderr.startswith("spectrace: cannot write ") and ".tmp" not in r.stderr


@pytest.mark.skipif(os.name != "posix", reason="pty is POSIX only")
def test_color_only_on_tty_and_no_color(proj):
    import pty

    def tty(args, env=None):
        m, s = pty.openpty()
        e = dict(os.environ)
        e.pop("NO_COLOR", None)
        e.update(env or {})
        pr = subprocess.Popen([sys.executable, "-m", "spectrace", *map(str, args)], stdout=s, stderr=subprocess.PIPE, env=e)
        pr.wait(timeout=60)
        pr.stderr.close()
        os.close(s)
        out = b""
        try:
            while True:
                chunk = os.read(m, 4096)
                if not chunk:
                    break
                out += chunk
        except OSError:
            pass
        os.close(m)
        return out

    assert b"\x1b[" in tty(["scan", proj])
    assert b"\x1b[" not in tty(["scan", proj], {"NO_COLOR": "1"})
    assert b"\x1b[" not in tty(["scan", "--no-color", proj])
    assert b"\x1b[" not in tty(["scan", "--format", "json", proj])


def test_no_color_on_pipe(proj):
    assert "\x1b[" not in run(["scan", proj]).stdout
    assert "\x1b[" not in run(["scan", "--no-color", proj]).stdout
    assert "\x1b[" not in run(["scan", proj], env={"NO_COLOR": "1"}).stdout


def test_quiet_flag_accepted_and_keeps_exit_codes(proj):
    # SPEC-BELIRSIZ: spec does not define what -q suppresses; only accept + exit codes + valid JSON are asserted.
    assert run(["scan", "-q", proj]).returncode == 0
    assert run(["scan", "--quiet", proj]).returncode == 0
    assert run(["check", "-q", proj]).returncode == 1
    assert json.loads(run(["scan", "-q", "--format", "json", proj]).stdout)["summary"]["total"] == 2


def test_check_flags(tmp_path):
    make(tmp_path, {"docs/spec.md": "- [x] REQ-1 a\n- REQ-2 b\n- ~~REQ-3~~ c\n", "src/a.py": "# REQ-1 REQ-3 REQ-4\n"})
    assert run(["check", tmp_path]).returncode == 1
    r = run(["check", "--fail-on", "claimed_untested", tmp_path])
    assert r.returncode == 1 and "claimed_untested" in r.stderr
    assert run(["check", "--fail-on", "deprecated_referenced", tmp_path]).returncode == 1
    assert run(["check", "--fail-on", "duplicate", tmp_path]).returncode == 0
    assert run(["check", "--fail-on", "orphan, duplicate", tmp_path]).returncode == 1
    assert run(["check", "--fail-on", "", tmp_path]).returncode == 0
    r = run(["check", "--fail-on", "bogus", tmp_path])
    no_traceback(r)
    assert r.returncode == 2 and "bogus" in r.stderr


def test_check_thresholds(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n- REQ-2 b\n", "src/a.py": "# REQ-1 REQ-2\n", "tests/test_a.py": "# REQ-1\n",
                    "spectrace.toml": "fail_on = []\n"})
    assert run(["check", tmp_path]).returncode == 0
    assert run(["check", "--min-tested", "50", tmp_path]).returncode == 0
    r = run(["check", "--min-tested", "50.1", tmp_path])
    assert r.returncode == 1 and "min_tested" in r.stderr
    assert run(["check", "--min-implemented", "100", tmp_path]).returncode == 0
    assert run(["check", "--min-tested", "0", "--min-implemented", "0", tmp_path]).returncode == 0
    (tmp_path / "spectrace.toml").write_text("fail_on = []\nmin_tested = 100\n")  # CLI overrides config
    assert run(["check", tmp_path]).returncode == 1
    assert run(["check", "--min-tested", "0", tmp_path]).returncode == 0


@pytest.mark.parametrize("opt,val", [("--min-tested", "101"), ("--min-tested", "-1"), ("--min-tested", "abc"),
                                     ("--min-implemented", "101"), ("--min-implemented", "-0.1"), ("--min-implemented", "x")])
def test_check_bad_numbers_exit_2(proj, opt, val):
    r = run(["check", opt, val, proj])
    no_traceback(r)
    assert r.returncode == 2


def test_scan_rejects_check_only_flags(proj):
    assert run(["scan", "--min-tested", "10", proj]).returncode == 2


def test_relative_path_and_root_is_absolute(proj):
    r = run(["scan", "--format", "json", "."], cwd=proj)
    assert json.loads(r.stdout)["root"] == str(proj.resolve())


def test_invalid_config_with_every_subcommand(proj):
    make(proj, {".spectrace.json": "{bad"})
    for cmd in (["scan"], ["check"], ["show", "REQ-1"], ["badge"]):
        r = run([*cmd, proj])
        no_traceback(r)
        assert r.returncode == 2, cmd


# --------------------------------------------------------------------------- OZ-008 text
def test_text_report_shape(proj):
    out = run(["scan", proj]).stdout
    for needle in ("spectrace 2.0.0", "Specs: docs/spec.md", "Summary", "Requirements", "Implemented", "Tested",
                   "Issues", "ID", "STATUS", "CODE", "TEST", "TITLE", "REQ-1", "REQ-2", "unimplemented (1)",
                   "docs/spec.md:2", "50.0%"):
        assert needle in out, needle


def test_text_no_requirements_message(tmp_path):
    out = run(["scan", make(tmp_path, {"x.py": "1\n"})]).stdout
    assert "No requirements found" in out and "100.0%" in out


@pytest.mark.parametrize("enc", ["cp1252", "ascii"])
def test_text_ascii_fallback(proj, enc):
    make(proj, {"docs/extra.md": "- REQ-9 Kullan\u0131c\u0131 giri\u015fi \u65e5\u672c\u8a9e\n"})
    r = subprocess.run([sys.executable, "-m", "spectrace", "scan", str(proj)], capture_output=True,
                       env={**os.environ, "PYTHONIOENCODING": enc, "PYTHONUTF8": "0"})
    assert r.returncode == 0 and b"Traceback" not in r.stderr
    out = r.stdout.decode(enc, errors="strict")
    assert "Summary" in out and "REQ-1" in out
    assert re.search(r"\[[#-]{20}\]", out)  # bars degrade to ASCII on narrow encodings


@pytest.mark.parametrize("fmt", ["markdown", "github", "html", "json"])
def test_other_formats_survive_narrow_stdout(proj, fmt):
    make(proj, {"docs/extra.md": "- REQ-9 Kullan\u0131c\u0131 giri\u015fi \u65e5\u672c\u8a9e \U0001F600\n"})
    r = subprocess.run([sys.executable, "-m", "spectrace", "scan", "--format", fmt, str(proj)], capture_output=True,
                       env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"})
    assert r.returncode == 0 and b"Traceback" not in r.stderr and r.stdout


# --------------------------------------------------------------------------- OZ-009 JSON
def test_json_schema_keys(proj):
    d = scan(proj)
    assert list(d) == ["tool", "version", "schema", "root", "config", "files_scanned", "spec_files", "summary",
                       "requirements", "issues", "by_spec"]
    assert (d["tool"], d["version"], d["schema"]) == ("spectrace", "2.0.0", 1)
    assert list(d["summary"]) == ["total", "active", "deprecated", "done", "untested", "unimplemented",
                                  "implemented_pct", "tested_pct", "issues", "errors", "warnings"]
    assert list(d["requirements"][0]) == ["id", "prefix", "title", "status", "checked", "defined_at", "code_refs",
                                          "test_refs", "doc_refs"]
    assert list(d["issues"][0]) == ["kind", "severity", "id", "message", "file", "line"]
    assert d["files_scanned"] == 3 and d["spec_files"] == ["docs/spec.md"]
    assert isinstance(d["summary"]["implemented_pct"], float)


def test_output_is_deterministic_byte_for_byte(proj):
    make(proj, {"src/b.py": "# REQ-2 REQ-9\n", "README.md": "REQ-1\n"})
    # JSON has no timestamp field, so nothing needs to be excluded from the comparison.
    for fmt in ("json", "text", "markdown", "html", "github"):
        assert run(["scan", "--format", fmt, proj]).stdout == run(["scan", "--format", fmt, proj]).stdout, fmt


def test_json_order_independent_of_creation_order(tmp_path):
    a = make(tmp_path / "a", {"docs/spec.md": "- REQ-2 b\n- REQ-1 a\n", "z.py": "# REQ-1\n", "a.py": "# REQ-1\n"})
    b = make(tmp_path / "b", {"a.py": "# REQ-1\n", "z.py": "# REQ-1\n", "docs/spec.md": "- REQ-2 b\n- REQ-1 a\n"})
    da, db = scan(a), scan(b)
    da["root"] = db["root"] = ""
    assert da == db


# --------------------------------------------------------------------------- OZ-010 markdown
def test_markdown_structure_and_escaping(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a | b <i>x</i>\n", "src/a.py": T, "tests/test_a.py": T})
    out = run(["scan", "--format", "markdown", tmp_path]).stdout
    assert "## Summary" in out and "## Traceability matrix" in out and "## Issues" in out
    assert "| ID | Title | Status | Code | Tests |" in out
    row = [ln for ln in out.splitlines() if ln.startswith("| `REQ-1`")][0]
    assert r"a \| b" in row and "<i>" not in row
    assert len(re.findall(r"(?<!\\)\|", row)) == 6  # 5 cells -> exactly 6 unescaped pipes


def test_markdown_unicode_line_breaks_stay_in_one_row(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\u2028b\x85c\x0bd\x0ce\u2029f\n- REQ-2 ok\n"})
    out = run(["scan", "--format", "markdown", tmp_path]).stdout
    assert len([ln for ln in out.splitlines() if ln.startswith("| `REQ-")]) == 2


@pytest.mark.skipif(os.name == "nt", reason="Windows console encoding / filename rules")
def test_markdown_filename_with_newline_does_not_break_table(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", "src/a\nb.py": T, "src/c\r| d.py": T})
    out = run(["scan", "--format", "markdown", tmp_path]).stdout
    rows = [ln for ln in out.split("\n") if ln.startswith("| `REQ-1`")]
    assert len(rows) == 1 and rows[0].endswith("|")


def test_markdown_no_issues_and_groups(tmp_path, proj):
    ok = make(tmp_path / "okproj", {"docs/spec.md": "- REQ-1 a\n", "a.py": T, "tests/t.py": T})
    assert "No issues" in run(["scan", "--format", "markdown", ok]).stdout
    out = run(["scan", "--format", "markdown", proj]).stdout
    assert "Unimplemented (1)" in out and "REQ-2" in out


# --------------------------------------------------------------------------- OZ-011 HTML security / structure
HOSTILE = [
    "<script>alert(1)</script>", "</script><script>alert(2)</script>", '" onmouseover=alert(3) x="',
    "javascript:alert(4)", "<img src=x onerror=alert(5)>", "<!--<script>", "'><svg/onload=alert(6)>",
    "&lt;b&gt; &amp;", "\u2028</script>",
]


def html_of(root):
    r = run(["scan", "--format", "html", root])
    assert r.returncode == 0, r.stderr
    return r.stdout


def assert_no_active_markup(h):
    """Parse the page: no img/svg/iframe/object/embed element, no on* attribute, no javascript: URL attribute."""
    from html.parser import HTMLParser

    bad = []

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag in ("img", "svg", "iframe", "object", "embed", "base"):
                bad.append(tag)
            for k, v in attrs:
                if k.lower().startswith("on") or (v and v.strip().lower().startswith("javascript:")):
                    bad.append((tag, k))

    P().feed(h)
    assert not bad, bad


def only_two_script_tags(h):
    # one JSON data block + one inline app script; nothing injected
    return len(re.findall(r"<script\b", h, re.I)) == 2 and len(re.findall(r"</script", h, re.I)) == 2


@pytest.mark.parametrize("payload", HOSTILE)
def test_html_title_injection(tmp_path, payload):
    make(tmp_path, {"docs/spec.md": f"## REQ-1: A {payload} Z\n- REQ-2 {payload}\n", "src/a.py": "# REQ-1 REQ-77\n"})
    h = html_of(tmp_path)
    assert only_two_script_tags(h)
    m = re.search(r'<script type="application/json"[^>]*>(.*?)</script>', h, re.S)
    assert m and "<" not in m.group(1)
    data = json.loads(m.group(1))
    assert "Z" in reqs(data)["REQ-1"]["title"]
    assert_no_active_markup(h)


@pytest.mark.parametrize("payload", ["<script>x</script>", '"onmouseover=alert(1)', "javascript:alert(1)",
                                     "'><img src=x onerror=alert(1)>"])
def test_html_filename_injection(tmp_path, payload):
    fname = "src/" + payload.replace("/", "_") + ".py"
    try:
        make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", fname: "# REQ-1 REQ-77\n"})
    except OSError:
        pytest.skip("filename not supported by this filesystem")
    h = html_of(tmp_path)
    assert only_two_script_tags(h)
    assert_no_active_markup(h)
    assert "<script>x" not in h


def test_html_self_contained_light_dark(proj):
    h = html_of(proj)
    assert "prefers-color-scheme" in h and "<style" in h
    assert not re.findall(r'(?:src|href)\s*=\s*["\']?(?:https?:)?//', h, re.I)
    assert not re.findall(r"url\(\s*[\"']?(?:https?:)?//", h, re.I) and "@import" not in h
    assert "<input" in h  # search control exists
    assert "REQ-1" in h and "src/a.py:1" in h


def test_html_zero_requirements(tmp_path):
    assert only_two_script_tags(html_of(make(tmp_path, {"x.py": "1\n"})))


# --------------------------------------------------------------------------- OZ-012 GitHub annotations
def test_github_format_lines_and_pointers(proj):
    out = run(["scan", "--format", "github", proj]).stdout.splitlines()
    assert out == ["::error file=docs/spec.md,line=2,title=spectrace::REQ-2 (b) has no code implementing it"] or \
        out == ["::error file=docs/spec.md,line=2,title=spectrace::REQ-2 (b) has code but no tests"]
    make(proj, {"src/z.py": "# REQ-5\n", "docs/extra.md": "- [x] REQ-6 six\n- ~~REQ-7~~ old\n", "src/q.py": "# REQ-7\n"})
    lines = run(["scan", "--format", "github", proj]).stdout.splitlines()
    assert all(ln.startswith(("::error file=", "::warning file=")) for ln in lines)
    assert any(ln.startswith("::error file=src/z.py,line=1,title=spectrace::REQ-5 ") for ln in lines)
    assert any(ln.startswith("::warning file=docs/extra.md,line=2,") for ln in lines)  # deprecated_referenced
    assert any(ln.startswith("::warning file=docs/extra.md,line=1,") for ln in lines)  # claimed_untested


def test_github_clean_project_has_no_annotations(tmp_path):
    out = run(["scan", "--format", "github", make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", "a.py": T, "tests/t.py": T})]).stdout
    assert [ln for ln in out.splitlines() if ln.startswith("::")] == []


def test_github_escaping_of_titles(tmp_path):
    spec = "## REQ-1: A\rline2 ::error::fake1 100% \u2028::error::fake2 \x85 x\x0b y\n- REQ-2 ok %0A %25\n"
    make(tmp_path, {"docs/spec.md": spec.encode("utf-8")})
    out = run(["scan", "--format", "github", tmp_path]).stdout
    lines = out.splitlines()
    assert len(lines) == 2 and all(ln.startswith("::error file=docs/spec.md,line=") for ln in lines)
    assert "100%25" in out


@pytest.mark.skipif(os.name == "nt", reason="Windows console encoding / filename rules")
def test_github_escaping_of_filenames(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", "src/a,b:c%d.py": "# REQ-77\n", "src/n\n::error::fake3.py": "# REQ-78\n",
                    "src/r\r::warning::f4.py": "# REQ-79\n"})
    lines = run(["scan", "--format", "github", tmp_path]).stdout.splitlines()
    assert all(ln.startswith("::error file=") for ln in lines)
    assert len(lines) == 4  # one unimplemented + three orphans: no injected extra lines
    assert any("file=src/a%2Cb%3Ac%25d.py,line=1," in ln for ln in lines)
    assert any("file=src/n%0A%3A%3Aerror%3A%3Afake3.py," in ln for ln in lines)
    assert any("file=src/r%0D%3A%3Awarning%3A%3Af4.py," in ln for ln in lines)


# --------------------------------------------------------------------------- OZ-013 show
def test_show_deprecated_and_unreferenced(tmp_path):
    make(tmp_path, {"docs/spec.md": "- ~~REQ-1~~ old\n- REQ-2 b\n"})
    r = run(["show", "REQ-1", tmp_path])
    assert r.returncode == 0 and "deprecated" in r.stdout
    r = run(["show", "REQ-2", tmp_path])
    assert r.returncode == 0 and "unimplemented" in r.stdout


# --------------------------------------------------------------------------- OZ-014 init
def test_init_writes_valid_commented_toml(tmp_path):
    tomllib = pytest.importorskip("tomllib")
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n- FR-2 b\n", "specs/x.md": "- NFR-3 c\n"})
    assert run(["init", tmp_path]).returncode == 0
    text = (tmp_path / "spectrace.toml").read_text()
    assert tomllib.loads(text) == {}
    assert "docs/spec.md" in text and "FR, NFR, REQ" in text
    assert run(["scan", tmp_path]).returncode == 0
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]


def test_init_is_idempotent_and_force(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n"})
    assert run(["init", tmp_path]).returncode == 0
    (tmp_path / "spectrace.toml").write_text("# mine\n")
    r = run(["init", tmp_path])
    assert r.returncode == 0 and "already exists" in r.stdout
    assert (tmp_path / "spectrace.toml").read_text() == "# mine\n"
    assert run(["init", "--force", tmp_path]).returncode == 0
    assert (tmp_path / "spectrace.toml").read_text() != "# mine\n"


def test_init_without_specs(tmp_path):
    make(tmp_path, {"x.py": "1\n"})
    assert run(["init", tmp_path]).returncode == 0
    assert "none yet" in (tmp_path / "spectrace.toml").read_text()


def test_init_bad_path(tmp_path):
    r = run(["init", tmp_path / "nope"])
    no_traceback(r)
    assert r.returncode == 2


# --------------------------------------------------------------------------- OZ-017 init --agents (documented order: PATH --agents [FILE])
def agents(root, *extra):
    return run(["init", root, "--agents", *extra])


def test_agents_create_and_idempotent(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n"})
    r = agents(tmp_path)
    assert r.returncode == 0 and "created AGENTS.md" in r.stdout
    first = (tmp_path / "AGENTS.md").read_bytes()
    assert first.count(b"<!-- spectrace:start -->") == 1 and first.count(b"<!-- spectrace:end -->") == 1
    assert (tmp_path / "spectrace.toml").exists()
    r = agents(tmp_path)
    assert r.returncode == 0 and "AGENTS.md is already up to date" in r.stdout
    assert (tmp_path / "AGENTS.md").read_bytes() == first


def test_agents_keeps_other_bytes_and_crlf(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", "CLAUDE.md": b"# Mine\r\nline\r\n\r\ntail no newline"})
    assert agents(tmp_path, "CLAUDE.md").returncode == 0
    c = (tmp_path / "CLAUDE.md").read_bytes()
    assert c.startswith(b"# Mine\r\nline\r\n\r\ntail no newline")
    assert c.count(b"\n") == c.count(b"\r\n")  # no bare LF introduced into a CRLF file
    assert "already up to date" in agents(tmp_path, "CLAUDE.md").stdout
    assert (tmp_path / "CLAUDE.md").read_bytes() == c
    stale = c.replace(b"<!-- spectrace:start -->", b"<!-- spectrace:start -->\r\nSTALE", 1) + b"after\r\n"
    (tmp_path / "CLAUDE.md").write_bytes(stale)
    assert agents(tmp_path, "CLAUDE.md").returncode == 0
    new = (tmp_path / "CLAUDE.md").read_bytes()
    assert b"STALE" not in new and new.startswith(b"# Mine\r\nline\r\n\r\ntail no newline") and new.endswith(b"after\r\n")


@pytest.mark.parametrize("content", [
    b"# T\n<!-- spectrace:start -->\nold\n",
    b"# T\nx\n<!-- spectrace:end -->\ny\n",
    b"a\n<!-- spectrace:end -->\nb\n<!-- spectrace:start -->\nc\n",
    b"<!-- spectrace:start -->\n1\n<!-- spectrace:end -->\nm\n<!-- spectrace:start -->\n2\n<!-- spectrace:end -->\n",
])
def test_agents_malformed_markers_refuse_and_keep_file(tmp_path, content):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", "A.md": content})
    r = agents(tmp_path, "A.md")
    no_traceback(r)
    assert r.returncode == 2 and "spectrace:start" in r.stderr and "spectrace:end" in r.stderr
    assert (tmp_path / "A.md").read_bytes() == content


def test_agents_non_utf8_target_preserved_byte_for_byte(tmp_path):
    original = b"\xff\xfe abc \xc3\x28\n"
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", "A.md": original})
    r = agents(tmp_path, "A.md")
    no_traceback(r)
    assert r.returncode in (0, 2)
    if r.returncode == 0:
        assert (tmp_path / "A.md").read_bytes().startswith(original)


def test_agents_missing_subdirectory_is_readable_error(tmp_path):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n"})
    r = agents(tmp_path, "sub/dir/A.md")
    no_traceback(r)
    assert r.returncode == 2 and "sub/dir/A.md" in r.stderr and not (tmp_path / "sub").exists()


# --------------------------------------------------------------------------- OZ-015 badge
def badge_for(tmp_path, tested, total):
    spec = "".join(f"- REQ-{i} x\n" for i in range(total))
    code = "# " + " ".join(f"REQ-{i}" for i in range(total)) + "\n"
    test = "# " + " ".join(f"REQ-{i}" for i in range(tested)) + "\n"
    root = make(tmp_path, {"docs/spec.md": spec, "src/a.py": code, "tests/test_a.py": test})
    out = root / "b.svg"
    r = run(["badge", "-o", out, root])
    assert r.returncode == 0, r.stderr
    return out.read_text(encoding="utf-8")


@pytest.mark.parametrize("tested,total,pct,color", [
    (9, 10, 90, "#4c1"), (10, 10, 100, "#4c1"), (90, 100, 90, "#4c1"),
    (89, 100, 89, "#a4a61d"), (7, 10, 70, "#a4a61d"),
    (69, 100, 69, "#dfb317"), (5, 10, 50, "#dfb317"),
    (49, 100, 49, "#e05d44"), (0, 3, 0, "#e05d44"),
])
def test_badge_thresholds(tmp_path, tested, total, pct, color):
    svg = badge_for(tmp_path, tested, total)
    assert svg.lstrip().startswith("<svg") and f"{pct}% tested" in svg and color in svg
    assert "spectrace" in svg
    assert not re.search(r"(?:href|src)=|@import|@font-face|font-family:\s*url", svg)


def test_badge_zero_requirements_is_100(tmp_path):
    root = make(tmp_path, {"x.py": "1\n"})
    out = root / "b.svg"
    assert run(["badge", "-o", out, root]).returncode == 0
    assert "100% tested" in out.read_text()


def test_badge_default_name_written_exactly_once_and_atomic(tmp_path):
    root = make(tmp_path / "p", {"docs/spec.md": "- REQ-1 a\n"})
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    r = run(["badge", root], cwd=cwd)
    assert r.returncode == 0 and "spectrace-badge.svg" in r.stdout
    # SPEC-BELIRSIZ: spec does not say whether the default file lands in cwd or in PATH; require exactly one.
    written = [p for p in (cwd / "spectrace-badge.svg", root / "spectrace-badge.svg") if p.exists()]
    assert len(written) == 1
    assert not [p for p in list(cwd.iterdir()) + list(root.iterdir()) if p.name.endswith(".tmp")]


def test_badge_xml_wellformed(tmp_path):
    import xml.dom.minidom
    xml.dom.minidom.parseString(badge_for(tmp_path, 3, 4))


# --------------------------------------------------------------------------- FORMER DEFECTS (fixed per spec Clarifications)
def test_bug1_bom_spec_first_line_defined(tmp_path):
    make(tmp_path, {"docs/spec.md": b"\xef\xbb\xbf## REQ-1: first\r\n- REQ-2 second\r\n"})
    assert list(reqs(scan(tmp_path))) == ["REQ-1", "REQ-2"]


def test_bug2_bom_json_config_accepted(tmp_path):
    make(tmp_path, {**BASE, ".spectrace.json": b"\xef\xbb\xbf" + b'{"prefixes": ["Q"]}'})
    r = run(["scan", tmp_path])
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(sys.platform != "linux", reason="needs a filesystem that accepts arbitrary bytes in names")
@pytest.mark.parametrize("fmt", ["text", "markdown", "html", "github"])
def test_bug3_non_utf8_filename_with_output_file(tmp_path, fmt):
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n"})
    (tmp_path / "src").mkdir()
    try:
        with open(os.fsencode(tmp_path) + b"/src/bad\xff.py", "wb") as fh:
            fh.write(b"# REQ-1 REQ-9\n")
    except OSError:
        pytest.skip("filesystem rejects non-UTF-8 names")
    r = run(["scan", "--format", fmt, "-o", tmp_path / "o.out", tmp_path])
    assert "Traceback" not in r.stderr
    assert r.returncode == 0


def test_bug4_output_error_names_requested_file(proj):
    r = run(["scan", "-o", proj / "no" / "such" / "out.txt", proj])
    assert r.returncode == 2 and "out.txt" in r.stderr and ".tmp" not in r.stderr
