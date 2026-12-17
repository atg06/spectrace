# OZ-002: spec parsing tests
# OZ-003: deprecated and checkbox state tests
import pytest

from spectrace.model import Config
from spectrace.specparse import is_spec_file, parse_line, parse_spec


def one(line):
    return parse_line(line)


@pytest.mark.parametrize(
    "line,title",
    [
        ("## REQ-1: Login works", "Login works"),
        ("### [REQ-1] Login works", "Login works"),
        ("# REQ-1 - Login works", "Login works"),
        ("- REQ-1 Login works", "Login works"),
        ("* **FR-001**: System MUST log in", "System MUST log in"),
        ("* **FR-001:** System MUST log in", "System MUST log in"),
        ("1. REQ-1 \u2014 Login works", "Login works"),
        ("2) REQ-1. Login works", "Login works"),
        ("- `REQ-1`: Login works", "Login works"),
        ("- __REQ-1__ Login works", "Login works"),
        ("- [REQ-1] Login works", "Login works"),
        ("| REQ-1 | Login works | notes |", "Login works"),
        ("|REQ-1|Login works|", "Login works"),
        ("| **REQ-1** | Login *works* | x |", "Login works"),
        ("- REQ-1 [docs](http://x.y/z) rule", "docs rule"),
    ],
)
def test_definition_forms(line, title):
    info = one(line)
    assert info is not None
    assert info["id"] in ("REQ-1", "FR-001")
    assert info["title"] == title


@pytest.mark.parametrize(
    "line",
    [
        "Some text mentioning REQ-1 in a sentence",
        "- Item that mentions REQ-1 later",
        "| Name | REQ-1 |",
        "REQ-1: not in a list",
        "- req-1 lowercase",
        "- REQ-1abc Title",
        "- XREQ_1 Title",
        "## No id here",
        "| ID | Title |",
        "|----|-------|",
    ],
)
def test_non_definitions(line):
    assert one(line) is None


def test_id_boundaries():
    assert one("- A-1 title")["id"] == "A-1"
    assert one("- ABCDEFGHIJKL-123456 t")["id"] == "ABCDEFGHIJKL-123456"
    assert one("- ABCDEFGHIJKLM-1 t") is None
    assert one("- REQ-1234567 t") is None


def test_title_truncated_to_120():
    info = one("- REQ-1 " + "x" * 300)
    assert len(info["title"]) == 120


def test_table_title_from_second_cell_only():
    assert one("| REQ-1 | A | B |")["title"] == "A"
    assert one("| REQ-1 |")["title"] == ""


def test_checkbox_state():
    assert one("- [x] REQ-1 t")["checked"] is True
    assert one("- [X] REQ-1 t")["checked"] is True
    assert one("- [ ] REQ-1 t")["checked"] is False
    assert one("- REQ-1 t")["checked"] is None
    assert one("## REQ-1 t")["checked"] is None


@pytest.mark.parametrize(
    "line",
    [
        "- ~~REQ-1~~ old",
        "- REQ-1 old thing (deprecated)",
        "- REQ-1 Dropped for v2 (Dropped)",
        "## REQ-1: Feature [Removed]",
        "| REQ-1 | thing | status: WONTFIX |",
        "- [x] REQ-1 thing @REMOVED",
        "- REQ-1 thing [deprecated]",
        "- REQ-1 thing (wontfix)",
        "- REQ-1 thing Status:deprecated",
        "- **~~REQ-1~~** old",
    ],
)
def test_deprecated_markers(line):
    assert one(line)["deprecated"] is True


@pytest.mark.parametrize(
    "line",
    [
        "- REQ-1 undeprecated thing",
        "- REQ-1 Normal",
        "- REQ-1 removedx (removedx)",
        "- REQ-1 predropped [predropped]",
        "## REQ-1: Deprecated flags",
        "- REQ-1 Dropped for v2",
        "## REQ-1: Removed feature",
        "| REQ-1 | thing | WONTFIX |",
        "- [x] REQ-1 was REMOVED",
        "- REQ-1 mail@deprecated.com",
        "- REQ-1 status of removed items",
        "- REQ-1 ~~strike~~ text",
    ],
)
def test_not_deprecated_bare_words(line):
    assert one(line)["deprecated"] is False


def test_parse_spec_lines_and_ignores_fences_and_prose():
    text = (
        "# Title\n"
        "Intro mentioning REQ-9.\n"
        "## REQ-1: First\n"
        "```\n"
        "## REQ-2: In a fence\n"
        "```\n"
        "- REQ-3 Third\r\n"
        "~~~\n"
        "- REQ-4 fenced tilde\n"
        "~~~\n"
        "| REQ-5 | Fifth |\n"
    )
    defs = parse_spec("docs/s.md", text)
    assert [(d.id, d.line) for d in defs] == [("REQ-1", 3), ("REQ-3", 7), ("REQ-5", 11)]
    assert defs[1].title == "Third"
    assert defs[0].file == "docs/s.md"


def test_is_spec_file_defaults():
    c = Config()
    for p in ["SPEC.md", "SPECS.md", "REQUIREMENTS.md", "docs/a.md", "docs/x/y/z.md", "specs/a.md",
              "spec/a.md", "requirements/a.md", ".kiro/specs/f/requirements.md"]:
        assert is_spec_file(p, c), p
    for p in ["README.md", "docs/README.md", "docs/CHANGELOG.md", "specs/CONTRIBUTING.md", "src/a.md",
              "docs/a.txt", "sub/SPEC.md", "docs/readme.md"]:
        assert not is_spec_file(p, c), p


def test_is_spec_file_custom_globs():
    c = Config(specs=["rfc/*.md"])
    assert is_spec_file("rfc/a.md", c)
    assert not is_spec_file("docs/a.md", c)
