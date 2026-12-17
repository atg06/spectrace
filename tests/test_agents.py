# OZ-017: init --agents tests (snippet sync, marker handling, byte preservation, idempotence, atomic write)
import os
import re
import stat
import sys

import pytest

from spectrace import agents
from spectrace.agents import END, SNIPPET, START, AgentsFileError, apply_agents, merge_snippet
from spectrace.cli import _normalize, main

DOC = os.path.join(os.path.dirname(__file__), "..", "docs", "integrations", "AGENTS-snippet.md")


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


def test_snippet_constant_matches_docs_file():  # OZ-017
    with open(DOC, encoding="utf-8", newline="") as fh:
        text = fh.read().replace("\r\n", "\n")
    m = re.search(r"```markdown\n(.*?)\n```", text, re.S)
    assert m, "docs snippet has no ```markdown block"
    assert m.group(1).rstrip("\n") == SNIPPET.rstrip("\n")


def test_creates_missing_file(tmp_path):  # OZ-017
    p = str(tmp_path / "AGENTS.md")
    assert apply_agents(p) == "created"
    data = read(p).decode()
    assert data.startswith(START + "\n") and data.endswith(END + "\n")
    assert SNIPPET.rstrip("\n") in data


def test_appends_and_keeps_content_byte_for_byte(tmp_path):  # OZ-017
    p = str(tmp_path / "AGENTS.md")
    original = "# My rules\n\n- be nice\n\u00e7\u0131\u011f \t trailing  "
    with open(p, "wb") as fh:
        fh.write(original.encode())
    assert apply_agents(p) == "updated"
    data = read(p)
    assert data.startswith(original.encode() + b"\n\n" + START.encode())


def test_replaces_only_marked_block(tmp_path):  # OZ-017
    p = str(tmp_path / "AGENTS.md")
    before, after = b"top\r\n\r\n", b"\r\n\r\nbottom \xff raw bytes\n"
    with open(p, "wb") as fh:
        fh.write(before + START.encode() + b"\r\nOLD STUFF\r\n" + END.encode() + after)
    assert apply_agents(p) == "updated"
    data = read(p)
    assert data.startswith(before) and data.endswith(after)
    assert b"OLD STUFF" not in data
    middle = data[len(before) : len(data) - len(after)]
    assert middle.startswith(START.encode()) and middle.endswith(END.encode())
    assert b"\n" not in middle.replace(b"\r\n", b"")


def test_crlf_file_stays_crlf(tmp_path):  # OZ-017
    p = str(tmp_path / "CLAUDE.md")
    with open(p, "wb") as fh:
        fh.write(b"a\r\nb\r\n")
    apply_agents(p)
    data = read(p)
    assert b"\n" not in data.replace(b"\r\n", b"")


def test_idempotent(tmp_path):  # OZ-017
    p = str(tmp_path / "AGENTS.md")
    with open(p, "wb") as fh:
        fh.write(b"hello\n")
    assert apply_agents(p) == "updated"
    first = read(p)
    assert apply_agents(p) == "unchanged"
    assert read(p) == first


def test_empty_existing_file(tmp_path):  # OZ-017
    p = str(tmp_path / "AGENTS.md")
    open(p, "wb").close()
    assert apply_agents(p) == "updated"
    assert read(p).startswith(START.encode())


@pytest.mark.parametrize(
    "content",
    [
        START + "\nno end\n",
        END + "\nno start\n",
        END + "\n" + START + "\n",
        START + "\n" + END + "\n" + START + "\n" + END + "\n",
    ],
)
def test_bad_markers_rejected_and_file_untouched(tmp_path, content):  # OZ-017
    p = str(tmp_path / "AGENTS.md")
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)
    with pytest.raises(AgentsFileError):
        apply_agents(p)
    assert read(p) == content.encode()


def test_target_is_directory_or_missing_parent(tmp_path):  # OZ-017
    (tmp_path / "d").mkdir()
    with pytest.raises(AgentsFileError):
        apply_agents(str(tmp_path / "d"))
    with pytest.raises(AgentsFileError):
        apply_agents(str(tmp_path / "nope" / "AGENTS.md"))


def test_merge_snippet_is_pure():  # OZ-017
    assert merge_snippet(b"") == merge_snippet(b"")
    once = merge_snippet(b"x\n")
    assert merge_snippet(once) == once


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_keeps_file_mode(tmp_path):  # OZ-017
    p = str(tmp_path / "AGENTS.md")
    with open(p, "w") as fh:
        fh.write("x\n")
    os.chmod(p, 0o644)
    apply_agents(p)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o644


def test_atomic_write_uses_replace_and_cleans_up(tmp_path, monkeypatch):  # OZ-017
    p = str(tmp_path / "AGENTS.md")
    with open(p, "wb") as fh:
        fh.write(b"keep me\n")
    calls = []
    real = os.replace
    monkeypatch.setattr(agents.os, "replace", lambda a, b: (calls.append((a, b)), real(a, b))[1])
    apply_agents(p)
    assert len(calls) == 1 and calls[0][1] == os.path.realpath(p)

    def boom(a, b):
        raise OSError("disk full")

    with open(p, "wb") as fh:
        fh.write(b"keep me\n")
    before = read(p)
    monkeypatch.setattr(agents.os, "replace", boom)
    with pytest.raises(OSError):
        apply_agents(p)
    assert read(p) == before
    assert [f for f in os.listdir(str(tmp_path)) if f.endswith(".tmp")] == []


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_symlink_target_is_updated_in_place(tmp_path):  # OZ-017
    real = tmp_path / "real.md"
    real.write_bytes(b"x\n")
    link = tmp_path / "AGENTS.md"
    os.symlink(str(real), str(link))
    apply_agents(str(link))
    assert os.path.islink(str(link))
    assert START.encode() in real.read_bytes()


# --- CLI ---------------------------------------------------------------------------------------

def test_normalize_agents_forms():  # OZ-017
    assert _normalize(["init", "--agents"]) == ["init", "--agents=AGENTS.md"]
    assert _normalize(["init", "--agents", "CLAUDE.md"]) == ["init", "--agents=CLAUDE.md"]
    assert _normalize(["init", "proj", "--agents"]) == ["init", "--agents=AGENTS.md", "proj"]
    assert _normalize(["init", "--agents", "-q"]) == ["init", "--agents=AGENTS.md", "-q"]
    assert _normalize(["init", "--agents=X.md"]) == ["init", "--agents=X.md"]


def test_cli_init_agents_full_flow(project, capsys):  # OZ-017
    root = project({"docs/spec.md": "- REQ-1 a\n", "AGENTS.md": "# mine\n"})
    assert main(["init", root, "--agents"]) == 0
    out = capsys.readouterr().out
    assert "wrote" in out and "updated the spectrace block in AGENTS.md" in out
    assert os.path.exists(os.path.join(root, "spectrace.toml"))
    toml_before = read(os.path.join(root, "spectrace.toml"))
    agents_before = read(os.path.join(root, "AGENTS.md"))
    assert agents_before.startswith(b"# mine\n")

    assert main(["init", root, "--agents"]) == 0
    out = capsys.readouterr().out
    assert "already exists" in out and "AGENTS.md is already up to date" in out
    assert read(os.path.join(root, "AGENTS.md")) == agents_before
    assert read(os.path.join(root, "spectrace.toml")) == toml_before


def test_cli_init_agents_custom_file_created(project, capsys):  # OZ-017
    root = project({"docs/spec.md": "- REQ-1 a\n"})
    assert main(["init", root, "--agents", "CLAUDE.md"]) == 0
    assert "created CLAUDE.md with the spectrace block" in capsys.readouterr().out
    assert START.encode() in read(os.path.join(root, "CLAUDE.md"))
    assert not os.path.exists(os.path.join(root, "AGENTS.md"))


def test_cli_init_agents_quiet(project, capsys):  # OZ-017
    root = project({})
    assert main(["init", root, "--agents", "-q"]) == 0
    assert capsys.readouterr().out == ""
    assert os.path.exists(os.path.join(root, "AGENTS.md"))


def test_cli_init_agents_bad_markers_exit_2(project, capsys):  # OZ-017
    root = project({"AGENTS.md": START + "\n"})
    assert main(["init", root, "--agents"]) == 2
    assert "marker" in capsys.readouterr().err


def test_cli_init_agents_empty_name_exit_2(project, capsys):  # OZ-017
    root = project({})
    assert main(["init", root, "--agents="]) == 2
    assert "file name" in capsys.readouterr().err


def test_cli_init_without_agents_does_not_touch_agents_file(project):  # OZ-017
    root = project({})
    assert main(["init", root]) == 0
    assert not os.path.exists(os.path.join(root, "AGENTS.md"))
