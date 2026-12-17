# OZ-004: reference extraction and classification tests
# OZ-005: analysis, issues and coverage tests
# OZ-009: deterministic ordering of requirements and issues
import pytest

from spectrace.analyze import analyze, evaluate_gate
from spectrace.model import Config, Definition, FileRef, natural_key
from spectrace.refs import classify, extract_refs

SPEC = "## REQ-1: One\n## REQ-2: Two\n## REQ-3: Three\n"


def by_id(report):
    return {r.id: r for r in report.requirements}


def kinds(report):
    return [(i.kind, i.id) for i in report.issues]


# ---- classification & extraction (OZ-004) -----------------------------

def test_classify_test_doc_code():
    c = Config()
    assert classify("tests/a.py", c) == "test"
    assert classify("test/a.py", c) == "test"
    assert classify("src/__tests__/a.js", c) == "test"
    assert classify("src/test_a.py", c) == "test"
    assert classify("src/a_test.go", c) == "test"
    assert classify("src/a.test.ts", c) == "test"
    assert classify("src/a.spec.ts", c) == "test"
    assert classify("app/src/test/java/A.java", c) == "test"
    assert classify("spec/models/a_spec.rb", c) == "test"
    assert classify("src/a.py", c) == "code"
    assert classify("notes.md", c) == "doc"
    assert classify("a.rst", c) == "doc"
    assert classify("a.txt", c) == "doc"
    assert classify("a.adoc", c) == "doc"
    assert classify("tests/notes.md", c) == "test"


def test_custom_tests_glob():
    assert classify("checks/a.py", Config(tests=["checks/**"])) == "test"
    assert classify("tests/a.py", Config(tests=["checks/**"])) == "code"


def test_extract_known_prefix_only_and_dedupe():
    text = "x REQ-1 y REQ-1 z\nUTF-8 and REQ-2\nxREQ-3 REQ-4abc REQ-5_x\n# REQ-6.\n"
    refs = extract_refs("src/a.py", text, {"REQ"}, Config())
    assert [(r.id, r.line) for r in refs] == [("REQ-1", 1), ("REQ-2", 2), ("REQ-6", 4)]
    assert all(r.kind == "code" for r in refs)


def test_extract_same_id_on_different_lines():
    refs = extract_refs("a.py", "REQ-1\nREQ-1\n", {"REQ"}, Config())
    assert [r.line for r in refs] == [1, 2]


def test_extract_ignore_marker_and_crlf():
    text = "REQ-1 spectrace:ignore\nREQ-2\r\nREQ-3\n"
    refs = extract_refs("a.py", text, {"REQ"}, Config())
    assert [(r.id, r.line) for r in refs] == [("REQ-2", 2), ("REQ-3", 3)]


def test_extract_no_prefixes():
    assert extract_refs("a.py", "REQ-1", set(), Config()) == []


# ---- status (OZ-005) ---------------------------------------------------

def test_statuses(scan):
    r = scan(
        {
            "docs/spec.md": SPEC,
            "src/a.py": "# REQ-1\n# REQ-2\n",
            "tests/test_a.py": "# REQ-1\n",
        }
    )
    st = {k: v.status for k, v in by_id(r).items()}
    assert st == {"REQ-1": "done", "REQ-2": "untested", "REQ-3": "unimplemented"}
    assert kinds(r) == [("unimplemented", "REQ-3"), ("untested", "REQ-2")]
    assert r.summary.done == 1 and r.summary.untested == 1 and r.summary.unimplemented == 1
    assert r.summary.errors == 2 and r.summary.warnings == 0


def test_test_only_is_unimplemented(scan):
    r = scan({"docs/spec.md": "- REQ-1 t\n", "tests/test_a.py": "# REQ-1\n"})
    assert by_id(r)["REQ-1"].status == "unimplemented"


def test_doc_refs_do_not_count(scan):
    r = scan({"docs/spec.md": "- REQ-1 t\n", "notes.md": "see REQ-1\n"})
    req = by_id(r)["REQ-1"]
    assert req.status == "unimplemented"
    assert [x.file for x in req.doc_refs] == ["notes.md"]


def test_spec_file_mentions_are_not_refs(scan):
    r = scan({"docs/spec.md": "- REQ-1 t\nsee also REQ-1 and REQ-77\n"})
    assert by_id(r)["REQ-1"].code_refs == []
    assert not any(i.kind == "orphan" for i in r.issues)


def test_require_test_only(scan):
    r = scan(
        {"docs/spec.md": "- REQ-1 a\n- REQ-2 b\n", "tests/test_a.py": "# REQ-1\n"},
        require=["test"],
    )
    st = {k: v.status for k, v in by_id(r).items()}
    assert st == {"REQ-1": "done", "REQ-2": "untested"}


def test_require_code_only(scan):
    r = scan(
        {"docs/spec.md": "- REQ-1 a\n- REQ-2 b\n", "src/a.py": "# REQ-1\n"},
        require=["code"],
    )
    st = {k: v.status for k, v in by_id(r).items()}
    assert st == {"REQ-1": "done", "REQ-2": "unimplemented"}


def test_deprecated_no_issues_and_excluded_from_active(scan):
    r = scan({"docs/spec.md": "- ~~REQ-1~~ old\n- REQ-2 b\n", "src/a.py": "# REQ-2\n", "tests/test_a.py": "# REQ-2\n"})
    assert by_id(r)["REQ-1"].status == "deprecated"
    assert r.issues == []
    assert (r.summary.total, r.summary.active, r.summary.deprecated) == (2, 1, 1)


def test_deprecated_referenced_warning(scan):
    r = scan({"docs/spec.md": "- REQ-1 (dropped)\n", "src/a.py": "# REQ-1\n"})
    assert kinds(r) == [("deprecated_referenced", "REQ-1")]
    assert r.issues[0].severity == "warning"
    assert r.issues[0].file == "docs/spec.md" and r.issues[0].line == 1


def test_orphans_code_and_test_not_doc(scan):
    r = scan(
        {
            "docs/spec.md": "- REQ-1 a\n",
            "src/a.py": "# REQ-1 REQ-9\n",
            "tests/test_a.py": "# REQ-1 REQ-8\n",
            "notes.md": "REQ-7\n",
        }
    )
    orphans = [(i.id, i.file, i.line) for i in r.issues if i.kind == "orphan"]
    assert orphans == [("REQ-8", "tests/test_a.py", 1), ("REQ-9", "src/a.py", 1)]


def test_config_prefixes_make_orphans_detectable(scan):
    r = scan({"docs/spec.md": "- REQ-1 a\n", "src/a.py": "# TASK-5\n"}, prefixes=["TASK"])
    assert ("orphan", "TASK-5") in kinds(r)
    r2 = scan({"docs/spec.md": "- REQ-1 a\n", "src/a.py": "# TASK-5\n"})
    assert ("orphan", "TASK-5") not in kinds(r2)


def test_duplicate_first_wins(scan):
    r = scan(
        {
            "docs/a.md": "## REQ-1: First\n",
            "docs/b.md": "## REQ-1: Second\n## REQ-1: Third\n",
        }
    )
    assert by_id(r)["REQ-1"].title == "First"
    dups = [i for i in r.issues if i.kind == "duplicate"]
    assert [(i.file, i.line) for i in dups] == [("docs/b.md", 1), ("docs/b.md", 2)]
    assert len(r.requirements) == 1


def test_claimed_untested(scan):
    r = scan({"docs/spec.md": "- [x] REQ-1 a\n- [x] REQ-2 b\n- [ ] REQ-3 c\n", "src/a.py": "# REQ-1 REQ-2\n", "tests/test_a.py": "# REQ-2\n"})
    claimed = [i.id for i in r.issues if i.kind == "claimed_untested"]
    assert claimed == ["REQ-1"]
    assert [i.severity for i in r.issues if i.kind == "claimed_untested"] == ["warning"]


def test_claimed_untested_skips_deprecated(scan):
    r = scan({"docs/spec.md": "- [x] REQ-1 a (deprecated)\n"})
    assert r.issues == []


# ---- percentages -------------------------------------------------------

def test_zero_active_is_hundred(scan):
    r = scan({"docs/spec.md": "# nothing\n"})
    assert (r.summary.implemented_pct, r.summary.tested_pct) == (100.0, 100.0)
    r = scan({"docs/spec.md": "- ~~REQ-1~~ x\n"})
    assert (r.summary.implemented_pct, r.summary.tested_pct) == (100.0, 100.0)
    assert isinstance(r.summary.tested_pct, float)


def test_percentages_rounded(scan):
    r = scan({"docs/spec.md": SPEC, "src/a.py": "# REQ-1\n", "tests/test_a.py": "# REQ-1 REQ-2\n"})
    assert r.summary.implemented_pct == 33.3
    assert r.summary.tested_pct == 66.7


# ---- ordering (OZ-009) -------------------------------------------------

def test_natural_order():
    ids = ["REQ-10", "REQ-2", "FR-3", "REQ-1", "FR-12"]
    assert sorted(ids, key=natural_key) == ["FR-3", "FR-12", "REQ-1", "REQ-2", "REQ-10"]


def test_requirements_natural_and_issue_order(scan):
    spec = "".join("- REQ-%d t\n" % n for n in (10, 2, 1)) + "- ~~FR-1~~ x\n"
    r = scan({"docs/spec.md": spec, "src/a.py": "# REQ-1\n# REQ-2\n# ZZ-1\n"})
    assert [q.id for q in r.requirements] == ["FR-1", "REQ-1", "REQ-2", "REQ-10"]
    assert [(i.kind, i.id) for i in r.issues] == [
        ("unimplemented", "REQ-10"),
        ("untested", "REQ-1"),
        ("untested", "REQ-2"),
    ]


def test_refs_sorted_by_file_line(scan):
    r = scan({"docs/spec.md": "- REQ-1 a\n", "src/b.py": "\n# REQ-1\n", "src/a.py": "# REQ-1\n# REQ-1\n"})
    refs = [(x.file, x.line) for x in by_id(r)["REQ-1"].code_refs]
    assert refs == [("src/a.py", 1), ("src/a.py", 2), ("src/b.py", 2)]


def test_warning_sorted_after_errors(scan):
    r = scan({"docs/spec.md": "- [x] REQ-1 a\n- REQ-2 b\n", "src/a.py": "# REQ-1\n"})
    sev = [i.severity for i in r.issues]
    assert sev == sorted(sev, key=lambda s: 0 if s == "error" else 1)


# ---- gate --------------------------------------------------------------

def test_gate_fail_on_and_thresholds(scan):
    r = scan({"docs/spec.md": SPEC, "src/a.py": "# REQ-1 REQ-2 REQ-3\n", "tests/test_a.py": "# REQ-1\n"})
    assert evaluate_gate(r)  # untested errors
    r.config.fail_on = []
    assert evaluate_gate(r) == []
    r.config.min_tested = 50
    assert "min_tested" in evaluate_gate(r)[0]
    r.config.min_tested = 0
    r.config.min_implemented = 100
    assert evaluate_gate(r) == []


def test_analyze_pure_function():
    defs = [Definition("REQ-1", "t", "docs/s.md", 1)]
    refs = [FileRef("REQ-1", "src/a.py", 4, "code"), FileRef("REQ-1", "tests/t.py", 2, "test")]
    rep = analyze("/r", Config(), defs, refs, 3, ["docs/s.md"])
    assert rep.requirements[0].status == "done"
    assert rep.summary.issues["orphan"] == 0
