# QA: OZ-001 OZ-007 OZ-014 OZ-015 OZ-017 OZ-007 OZ-008 OZ-001 OZ-006 OZ-001 OZ-007 platform robustness (G6a)
"""Windows/macOS/encoding scenarios from QA, exercised through the CLI and the library."""
import json
import os
import subprocess
import sys

import pytest

from spectrace import util, walker
from spectrace.analyze import scan_project
from spectrace.config import load_config
from spectrace.model import Config
from spectrace.reporters import text as text_reporter

SPEC = "- REQ-1 first\n- REQ-2 second\n"


def run(args, cwd=None, env=None):
    e = dict(os.environ)
    e.pop("NO_COLOR", None)
    e.update(env or {})
    return subprocess.run(
        [sys.executable, "-m", "spectrace", *map(str, args)],
        cwd=cwd, env=e, capture_output=True, timeout=120,
    )


def out(r):
    return r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def make(root, files):
    for name, content in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return root


def ids(report):
    return [r.id for r in report.requirements]


# ---- OZ-006: backslashes in config globs
def test_exclude_backslash_glob_normalised(tmp_path):  # OZ-006
    make(tmp_path, {"docs/spec.md": SPEC, "özel/a.py": "# REQ-1\n", "src/b.py": "# REQ-1\n"})
    (tmp_path / ".spectrace.json").write_text(json.dumps({"exclude": ["özel\\**"]}), encoding="utf-8")
    cfg, _w, _s = load_config(str(tmp_path))
    assert cfg.exclude == ["özel/**"]
    files = walker.walk(str(tmp_path), cfg)
    assert "src/b.py" in files and not any(f.startswith("özel/") for f in files)


def test_specs_tests_backslash_globs_normalised(tmp_path):  # OZ-006
    (tmp_path / ".spectrace.json").write_text(
        json.dumps({"specs": ["docs\\*.md"], "tests": ["t\\**"], "exclude": ["a\\b"]}), encoding="utf-8"
    )
    cfg, _w, _s = load_config(str(tmp_path))
    assert (cfg.specs, cfg.tests, cfg.exclude) == (["docs/*.md"], ["t/**"], ["a/b"])


# ---- OZ-001: case-insensitive spec/test globs
def test_uppercase_spec_names_are_specs(tmp_path):  # OZ-001
    make(tmp_path, {"docs/UP.MD": "- AAA-1 up\n", "SPEC.MD": "- BBB-1 root\n"})
    rep = scan_project(str(tmp_path), Config())
    assert ids(rep) == ["AAA-1", "BBB-1"]
    assert rep.spec_files == ["SPEC.MD", "docs/UP.MD"]


def test_uppercase_test_dir_counts_as_tests(tmp_path):  # OZ-001
    make(tmp_path, {"SPEC.md": "- REQ-1 a\n", "TESTS/X.PY": "# REQ-1\n"})
    rep = scan_project(str(tmp_path), Config())
    assert len(rep.requirements[0].test_refs) == 1


# ---- OZ-001 / utf-8-sig
def test_bom_spec_first_line_defined(tmp_path):  # OZ-001
    make(tmp_path, {"docs/spec.md": b"\xef\xbb\xbf" + SPEC.replace("\n", "\r\n").encode()})
    assert ids(scan_project(str(tmp_path), Config())) == ["REQ-1", "REQ-2"]


def test_bom_json_config_cli(tmp_path):  # OZ-001
    make(tmp_path, {"docs/spec.md": SPEC, ".spectrace.json": b'\xef\xbb\xbf{"prefixes": ["Q"]}'})
    r = run(["scan", "--format", "json", tmp_path])
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["summary"]["total"] == 2


def test_bom_toml_config_and_gitignore(tmp_path):  # OZ-001
    make(tmp_path, {
        "docs/spec.md": SPEC,
        "spectrace.toml": b'\xef\xbb\xbfexclude = ["skipme"]\n',
        ".gitignore": b"\xef\xbb\xbfignored.py\n",
        "ignored.py": "# REQ-1\n",
        "skipme/x.py": "# REQ-1\n",
        "keep.py": "# REQ-2\n",
    })
    try:
        import tomllib  # noqa: F401
    except ImportError:
        pytest.skip("TOML needs Python 3.11+")
    cfg, _w, _s = load_config(str(tmp_path))
    assert walker.walk(str(tmp_path), cfg) == [".gitignore", "docs/spec.md", "keep.py", "spectrace.toml"]


# ---- OZ-008: invalid UTF-8 names, every format, -o and stdout
@pytest.fixture
def badname(tmp_path):
    if sys.platform != "linux":
        pytest.skip("needs a filesystem that accepts arbitrary bytes in names")
    make(tmp_path, {"docs/spec.md": SPEC})
    (tmp_path / "src").mkdir()
    try:
        with open(os.fsencode(str(tmp_path)) + b"/src/bad\xff.py", "wb") as fh:
            fh.write(b"# REQ-1 REQ-9\n")
    except OSError:
        pytest.skip("filesystem rejects non-UTF-8 names")
    return tmp_path


@pytest.mark.parametrize("fmt", ["text", "json", "markdown", "html", "github"])
def test_non_utf8_name_all_formats_to_file(badname, fmt):  # OZ-008
    target = badname / ("o." + fmt)
    r = run(["scan", "--format", fmt, "-o", target, badname])
    assert r.returncode == 0, r.stderr
    assert b"Traceback" not in r.stderr
    body = target.read_bytes().decode("utf-8")  # always valid UTF-8
    if fmt == "json":
        assert any(i["file"] == "src/bad\\xff.py" for i in json.loads(body)["issues"])
    else:
        assert "bad\\xff.py" in body or fmt == "html" and "bad" in body


@pytest.mark.parametrize("fmt", ["text", "json", "markdown", "html", "github"])
def test_non_utf8_name_all_formats_to_stdout(badname, fmt):  # OZ-008
    r = run(["scan", "--format", fmt, badname])
    assert r.returncode == 0 and b"Traceback" not in r.stderr
    r.stdout.decode("utf-8")


def test_non_utf8_name_model_paths(badname):  # OZ-008
    rep = scan_project(str(badname), Config())
    assert [i.file for i in rep.issues if i.kind == "orphan"] == ["src/bad\\xff.py"]


def test_display_path_cases():  # OZ-008
    assert util.display_path("ok/ü.py") == "ok/ü.py"
    assert util.display_path("a\udcffb") == "a\\xffb"
    assert util.display_path("a\ud800b") == "a\\ud800b"


@pytest.mark.skipif(sys.platform == "win32", reason="cp1252 stdout check is for POSIX pipes")
def test_text_report_under_cp1252_stdout(tmp_path):  # OZ-008
    make(tmp_path, {"docs/spec.md": "- REQ-1 İstanbul \u2192 ğüş\n"})
    r = run(["scan", tmp_path], env={"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert r.returncode == 0, r.stderr
    assert b"Traceback" not in r.stderr and b"REQ-1" in r.stdout
    r = run(["scan", "--format", "markdown", tmp_path], env={"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert r.returncode == 0 and b"Traceback" not in r.stderr


# ---- control characters in the text report
def test_text_report_control_chars_replaced(tmp_path):  # OZ-008
    make(tmp_path, {"docs/spec.md": "- REQ-1 evil\x01title\x7fy\n"})
    make(tmp_path, {"src/a\nb.py": "# REQ-9\n"}) if sys.platform != "win32" else None
    rep = scan_project(str(tmp_path), Config()).to_dict()
    text = text_reporter.render(rep, unicode=True)
    assert "evil?title?y" in text
    for ch in ("\r", "\x01", "\x7f"):
        assert ch not in text
    if sys.platform != "win32":
        assert "a?b.py" in text
        assert not any(line.startswith("b.py") for line in text.split("\n"))


def test_clean_control_helper():  # OZ-008
    assert util.clean_control("a\r\nb\x00c\x1fd\x7fe\tf") == "a??b?c?d?e?f"


# ---- OZ-001: loops, symlinks, junctions
@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_symlink_dir_loop_terminates(tmp_path):  # OZ-001
    make(tmp_path, {"docs/spec.md": SPEC, "a/x.py": "# REQ-1\n"})
    try:
        os.symlink(str(tmp_path), str(tmp_path / "a" / "loop"), target_is_directory=True)
    except OSError:
        pytest.skip("cannot create symlinks")
    r = run(["scan", "--format", "json", tmp_path])
    assert r.returncode == 0
    data = json.loads(r.stdout)
    assert data["files_scanned"] == 2


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_loop_guard_even_when_links_are_followed(tmp_path, monkeypatch):  # OZ-001
    make(tmp_path, {"a/x.py": "# REQ-1\n"})
    try:
        os.symlink(str(tmp_path), str(tmp_path / "a" / "loop"), target_is_directory=True)
        os.symlink(str(tmp_path / "a"), str(tmp_path / "alias"), target_is_directory=True)
    except OSError:
        pytest.skip("cannot create symlinks")
    real_scandir = os.scandir

    class NoLink:  # pretend the entries are ordinary directories (e.g. a bind mount)
        def __init__(self, e):
            self._e = e
            self.name, self.path = e.name, e.path

        def is_symlink(self):
            return False

        def is_dir(self, follow_symlinks=True):
            return self._e.is_dir()

        def is_file(self, follow_symlinks=True):
            return self._e.is_file()

        def is_junction(self):
            return False

        def stat(self, follow_symlinks=True):
            return self._e.stat(follow_symlinks=False)

    monkeypatch.setattr(walker.os, "scandir", lambda p: [NoLink(e) for e in real_scandir(p)])
    files = walker.walk(str(tmp_path), Config())
    assert files == ["a/x.py"]  # visited once, via its first spelling


def test_junction_is_not_entered(tmp_path, monkeypatch):  # OZ-001
    make(tmp_path, {"docs/spec.md": SPEC, "real/x.py": "# REQ-1\n", "junc/y.py": "# REQ-2\n"})
    import stat as stat_mod

    real_stat = os.stat_result

    def fake_reparse(entry):
        return entry.name == "junc"

    monkeypatch.setattr(walker, "_is_reparse_point", fake_reparse)
    files = walker.walk(str(tmp_path), Config())
    assert "real/x.py" in files and "junc/y.py" not in files
    assert real_stat and stat_mod


def test_reparse_attribute_detection(monkeypatch):  # OZ-001
    import stat as stat_mod

    class FakeStat:
        st_file_attributes = getattr(stat_mod, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)

    class Entry:
        name = "j"

        def stat(self, follow_symlinks=True):
            return FakeStat()

    assert walker._is_reparse_point(Entry()) is True

    class Plain(Entry):
        def stat(self, follow_symlinks=True):
            return os.stat(".")

    assert walker._is_reparse_point(Plain()) is False

    class Broken(Entry):
        def stat(self, follow_symlinks=True):
            raise OSError("gone")

    assert walker._is_reparse_point(Broken()) is False


# ---- OZ-007: -o errors and retries
def test_output_to_missing_dir_exit2_no_temp_name(tmp_path):  # OZ-007
    make(tmp_path, {"docs/spec.md": SPEC})
    target = tmp_path / "no" / "such" / "out.txt"
    r = run(["scan", "-o", target, tmp_path])
    _o, err = out(r)
    assert r.returncode == 2
    assert err.startswith("spectrace: cannot write %s: " % target)
    assert ".tmp" not in err and ".spectrace-" not in err


def test_replace_retries_on_permission_error(tmp_path, monkeypatch):  # OZ-007
    calls = {"n": 0}
    real = os.replace

    def flaky(a, b):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError(13, "locked")
        return real(a, b)

    monkeypatch.setattr(util.os, "replace", flaky)
    monkeypatch.setattr(util, "REPLACE_DELAY", 0)
    target = tmp_path / "o.txt"
    util.atomic_write(str(target), "hi")
    assert calls["n"] == 3 and target.read_text() == "hi"
    assert [p.name for p in tmp_path.iterdir()] == ["o.txt"]


def test_replace_gives_up_with_clear_error(tmp_path, monkeypatch):  # OZ-007
    def locked(a, b):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(util.os, "replace", locked)
    monkeypatch.setattr(util, "REPLACE_DELAY", 0)
    with pytest.raises(util.OutputError) as exc:
        util.atomic_write(str(tmp_path / "o.txt"), "hi")
    assert str(exc.value) == "cannot write %s: Permission denied" % (tmp_path / "o.txt")
    assert list(tmp_path.iterdir()) == []


# ---- OZ-015: badge default location
def test_badge_without_output_goes_to_project_root(tmp_path):  # OZ-015
    proj = tmp_path / "proj"
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    make(proj, {"docs/spec.md": SPEC})
    r = run(["badge", proj], cwd=cwd)
    assert r.returncode == 0, r.stderr
    assert (proj / "spectrace-badge.svg").read_text(encoding="utf-8").startswith("<svg")
    assert list(cwd.iterdir()) == []


# ---- OZ-007: --quiet
def test_quiet_check_pass_prints_nothing(tmp_path):  # OZ-007
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", "src/a.py": "# REQ-1\n", "tests/test_a.py": "# REQ-1\n"})
    r = run(["check", "-q", tmp_path])
    assert (r.returncode, r.stdout, r.stderr) == (0, b"", b"")


def test_quiet_check_fail_still_exit_1_with_report(tmp_path):  # OZ-007
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n"})
    r = run(["check", "-q", tmp_path])
    o, e = out(r)
    assert r.returncode == 1 and "REQ-1" in o and "check FAILED" in e


def test_quiet_scan_prints_report_but_no_warnings(tmp_path):  # OZ-007
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n", ".spectrace.json": '{"bogus": 1}'})
    loud = run(["scan", tmp_path])
    quiet = run(["scan", "-q", tmp_path])
    assert b"unknown config key" in loud.stderr
    assert quiet.stderr == b"" and b"REQ-1" in quiet.stdout and quiet.returncode == 0


def test_quiet_silences_output_status(tmp_path):  # OZ-007
    make(tmp_path, {"docs/spec.md": "- REQ-1 a\n"})
    r = run(["scan", "-q", "-o", tmp_path / "r.txt", tmp_path])
    assert r.returncode == 0 and r.stderr == b"" and r.stdout == b""
    assert (tmp_path / "r.txt").exists()


# ---- OZ-017: init --agents DIR
def test_init_agents_existing_dir_is_path(tmp_path):  # OZ-017
    make(tmp_path, {"docs/spec.md": SPEC})
    r = run(["init", "--agents", tmp_path])
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "AGENTS.md").exists() and (tmp_path / "spectrace.toml").exists()
    r2 = run(["init", "--agents=%s" % tmp_path])
    assert r2.returncode == 0 and b"up to date" in r2.stdout


def test_init_agents_file_name_still_works(tmp_path):  # OZ-017
    make(tmp_path, {"docs/spec.md": SPEC})
    r = run(["init", "--agents", "CLAUDE.md", tmp_path])
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "CLAUDE.md").exists() and not (tmp_path / "AGENTS.md").exists()
