# OZ-018: by_spec tests
# OZ-019: todo tests
# OZ-020: skeleton tests
# OZ-021: SARIF tests
# OZ-022: history tests
# OZ-023: MCP tests
# OZ-024: CI template tests
# OZ-011: advanced HTML report tests
import io
import json
import os
import shutil
import subprocess

import pytest

from spectrace.cli import main
from spectrace.mcp_server import handle, serve
from spectrace.model import Config
from spectrace.reporters import sarif, html as html_rep, markdown
from spectrace import history, skeleton, todo
from spectrace.util import UnsafePath, safe_join

SPEC_A = "## REQ-1: Alpha\n## REQ-2: Beta\n## REQ-3: Gamma [x]\n"
SPEC_B = "## API-1: Api one\n"
FILES = {
    "docs/a.md": SPEC_A,
    "docs/b.md": SPEC_B,
    "src/x.py": "# REQ-1 REQ-2 API-1\n",
    "tests/test_x.py": "# REQ-1\n",
}


def report(scan, files=FILES):
    return scan(files).to_dict()


def cli(capsys, *args):
    code = main(list(args))
    cap = capsys.readouterr()
    return code, cap.out, cap.err


# ---- by_spec (OZ-018)
def test_by_spec_breakdown(scan):  # OZ-018
    rows = {r["file"]: r for r in report(scan)["by_spec"]}
    assert rows["docs/a.md"]["active"] == 3 and rows["docs/a.md"]["done"] == 1
    assert rows["docs/a.md"]["implemented_pct"] == 66.7 and rows["docs/a.md"]["tested_pct"] == 33.3
    assert rows["docs/b.md"]["untested"] == 1


def test_by_spec_in_text_and_markdown(scan, project, capsys):  # OZ-018
    root = project(FILES)
    _, out, _ = cli(capsys, "scan", root, "--no-color")
    assert "By spec file" in out and "docs/b.md" in out
    assert "## By spec file" in markdown.render(report(scan))


# ---- todo (OZ-019)
def test_todo_priorities(scan):  # OZ-019
    items = todo.build_todo(report(scan))
    ids = [(i["id"], i["priority"], i["action"]) for i in items]
    assert ids[0] == ("REQ-3", 1, "implement")  # unimplemented and checked [x]
    assert ("REQ-2", 2, "write test") in ids and ("API-1", 2, "write test") in ids
    assert [i["priority"] for i in items] == sorted(i["priority"] for i in items)


def test_todo_includes_duplicates(scan):  # OZ-019
    items = todo.build_todo(report(scan, {"docs/a.md": "## REQ-1: a\n## REQ-1: b\n"}))
    assert any(i["action"] == "fix duplicate" and i["priority"] == 1 for i in items)


def test_todo_cli_formats(project, capsys):  # OZ-019
    root = project(FILES)
    code, out, _ = cli(capsys, "todo", root, "--format", "json")
    data = json.loads(out)
    assert code == 0 and data["count"] == 3 and data["items"][0]["id"] == "REQ-3"
    _, out, _ = cli(capsys, "todo", root, "--limit", "1")
    assert "1 item to do" in out
    _, out, _ = cli(capsys, "todo", root, "--format", "markdown")
    assert "| P1 | REQ-3 |" in out
    assert cli(capsys, "todo", root, "--format", "html")[0] == 2
    assert cli(capsys, "todo", root, "--limit", "0")[0] == 2


def test_todo_clean_project(project, capsys):  # OZ-019
    root = project({"docs/a.md": "## REQ-1: a\n", "src/a.py": "# REQ-1\n", "tests/test_a.py": "# REQ-1\n"})
    assert "Nothing to do" in cli(capsys, "todo", root)[1]


def test_todo_markdown_escapes(scan):  # OZ-019
    rep = {"requirements": [{"id": "REQ-1", "title": "a|b <script>", "status": "untested", "checked": None,
                             "defined_at": {"file": "s.md", "line": 1}}], "issues": []}
    md = todo.render_markdown(todo.build_todo(rep))
    assert "<script>" not in md and "a\\|b" in md


# ---- skeletons (OZ-020)
def test_skeletons_do_not_count_as_tested(project, capsys):  # OZ-020
    root = project({"docs/a.md": "## REQ-1: a\n## REQ-2: b\n", "src/a.py": "# REQ-1 REQ-2\n"})
    code, out, _ = cli(capsys, "skeletons", root)
    assert code == 0
    path = os.path.join(root, "spectrace-skeletons", "test_req_skeleton.py")
    text = open(path, encoding="utf-8").read()
    assert "def test_req_1" in text and "pytest.skip" in text
    compile(text, path, "exec")
    _, out, _ = cli(capsys, "scan", root, "--format", "json")
    assert json.loads(out)["summary"]["untested"] == 2


def test_skeleton_moved_into_tests_still_not_counted(project, capsys):  # OZ-020
    root = project({"docs/a.md": "## REQ-1: a\n", "src/a.py": "# REQ-1\n"})
    cli(capsys, "skeletons", root)
    shutil.move(os.path.join(root, "spectrace-skeletons", "test_req_skeleton.py"), os.path.join(root, "tests_moved.py"))
    os.makedirs(os.path.join(root, "tests"), exist_ok=True)
    shutil.move(os.path.join(root, "tests_moved.py"), os.path.join(root, "tests", "test_req_skeleton.py"))
    _, out, _ = cli(capsys, "scan", root, "--format", "json")
    assert json.loads(out)["summary"]["untested"] == 1


def test_skeletons_js_and_no_overwrite(project, capsys):  # OZ-020
    root = project({"docs/a.md": "## REQ-1: a\n", "src/a.py": "# REQ-1\n"})
    cli(capsys, "skeletons", root, "--lang", "js")
    p = os.path.join(root, "spectrace-skeletons", "test_req_skeleton.js")
    assert "test.skip(" in open(p, encoding="utf-8").read()
    open(p, "w").write("mine")
    cli(capsys, "skeletons", root, "--lang", "js")
    assert open(p).read() == "mine"
    cli(capsys, "skeletons", root, "--lang", "js", "--force")
    assert open(p).read() != "mine"


def test_skeleton_title_injection_is_harmless(scan, tmp_path):  # OZ-020
    rep = {"requirements": [{"id": "REQ-1", "prefix": "REQ", "title": 'x"""\nimport os; os.system("boom") */',
                             "status": "untested", "test_refs": []}]}
    skeleton.generate(str(tmp_path), rep)
    text = (tmp_path / "spectrace-skeletons" / "test_req_skeleton.py").read_text(encoding="utf-8")
    compile(text, "s.py", "exec")
    assert "\nimport os" not in text


@pytest.mark.parametrize("bad", ["../evil", "/abs/evil", "a/../../evil", "C:\\evil", ""])
def test_skeleton_dir_must_stay_inside(project, capsys, bad):  # OZ-020
    root = project({"docs/a.md": "## REQ-1: a\n"})
    assert cli(capsys, "skeletons", root, "--dir", bad)[0] == 2
    with pytest.raises(UnsafePath):
        safe_join(root, bad)


# ---- SARIF (OZ-021)
def test_sarif_structure(scan):  # OZ-021
    doc = json.loads(sarif.render(report(scan)))
    assert doc["version"] == "2.1.0" and "$schema" in doc
    run = doc["runs"][0]
    assert run["tool"]["driver"]["name"] == "spectrace"
    res = run["results"]
    assert res and all(r["ruleId"].startswith("spectrace/") for r in res)
    first = res[0]
    assert run["tool"]["driver"]["rules"][first["ruleIndex"]]["id"] == first["ruleId"]
    loc = first["locations"][0]["physicalLocation"]
    assert loc["region"]["startLine"] >= 1 and loc["artifactLocation"]["uri"].startswith("docs/")


def test_sarif_cli_and_hostile_path(project, capsys):  # OZ-021
    root = project(FILES)
    code, out, _ = cli(capsys, "scan", root, "--format", "sarif")
    assert code == 0 and json.loads(out)["runs"][0]["results"]
    rep = {"version": "2", "issues": [{"kind": "orphan", "severity": "error", "id": "X-1",
                                       "message": "m\nn", "file": "a b/\x01c#.py", "line": 3}]}
    uri = json.loads(sarif.render(rep))["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri == "a%20b/%3Fc%23.py"


# ---- history (OZ-022)
def _git(root, *a):
    subprocess.run(["git", "-C", str(root), "-c", "user.email=t@t", "-c", "user.name=t", *a], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)


needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


@pytest.fixture
def repo(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    _git(tmp_path, "init", "-q")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "spec.md").write_text("## REQ-1: a\n## REQ-2: b\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "spec <b>only</b>")
    (tmp_path / "a.py").write_text("# REQ-1\n", encoding="utf-8")
    (tmp_path / "test_a.py").write_text("# REQ-1\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "half")
    (tmp_path / "b.py").write_text("# REQ-2\n", encoding="utf-8")
    (tmp_path / "test_b.py").write_text("# REQ-2\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "all")
    return tmp_path


def test_history_percentages(repo):  # OZ-022
    entries = history.collect(str(repo), 10)
    assert [e["done_pct"] for e in entries] == [0.0, 50.0, 100.0]
    assert entries[0]["subject"].startswith("spec")


def test_history_cli_formats(repo, capsys):  # OZ-022
    _, out, _ = cli(capsys, "history", str(repo), "--format", "json", "--limit", "2")
    assert [c["done_pct"] for c in json.loads(out)["commits"]] == [50.0, 100.0]
    _, out, _ = cli(capsys, "history", str(repo))
    assert "100%" in out and "####" in out
    _, out, _ = cli(capsys, "history", str(repo), "--format", "html")
    assert "<svg" in out and "<b>only</b>" not in out and "&lt;b&gt;" in out


def test_history_errors(tmp_path_factory, capsys, repo):  # OZ-022
    plain = tmp_path_factory.mktemp("plain")
    assert cli(capsys, "history", str(plain))[0] == 2  # not a repository
    assert cli(capsys, "history", str(repo), "--limit", "9999")[0] == 2
    assert cli(capsys, "history", str(repo), "--format", "sarif")[0] == 2


def test_history_archive_path_traversal_rejected(tmp_path):  # OZ-022
    import tarfile

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        data = b"x"
        info = tarfile.TarInfo("../escape.txt")
        info.size = 1
        t.addfile(info, io.BytesIO(data))
        link = tarfile.TarInfo("link")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        t.addfile(link)
    dest = tmp_path / "d"
    dest.mkdir()
    with pytest.raises(history.HistoryError):
        history.safe_extract(buf.getvalue(), str(dest))
    assert not (tmp_path / "escape.txt").exists()


def test_history_git_runs_without_shell(repo, monkeypatch):  # OZ-022
    calls = []
    real = subprocess.run

    def spy(*a, **k):
        calls.append((a, k))
        return real(*a, **k)

    monkeypatch.setattr(history.subprocess, "run", spy)
    history.collect(str(repo), 1)
    assert calls and all(isinstance(a[0], list) and k.get("shell") is False for a, k in calls)


# ---- MCP (OZ-023)
def rpc(root, *msgs):
    stdin = io.StringIO("".join((m if isinstance(m, str) else json.dumps(m)) + "\n" for m in msgs))
    out = io.StringIO()
    serve(root, Config(), stdin, out)
    return [json.loads(l) for l in out.getvalue().splitlines()]


def test_mcp_handshake_and_tools(project):  # OZ-023
    root = project(FILES)
    r = rpc(root,
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "spectrace_todo", "arguments": {"limit": 1}}})
    assert len(r) == 3  # the notification gets no reply
    assert r[0]["result"]["serverInfo"]["name"] == "spectrace"
    assert {t["name"] for t in r[1]["result"]["tools"]} == {"spectrace_todo", "spectrace_requirement", "spectrace_summary"}
    body = json.loads(r[2]["result"]["content"][0]["text"])
    assert body["count"] == 3 and len(body["items"]) == 1 and body["items"][0]["id"] == "REQ-3"


def test_mcp_requirement_and_summary(project):  # OZ-023
    root = project(FILES)
    r = rpc(root,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "spectrace_requirement", "arguments": {"id": "req-1"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "spectrace_summary"}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "spectrace_requirement", "arguments": {"id": "../../etc"}}})
    assert json.loads(r[0]["result"]["content"][0]["text"])["status"] == "done"
    assert json.loads(r[1]["result"]["content"][0]["text"])["total"] == 4
    assert r[2]["result"]["isError"] is True


def test_mcp_bad_input(project):  # OZ-023
    root = project(FILES)
    r = rpc(root, "{not json", {"jsonrpc": "2.0", "id": 1, "method": "nope"}, {"id": 2}, [1],
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "rm_rf"}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "spectrace_todo", "arguments": {"limit": "x"}}})
    assert r[0]["error"]["code"] == -32700
    assert r[1]["error"]["code"] == -32601
    assert r[2]["error"]["code"] == -32600 and r[3]["error"]["code"] == -32600
    assert r[4]["error"]["code"] == -32602
    assert r[5]["result"]["isError"] is True


def test_mcp_has_no_path_argument():  # OZ-023
    from spectrace.mcp_server import TOOLS

    for t in TOOLS:
        assert "path" not in t["inputSchema"]["properties"] and t["inputSchema"]["additionalProperties"] is False


def test_mcp_cli_runs(project, monkeypatch, capsys):  # OZ-023
    root = project(FILES)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"))
    code, out, _ = cli(capsys, "mcp", root)
    assert code == 0 and json.loads(out)["result"] == {}


# ---- advanced HTML (OZ-011)
def test_html_has_spec_table_and_next_up(scan):  # OZ-011
    out = html_rep.render(report(scan))
    assert "By spec file" in out and "docs/b.md" in out and "Next up" in out


def test_html_escapes_spec_names_and_titles(scan):  # OZ-011
    rep = report(scan)
    rep["by_spec"][0]["file"] = '<img src=x onerror=alert(1)>.md'
    rep["requirements"][0]["title"] = "<script>alert(1)</script>"
    rep["requirements"][0]["status"] = "untested"
    out = html_rep.render(rep)
    assert "<img src=x" not in out and "<script>alert(1)" not in out
    assert out.count("</script>") == out.count("<script")  # embedded JSON cannot close the tag


# ---- CI templates (OZ-024)
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _read(*p):
    path = os.path.join(ROOT, *p)
    if not os.path.exists(path):
        pytest.skip("not present")
    return open(path, encoding="utf-8").read()


def test_ci_templates():  # OZ-024
    assert "sarif-file" in _read("action.yml") and "--format sarif" in _read("action.yml")
    assert "SARIF_FILE" in _read("action.yml")  # input goes through env, not interpolated into the script
    assert "upload-sarif" in _read("docs", "integrations", "github-code-scanning.yml")
    assert "spectrace check" in _read("docs", "integrations", "gitlab-ci.yml")
    assert "spectrace check" in _read("docs", "integrations", "azure-pipelines.yml")


def test_history_disables_repo_hooks_like_fsmonitor(repo, monkeypatch):  # OZ-022 (hostile repo config must not run code)
    calls = []
    real = subprocess.run
    monkeypatch.setattr(history.subprocess, "run", lambda *a, **k: (calls.append(a[0]), real(*a, **k))[1])
    history.collect(str(repo), 1)
    assert all("core.fsmonitor=false" in c for c in calls)
