# OZ-001: file discovery tests (gitignore subset, binary/large skip, symlinks, excludes)
import os

import pytest

from spectrace.gitignore import GitIgnore, glob_match
from spectrace.model import Config
from spectrace.walker import MAX_FILE_SIZE, read_text, walk


def paths(root, **cfg):
    return walk(root, Config(**cfg))


def test_default_excludes_skipped(project):
    root = project(
        {
            "a.py": "x",
            "node_modules/x.js": "x",
            ".git/config": "x",
            "src/__pycache__/m.pyc.txt": "x",
            "dist/o.txt": "x",
            "build/o.txt": "x",
            ".venv/l.py": "x",
            "venv/l.py": "x",
            ".tox/t.txt": "x",
            ".mypy_cache/m.txt": "x",
            ".pytest_cache/p.txt": "x",
            "target/t.txt": "x",
            ".next/n.txt": "x",
            "coverage/c.txt": "x",
            "pkg.egg-info/PKG-INFO": "x",
            "src/keep.py": "x",
        }
    )
    assert paths(root) == ["a.py", "src/keep.py"]


def test_paths_are_posix_and_sorted(project):
    root = project({"b/z.txt": "1", "a/y.txt": "1", "a.txt": "1"})
    assert paths(root) == ["a.txt", "a/y.txt", "b/z.txt"]


def test_config_exclude_globs(project):
    root = project({"a.py": "1", "gen/x.py": "1", "src/b.min.js": "1", "src/c.js": "1"})
    assert paths(root, exclude=["gen/", "*.min.js"]) == ["a.py", "src/c.js"]


def test_root_gitignore_applied(project):
    root = project({".gitignore": "*.log\nsecret/\n", "a.log": "1", "secret/k.txt": "1", "ok.txt": "1"})
    assert paths(root) == [".gitignore", "ok.txt"]


def test_binary_file_detected(project):
    root = project({"bin.dat": b"abc\x00def", "t.txt": "hello"})
    assert read_text(root, "bin.dat") is None
    assert read_text(root, "t.txt") == "hello"


def test_binary_only_sniffs_first_8k(project):
    root = project({"late.txt": b"a" * 9000 + b"\x00"})
    assert read_text(root, "late.txt") is not None


def test_large_file_skipped(project):
    root = project({"big.txt": b"a" * (MAX_FILE_SIZE + 1), "edge.txt": b"a" * MAX_FILE_SIZE})
    assert read_text(root, "big.txt") is None
    assert read_text(root, "edge.txt") is not None


def test_invalid_utf8_replaced(project):
    root = project({"l1.txt": b"caf\xe9 ok"})
    assert "ok" in read_text(root, "l1.txt")
    assert "\ufffd" in read_text(root, "l1.txt")


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlinks")
def test_symlinked_directory_not_followed(tmp_path, project):
    root = project({"real/f.txt": "1"})
    try:
        os.symlink(os.path.join(root, "real"), os.path.join(root, "link"), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symlink")
    assert paths(root) == ["real/f.txt"]


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlinks")
def test_symlink_loop_terminates(project):
    root = project({"d/f.txt": "1"})
    try:
        os.symlink(root, os.path.join(root, "d", "loop"), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symlink")
    assert paths(root) == ["d/f.txt"]


# ---- gitignore subset -------------------------------------------------

def ign(lines, path, is_dir=False, parents=True):
    return GitIgnore(lines).ignored(path, is_dir, check_parents=parents)


def test_gitignore_comments_and_blanks():
    assert not ign(["# comment", "", "   "], "a.txt")
    assert ign(["\\#file"], "#file")


def test_gitignore_star_and_question():
    assert ign(["*.pyc"], "a/b/c.pyc")
    assert ign(["a?.txt"], "ab.txt")
    assert not ign(["a?.txt"], "a/.txt")
    assert not ign(["*.pyc"], "a.py")


def test_gitignore_anchored():
    assert ign(["/todo.txt"], "todo.txt")
    assert not ign(["/todo.txt"], "sub/todo.txt")
    assert ign(["doc/frotz"], "doc/frotz")
    assert not ign(["doc/frotz"], "a/doc/frotz")


def test_gitignore_unanchored_any_depth():
    assert ign(["todo.txt"], "a/b/todo.txt")


def test_gitignore_dir_only():
    assert ign(["out/"], "out", is_dir=True)
    assert not ign(["out/"], "out", is_dir=False)
    assert ign(["out/"], "out/file.txt")  # via parent directory


def test_gitignore_negation():
    lines = ["*.log", "!keep.log"]
    assert ign(lines, "a.log")
    assert not ign(lines, "keep.log")
    assert not ign(lines, "sub/keep.log")


def test_gitignore_last_match_wins():
    assert ign(["!a.txt", "a.txt"], "a.txt")
    assert not ign(["a.txt", "!a.txt"], "a.txt")


def test_gitignore_double_star():
    assert ign(["**/foo"], "foo")
    assert ign(["**/foo"], "a/b/foo")
    assert ign(["abc/**"], "abc/x/y.txt")
    assert not ign(["abc/**"], "abcd/x.txt")
    assert ign(["a/**/b"], "a/b")
    assert ign(["a/**/b"], "a/x/y/b")
    assert not ign(["a/**/b"], "x/a/b")


def test_gitignore_negation_in_walk(project):
    root = project({".gitignore": "*.txt\n!keep.txt\n", "a.txt": "1", "keep.txt": "1"})
    assert paths(root) == [".gitignore", "keep.txt"]


def test_glob_match_double_star_zero_dirs():
    assert glob_match("**/test_*.*", "test_a.py")
    assert glob_match("**/test_*.*", "x/y/test_a.py")
    assert glob_match("docs/**/*.md", "docs/a.md")
    assert glob_match("docs/**/*.md", "docs/a/b/c.md")
    assert not glob_match("docs/**/*.md", "other/a.md")
    assert glob_match("tests/**", "tests/a/b.py")
    assert not glob_match("tests/**", "src/tests/a.py")
    assert glob_match("SPEC.md", "SPEC.md")
    assert not glob_match("SPEC.md", "sub/SPEC.md")
