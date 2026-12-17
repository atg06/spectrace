# OZ-001: walker and gitignore edge cases
# OZ-006: TOML loader fallbacks
# OZ-007: entry point and console edge cases
# OZ-014: atomic write cleanup
import builtins
import io
import os
import runpy
import sys

import pytest

from spectrace import config as cfgmod
from spectrace.cli import _emit, main, use_color
from spectrace.config import ConfigError, load_config
from spectrace.gitignore import GitIgnore, glob_match
from spectrace.model import Config
from spectrace.util import atomic_write
from spectrace.walker import read_text, walk


# ---- gitignore / glob ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "pattern,path,expected",
    [
        ("src/**/x.py", "src/x.py", True),
        ("src/**/x.py", "src/a/b/x.py", True),
        ("src/**", "src/a/b.py", True),
        ("a**b", "axxb", True),
        ("a**b", "a/b", False),
        ("*.py", "dir/x.py", False),
        ("**/*.py", "dir/sub/x.py", True),
        ("file?.txt", "file1.txt", True),
        ("file?.txt", "file/.txt", False),
        ("[ab].txt", "a.txt", True),
        ("[!ab].txt", "a.txt", False),
        ("[!ab].txt", "c.txt", True),
        ("[^ab].txt", "c.txt", True),
        ("[]a].txt", "].txt", True),
        ("[abc", "[abc", True),
        (r"src\*.py", "src/a.py", True),
    ],
)
def test_glob_match_cases(pattern, path, expected):  # OZ-001
    assert glob_match(pattern, path) is expected


def test_gitignore_negation_anchor_dir_only():  # OZ-001
    gi = GitIgnore(["# comment", "", "build/", "/top.txt", "*.log", "!keep.log"])
    assert gi.ignored("build", True) and not gi.ignored("build", False)
    assert gi.ignored("top.txt", False) and not gi.ignored("sub/top.txt", False)
    assert gi.ignored("a/b.log", False) and not gi.ignored("keep.log", False)


# ---- walker -------------------------------------------------------------------------------------

def test_walker_skips_symlinked_dirs_binary_and_large(project, tmp_path):  # OZ-001
    root = project({"a.txt": "x", "real/b.txt": "y", "bin.dat": b"ab\x00cd", ".gitignore": "ignored.txt\n", "ignored.txt": "z"})
    if sys.platform != "win32":
        os.symlink(os.path.join(root, "real"), os.path.join(root, "linkdir"))
        os.symlink(os.path.join(root, "a.txt"), os.path.join(root, "linkfile.txt"))
        os.symlink(os.path.join(root, "missing"), os.path.join(root, "dangling"))
    files = walk(root, Config())
    assert "a.txt" in files and "real/b.txt" in files and "ignored.txt" not in files
    assert not any(f.startswith("linkdir") for f in files)
    if sys.platform != "win32":
        assert "linkfile.txt" in files and "dangling" not in files
    assert read_text(root, "bin.dat") is None
    assert read_text(root, "a.txt") == "x"
    assert read_text(root, "nope.txt") is None
    big = os.path.join(root, "big.txt")
    with open(big, "wb") as fh:
        fh.truncate(2 * 1024 * 1024 + 1)
    assert read_text(root, "big.txt") is None


def test_walker_unreadable_dir_is_skipped(project, monkeypatch):  # OZ-001
    root = project({"a.txt": "x", "sub/b.txt": "y"})
    real = os.scandir

    def fake(path):
        if os.path.basename(str(path)) == "sub":
            raise PermissionError("denied")
        return real(path)

    monkeypatch.setattr(os, "scandir", fake)
    assert walk(root, Config()) == ["a.txt"]


# ---- config / TOML ------------------------------------------------------------------------------

def test_toml_without_parser_gives_clear_error(project, monkeypatch):  # OZ-006
    root = project({"spectrace.toml": 'specs = ["x.md"]\n'})
    monkeypatch.setattr(cfgmod, "_toml_loader", lambda: None)
    with pytest.raises(ConfigError) as exc:
        load_config(root, None)
    assert ".spectrace.json" in str(exc.value)


def test_toml_loader_prefers_tomllib_then_tomli(monkeypatch):  # OZ-006
    real_import = builtins.__import__

    def no_tomllib(name, *a, **k):
        if name == "tomllib":
            raise ImportError(name)
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_tomllib)
    monkeypatch.setitem(sys.modules, "tomli", type(sys)("tomli"))
    assert cfgmod._toml_loader() is sys.modules["tomli"]

    def none_at_all(name, *a, **k):
        if name in ("tomllib", "tomli"):
            raise ImportError(name)
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", none_at_all)
    assert cfgmod._toml_loader() is None


@pytest.mark.skipif(sys.version_info < (3, 11), reason="needs tomllib")
def test_invalid_toml_and_pyproject_sections(project):  # OZ-006
    root = project({"spectrace.toml": "this is = = not toml\n"})
    with pytest.raises(ConfigError):
        load_config(root, None)


@pytest.mark.skipif(sys.version_info < (3, 11), reason="needs tomllib")
def test_pyproject_variants(tmp_path):  # OZ-006
    d = tmp_path / "p1"
    d.mkdir()
    (d / "pyproject.toml").write_text("[tool.other]\nx = 1\n")
    cfg, _w, _src = load_config(str(d), None)
    assert cfg.specs == Config().specs
    (d / "pyproject.toml").write_text("[tool]\nspectrace = 5\n")
    with pytest.raises(ConfigError):
        load_config(str(d), str(d / "pyproject.toml"))
    (d / "pyproject.toml").write_text('[tool.spectrace]\nprefixes = ["ZZ"]\n')
    cfg, _w, _src = load_config(str(d), None)
    assert cfg.prefixes == ["ZZ"]
    with pytest.raises(ConfigError):
        load_config(str(d), str(tmp_path / "missing.toml"))
    (d / "empty.toml").write_text("")
    (d / "pyproject.toml").write_text("[project]\nname='x'\n")
    with pytest.raises(ConfigError):
        load_config(str(d), str(d / "pyproject.toml"))


# ---- util / entry point / console ---------------------------------------------------------------

def test_atomic_write_cleans_temp_on_failure(tmp_path, monkeypatch):  # OZ-014
    target = tmp_path / "out.txt"
    target.write_text("old")

    def boom(a, b):
        raise OSError("nope")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        atomic_write(str(target), "new")
    assert target.read_text() == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["out.txt"]


def test_python_m_entry_point(monkeypatch, capsys):  # OZ-007
    monkeypatch.setattr(sys, "argv", ["spectrace", "--version"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("spectrace", run_name="__main__")
    assert exc.value.code == 0
    assert "spectrace 2.0.0" in capsys.readouterr().out


@pytest.mark.skipif(os.name == "nt", reason="Windows console encoding / filename rules")
def test_emit_replaces_unencodable_characters(monkeypatch):  # OZ-008
    buf = io.TextIOWrapper(io.BytesIO(), encoding="ascii", errors="strict")
    monkeypatch.setattr(sys, "stdout", buf)
    _emit("caf\u00e9 \u2588\n")
    buf.flush()
    assert buf.buffer.getvalue() == b"caf? ?\n"


def test_use_color_survives_broken_isatty():  # OZ-008
    class Broken:
        def isatty(self):
            raise ValueError("closed")

    assert use_color(Broken(), False, environ={}) is False


def test_dash_dash_and_dash_args(project, capsys):  # OZ-007
    root = project({"docs/spec.md": "- REQ-1 a\n"})
    assert main(["scan", "-q", "--", root]) == 0
    assert "REQ-1" in capsys.readouterr().out


def test_show_and_help_errors(project, capsys):  # OZ-013
    root = project({"docs/spec.md": "- REQ-1 a\n"})
    assert main(["show", "REQ-1", root, "--format", "json"]) == 0
    assert '"id": "REQ-1"' in capsys.readouterr().out
    assert main(["-h"]) == 0
    assert main(["scan", "--bogus"]) == 2
    assert main(["scan", os.path.join(root, "nope")]) == 2
