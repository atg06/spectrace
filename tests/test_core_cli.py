# OZ-007: CLI tests (commands, options, exit codes, NO_COLOR)
# OZ-013: show command tests
# OZ-014: init command tests
# OZ-015: badge command tests
import io
import json
import os
from pathlib import Path
import sys
import types

import pytest

from spectrace.cli import _normalize, main, use_color

SPEC = "## REQ-1: One\n## REQ-2: Two\n"
GOOD = {
    "docs/spec.md": SPEC,
    "src/a.py": "# REQ-1 REQ-2\n",
    "tests/test_a.py": "# REQ-1 REQ-2\n",
}
BAD = {"docs/spec.md": SPEC, "src/a.py": "# REQ-1\n"}


def run(capsys, args):
    code = main(args)
    cap = capsys.readouterr()
    return code, cap.out, cap.err


def test_version(capsys):
    code, out, _ = run(capsys, ["--version"])
    assert code == 0 and out.strip() == "spectrace 2.0.0"


def test_help_exit_zero(capsys):
    code, out, _ = run(capsys, ["--help"])
    assert code == 0 and "scan" in out
    code, _, _ = run(capsys, ["check", "--help"])
    assert code == 0


def test_python_dash_m_works(project):
    import subprocess

    root = project(GOOD)
    p = subprocess.run([sys.executable, "-m", "spectrace", "--version"], capture_output=True, text=True)
    assert p.returncode == 0 and "2.0.0" in p.stdout


def test_default_command_is_scan_and_never_exit_1(project, capsys):
    root = project(BAD)
    code, out, _ = run(capsys, [root])
    assert code == 0 and "REQ-2" in out
    code, out, _ = run(capsys, ["scan", root])
    assert code == 0


def test_scan_json_valid(project, capsys):
    root = project(GOOD)
    code, out, _ = run(capsys, ["scan", "--format", "json", root])
    data = json.loads(out)
    assert code == 0 and data["schema"] == 1 and data["summary"]["done"] == 2


def test_options_before_command_and_path(project, capsys):
    root = project(GOOD)
    code, out, _ = run(capsys, ["--format", "json", "scan", root])
    assert code == 0 and json.loads(out)["tool"] == "spectrace"
    code, out, _ = run(capsys, ["--format=json", root])
    assert code == 0 and json.loads(out)["tool"] == "spectrace"


def test_normalize():
    assert _normalize([]) == ["scan"]
    assert _normalize(["."]) == ["scan", "."]
    assert _normalize(["--format", "json", "check", "x"]) == ["check", "--format", "json", "x"]
    assert _normalize(["show", "REQ-1", "--format", "json", "p"]) == ["show", "--format", "json", "REQ-1", "p"]


def test_output_file(project, capsys, tmp_path):
    root = project(GOOD)
    out_file = str(tmp_path / "out" / "r.json") if False else str(tmp_path / "r.json")
    code, out, err = run(capsys, ["scan", "--format", "json", "-o", out_file, root])
    assert code == 0 and out == ""
    assert json.load(open(out_file, encoding="utf-8"))["summary"]["total"] == 2
    leftovers = [f for f in os.listdir(str(tmp_path)) if f.endswith(".tmp")]
    assert leftovers == []


def test_check_exit_codes(project, capsys):
    good = project(GOOD)
    code, _, err = run(capsys, ["check", good])
    assert code == 0 and "passed" in err


def test_check_fails_exit_1(project, capsys):
    root = project(BAD)
    code, out, err = run(capsys, ["check", root])
    assert code == 1 and "untested" in err and "REQ-2" in out


def test_check_quiet_pass_silent(project, capsys):
    root = project(GOOD)
    code, out, err = run(capsys, ["check", "-q", root])
    assert (code, out, err) == (0, "", "")


def test_check_fail_on_override(project, capsys):
    root = project(BAD)
    assert run(capsys, ["check", "--fail-on", "orphan,duplicate", root])[0] == 0
    assert run(capsys, ["check", "--fail-on", "", root])[0] == 0
    assert run(capsys, ["check", "--fail-on", "untested", root])[0] == 1


def test_check_fail_on_warning_kind(project, capsys):
    root = project({"docs/spec.md": "- [x] REQ-1 a\n", "src/a.py": "# REQ-1\n"})
    assert run(capsys, ["check", "--fail-on", "unimplemented", root])[0] == 0
    assert run(capsys, ["check", "--fail-on", "claimed_untested", root])[0] == 1


def test_check_thresholds(project, capsys):
    root = project(
        {"docs/spec.md": SPEC, "src/a.py": "# REQ-1 REQ-2\n", "tests/test_a.py": "# REQ-1\n"}
    )
    base = ["check", "--fail-on", ""]
    assert run(capsys, base + ["--min-tested", "50", root])[0] == 0
    code, _, err = run(capsys, base + ["--min-tested", "50.1", root])
    assert code == 1 and "min_tested" in err
    assert run(capsys, base + ["--min-implemented", "100", root])[0] == 0


def test_check_threshold_from_config(project, capsys):
    root = project({**BAD, "spectrace.toml": 'fail_on = []\nmin_implemented = 50\n'})
    assert run(capsys, ["check", root])[0] == 0
    root1 = project({"spectrace.toml": 'fail_on = []\nmin_implemented = 51\n'})
    assert run(capsys, ["check", root1])[0] == 1
    root2 = project({"spectrace.toml": 'fail_on = []\nmin_tested = 100\n'})
    assert run(capsys, ["check", root2])[0] == 1


@pytest.mark.parametrize(
    "extra",
    [["--min-tested", "abc"], ["--min-tested", "101"], ["--min-implemented", "-5"], ["--fail-on", "nonsense"]],
)
def test_check_bad_values_exit_2(project, capsys, extra):
    root = project(GOOD)
    assert run(capsys, ["check"] + extra + [root])[0] == 2


def test_usage_errors_exit_2(project, capsys, tmp_path):
    root = project(GOOD)
    assert run(capsys, ["scan", "--format", "pdf", root])[0] == 2
    assert run(capsys, ["scan", "--nope", root])[0] == 2
    assert run(capsys, ["scan", str(tmp_path / "missing")])[0] == 2
    assert run(capsys, ["show"])[0] == 2


def test_config_error_exit_2(project, capsys):
    root = project({**GOOD, "spectrace.toml": 'specs = "docs"\n'})
    code, _, err = run(capsys, ["scan", root])
    assert code == 2 and "specs" in err
    assert run(capsys, ["check", root])[0] == 2


def test_config_flag_and_unknown_key_warning(project, capsys):
    root = project({**GOOD, "my.json": '{"zzz": 1}'})
    code, _, err = run(capsys, ["scan", "--config", root + "/my.json", root])
    assert code == 0 and "unknown config key 'zzz'" in err
    code, _, err = run(capsys, ["scan", "-q", "--config", root + "/my.json", root])
    assert "unknown" not in err
    assert run(capsys, ["scan", "--config", root + "/none.json", root])[0] == 2


def test_other_formats_route_to_reporters(project, capsys, monkeypatch):
    root = project(GOOD)
    for name in ("markdown", "html"):
        fake = types.ModuleType("spectrace.reporters." + name)
        fake.render = lambda report, color=False, _n=name: "FAKE-%s %d" % (_n, report["summary"]["total"])
        monkeypatch.setitem(sys.modules, "spectrace.reporters." + name, fake)
        code, out, _ = run(capsys, ["scan", "--format", name, root])
        assert code == 0 and out == "FAKE-%s 2\n" % name


def test_github_format_cli(project, capsys):
    root = project(BAD)
    code, out, _ = run(capsys, ["scan", "--format", "github", root])
    assert code == 0 and out.startswith("::error file=docs/spec.md,line=2,title=spectrace::")


# ---- show (OZ-013) -----------------------------------------------------

def test_show_known(project, capsys):
    root = project(GOOD)
    code, out, _ = run(capsys, ["show", "REQ-1", root])
    assert code == 0
    assert "REQ-1" in out and "One" in out and "docs/spec.md:1" in out
    assert "src/a.py:1" in out and "tests/test_a.py:1" in out and "done" in out


def test_show_case_insensitive_and_json(project, capsys):
    root = project(GOOD)
    code, out, _ = run(capsys, ["show", "req-2", "--format", "json", root])
    assert code == 0 and json.loads(out)["id"] == "REQ-2"


def test_show_unknown_id_exit_2(project, capsys):
    root = project(GOOD)
    code, out, err = run(capsys, ["show", "REQ-99", root])
    assert code == 2 and "REQ-99" in err and out == ""


# ---- init (OZ-014) -----------------------------------------------------

def test_init_writes_and_is_idempotent(project, capsys):
    root = project(GOOD)
    code, out, _ = run(capsys, ["init", root])
    target = os.path.join(root, "spectrace.toml")
    assert code == 0 and os.path.isfile(target)
    content = open(target, encoding="utf-8").read()
    assert "docs/spec.md" in content and '"REQ"' in content
    with open(target, "w", encoding="utf-8") as fh:
        fh.write("min_tested = 5\n")
    code, out, _ = run(capsys, ["init", root])
    assert code == 0 and "already exists" in out
    assert open(target, encoding="utf-8").read() == "min_tested = 5\n"
    code, _, _ = run(capsys, ["init", "--force", root])
    assert code == 0 and "min_tested = 0" in open(target, encoding="utf-8").read()
    assert not [f for f in os.listdir(root) if f.endswith(".tmp")]


def test_init_output_is_valid_config(project, capsys):
    root = project(GOOD)
    run(capsys, ["init", root])
    from spectrace.config import load_config

    cfg, warnings, src = load_config(root)
    assert src.endswith("spectrace.toml") and warnings == []


def test_init_without_specs(project, capsys):
    root = project({"a.txt": "x"})
    assert run(capsys, ["init", root])[0] == 0
    assert "none yet" in open(os.path.join(root, "spectrace.toml"), encoding="utf-8").read()


# ---- badge (OZ-015) ----------------------------------------------------

@pytest.fixture
def fake_badge(monkeypatch):
    fake = types.ModuleType("spectrace.reporters.badge")
    fake.render = lambda report, color=False: "<svg>%s</svg>" % report["summary"]["tested_pct"]
    monkeypatch.setitem(sys.modules, "spectrace.reporters.badge", fake)


def test_badge_default_output_and_atomic(project, capsys, fake_badge, tmp_path, monkeypatch):
    root = project(GOOD)
    work = tmp_path / "cwd"
    work.mkdir()
    monkeypatch.chdir(work)
    code, out, _ = run(capsys, ["badge", root])
    assert code == 0
    # OZ-015: the default badge file lands in the project root (PATH), not the current directory
    assert (Path(root) / "spectrace-badge.svg").read_text(encoding="utf-8") == "<svg>100.0</svg>"
    assert list(work.iterdir()) == []


def test_badge_custom_output(project, capsys, fake_badge, tmp_path):
    root = project(BAD)
    dest = tmp_path / "b.svg"
    assert run(capsys, ["badge", "-o", str(dest), root])[0] == 0
    assert dest.read_text(encoding="utf-8") == "<svg>0.0</svg>"


def test_badge_uses_os_replace(project, capsys, fake_badge, tmp_path, monkeypatch):
    calls = []
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: (calls.append((a, b)), real(a, b))[1])
    root = project(GOOD)
    run(capsys, ["badge", "-o", str(tmp_path / "x.svg"), root])
    assert len(calls) == 1 and calls[0][0] != calls[0][1]


def test_badge_missing_reporter_exit_2(project, capsys, monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "spectrace.reporters.badge":
            raise ImportError("gone")
        return real_import(name, *a, **k)

    monkeypatch.delitem(sys.modules, "spectrace.reporters.badge", raising=False)
    import importlib

    monkeypatch.setattr(importlib, "import_module", lambda n, *a: (_ for _ in ()).throw(ImportError("gone")))
    root = project(GOOD)
    assert run(capsys, ["badge", "-o", os.path.join(root, "b.svg"), root])[0] == 2


# ---- color -------------------------------------------------------------

class FakeTTY(io.StringIO):
    def isatty(self):
        return True


def test_use_color_rules():
    assert use_color(FakeTTY(), False, {}) is True
    assert use_color(FakeTTY(), True, {}) is False
    assert use_color(FakeTTY(), False, {"NO_COLOR": "1"}) is False
    assert use_color(FakeTTY(), False, {"NO_COLOR": ""}) is True
    assert use_color(FakeTTY(), False, {"TERM": "dumb"}) is False
    assert use_color(io.StringIO(), False, {}) is False


def test_no_color_env_and_flag_in_cli(project, capsys, monkeypatch):
    root = project(GOOD)
    monkeypatch.setattr(sys, "stdout", FakeTTY())
    monkeypatch.setenv("NO_COLOR", "1")
    assert main(["scan", root]) == 0
    assert "\x1b[" not in sys.stdout.getvalue()
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setattr(sys, "stdout", FakeTTY())
    monkeypatch.setenv("TERM", "xterm")
    main(["scan", root])
    assert "\x1b[" in sys.stdout.getvalue()
    monkeypatch.setattr(sys, "stdout", FakeTTY())
    main(["scan", "--no-color", root])
    assert "\x1b[" not in sys.stdout.getvalue()


def test_cp1252_console_gets_ascii(project, monkeypatch):
    root = project({"docs/spec.md": "## REQ-1: Caf\u00e9 \u2713 feature\n"})
    buf = io.BytesIO()
    stream = io.TextIOWrapper(buf, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", stream)
    assert main(["scan", root]) == 0
    stream.flush()
    text = buf.getvalue().decode("cp1252")
    assert "REQ-1" in text and "[" in text and "\u2588" not in text
