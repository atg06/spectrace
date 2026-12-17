# spectrace

Did your AI agent actually build — and test — everything in the spec?

[![CI](https://github.com/atg06/spectrace/actions/workflows/ci.yml/badge.svg)](https://github.com/atg06/spectrace/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/spectrace)](https://pypi.org/project/spectrace/)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python](https://img.shields.io/pypi/pyversions/spectrace)](https://pypi.org/project/spectrace/)

## 10-second demo

```console
$ spectrace
spectrace 1.0.0 - ~/shop
Specs: docs/spec.md | 3 files scanned

Summary
  Requirements  5 (4 active, 1 deprecated)
  Status        2 done  1 untested  1 unimplemented
  Implemented   [███████████████░░░░░]  75.0%
  Tested        [██████████░░░░░░░░░░]  50.0%
  Issues        3 errors, 1 warning

Requirements
  ID       STATUS         CODE  TEST  TITLE
  REQ-001  done              1     1  User can log in with email
  REQ-002  done              1     1  Passwords are hashed with bcrypt
  REQ-003  untested          1     0  Retry on timeout
  REQ-004  unimplemented     0     0  Export orders to CSV
  REQ-005  deprecated        0     0  Legacy XML export

Issues
  unimplemented (1)
    docs/spec.md:9  REQ-004 (Export orders to CSV) has no code implementing it
  untested (1)
    docs/spec.md:7  REQ-003 (Retry on timeout) has code but no tests
  orphan (1)
    src/app.py:13  REQ-042 is referenced in code but not defined in any spec
  claimed_untested (1)
    docs/spec.md:9  REQ-004 (Export orders to CSV) is checked [x] but its status is unimplemented

$ echo $?
0
```

The demo is the real output of a small sample project; only its root path is shown as `~/shop`.

`spectrace` (the same as `spectrace scan`) only reports, so it exits `0`. Run `spectrace check` in CI to turn these
issues into a failing build: it prints the same report and exits `1`.

## Why

Spec-driven development works only if every requirement is implemented and verified. AI coding agents can silently skip a
spec item, or write the code and leave it without a test. Nobody notices until a reviewer does, or a customer does.

spectrace links requirement IDs in your spec to the code and tests that mention them. It reports what is unimplemented,
untested, orphaned or duplicated, and `spectrace check` fails the build when a gate is crossed. The check runs in your
terminal, in pre-commit, and in GitHub Actions.

## Install

```bash
pip install spectrace
```

```bash
pipx install spectrace
```

From source:

```bash
git clone https://github.com/atg06/spectrace.git
cd spectrace
pip install .
```

spectrace has no runtime dependencies and needs Python 3.9 or newer. On Python 3.9 and 3.10, a TOML parser such as `tomli`
is needed for `spectrace.toml`; `.spectrace.json` works without it.

## Quick start

1. Give each requirement an ID in your spec file, for example `docs/spec.md`:

   ```markdown
   ## REQ-001: User can log in with email

   ## REQ-002: Passwords are hashed with bcrypt
   ```

2. Mention the ID in the code and in the tests:

   ```python
   # REQ-001
   def login(email, password): ...
   ```

   ```python
   # tests/test_login.py
   # REQ-001
   def test_login_with_email(): ...
   ```

3. Run it:

   ```bash
   spectrace
   ```

   `spectrace` with no command is the same as `spectrace scan`. To fail the run when a gate is crossed, use
   `spectrace check`.

## Spec formats

spectrace recognises an ID as the first token in a heading, a list item, a checkbox item or the first cell of a table row.
Any of these forms works:

```markdown
## REQ-001: Heading style

- REQ-002 List item style
- [x] REQ-003 Checkbox style (a ticked box is cross-checked against the real status)

| ID      | Title              |
|---------|--------------------|
| REQ-004 | Table style        |
```

To retire a requirement, strike the ID through (`~~REQ-005~~`) or add an explicit marker to the definition line:
`[deprecated]`, `(dropped)`, `status: removed` or `@wontfix`. The words `deprecated`, `dropped`, `removed` and `wontfix`
work in any letter case. A bare word in a title, such as "Deprecated flags", is not a marker. Retired requirements raise
no issues, but a code reference to them is reported as a warning.

Other formats work with the default spec globs:

- **GitHub Spec Kit** writes requirements such as `FR-001` in `specs/**/*.md`.
- **Kiro** keeps specs in `.kiro/specs/**/*.md`.

Any ID with a known prefix is accepted. A prefix is known when a spec defines an ID with it, or when it is listed in the
`prefixes` setting.

IDs are exact tokens: `REQ-0001` and `REQ-1` are two different requirements, and a reference to one does not count for
the other.

## Commands

| Command | What it does |
|---------|--------------|
| `spectrace [scan] [PATH]` | Scan the project and print the report. Never exits with 1. |
| `spectrace check [PATH]` | Scan and exit 1 when a gate fails. Adds `--fail-on`, `--min-tested`, `--min-implemented`. |
| `spectrace show ID [PATH]` | Print the definition, status and every code, test and doc reference for one ID. |
| `spectrace init [PATH]` | Write a commented `spectrace.toml`. Leaves an existing file alone unless `--force` is given. |
| `spectrace init --agents [FILE]` | Also add the agent snippet to `FILE` (default `AGENTS.md`). If the value is an existing directory, it is used as the project path and `AGENTS.md` is written there. See below. |
| `spectrace badge [PATH]` | Write an SVG badge. Without `-o` it writes `spectrace-badge.svg` into `PATH` (the project root), not the current directory. |
| `spectrace --version` | Print the version. |

Options: each command takes `--config FILE`, `--format {text,json,markdown,html,github}`, `-o/--output FILE`, `--no-color`
(`NO_COLOR` is also honoured) and `-q/--quiet`. `check` also takes `--fail-on LIST`, `--min-tested N` and
`--min-implemented N`. `init` takes `--force`. `python -m spectrace` works too.

`-q/--quiet` silences warnings and status lines on stderr. `check` prints nothing when it passes. `scan` still prints its
report.

Exit codes: `0` OK, `1` check gate failed, `2` usage or configuration error. A `-o` target that cannot be written also
exits `2`, with a message such as `cannot write <target>: <reason>`.

## Output formats

| Format | Use it for |
|--------|------------|
| `text` | Terminal output. Colours appear only on a TTY. |
| `json` | Machine-readable report with a stable schema (`"schema": 1`). |
| `markdown` | PR comments and `$GITHUB_STEP_SUMMARY`. |
| `html` | A single self-contained file you can open in a browser, with filtering and search. |
| `github` | Workflow annotations (`::error` and `::warning` lines) on the matching spec and code lines. |

```bash
spectrace scan --format html -o spectrace-report.html
spectrace scan --format json -o report.json
```

## Configuration

spectrace looks for configuration in this order: `--config FILE`, `spectrace.toml`, `.spectrace.json`, then
`[tool.spectrace]` in `pyproject.toml`. Create a starter file with `spectrace init`.

```toml
# spectrace.toml
specs = ["docs/**/*.md", "requirements/**/*.md"]
tests = ["tests/**", "**/test_*.py"]
exclude = ["vendor/**"]
prefixes = ["REQ", "FR"]
require = ["code", "test"]
fail_on = ["unimplemented", "untested", "orphan", "duplicate"]
min_tested = 80
min_implemented = 90
```

| Key | Type | Default | Meaning |
|-----|------|---------|---------|
| `specs` | list of globs | `SPEC.md`, `SPECS.md`, `REQUIREMENTS.md`, `docs/**/*.md`, `specs/**/*.md`, `spec/**/*.md`, `requirements/**/*.md`, `.kiro/specs/**/*.md` | Files that define requirements. |
| `tests` | list of globs | `tests/**`, `test/**`, `**/__tests__/**`, `**/test_*.*`, `**/*_test.*`, `**/*.test.*`, `**/*.spec.*`, `**/src/test/**`, `spec/**/*_spec.rb` | Files whose references count as tests. |
| `exclude` | list of globs | none | Paths to skip, on top of the built-in excludes and `.gitignore`. |
| `prefixes` | list | none | Extra ID prefixes to recognise. |
| `require` | list | `["code", "test"]` | Which kinds of reference a requirement needs to count as done. |
| `fail_on` | list | `["unimplemented", "untested", "orphan", "duplicate"]` | Issue kinds that make `check` exit 1. |
| `min_tested` | number 0–100 | `0` | Minimum tested percentage for `check`. |
| `min_implemented` | number | `0` | Minimum implemented percentage for `check`. |

Unknown keys produce a warning on stderr. A value of the wrong type exits with code 2.

Globs in `specs`, `tests` and `exclude` always use `/`. A `\` is converted to `/` when the config loads, so Windows-style
paths work. Spec and test glob matching ignores case (`SPEC.MD` is a spec file). `.gitignore` keeps its own escape rules.

## CI

### GitHub Action

```yaml
# .github/workflows/spectrace.yml
name: spectrace
on: [push, pull_request]

permissions:
  contents: read

jobs:
  traceability:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: atg06/spectrace@v1
        with:
          path: "."
          python-version: "3.12"
          args: "--min-tested 80"
```

The action installs spectrace, runs `spectrace check` with the GitHub annotation format, and appends the markdown report
to the job summary. The summary is written even when the check fails.

### pre-commit

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/atg06/spectrace
    rev: v1.0.0
    hooks:
      - id: spectrace
```

### GitLab CI

```yaml
# .gitlab-ci.yml
spectrace:
  image: python:3.12
  script:
    - pip install spectrace
    - spectrace check . --format text
```

## Use with AI agents

spectrace is built for agent workflows: the agent tags its work with requirement IDs and runs `spectrace check` before it
says the task is done.

- Claude Code skill: [docs/integrations/claude-code/SKILL.md](docs/integrations/claude-code/SKILL.md)
- AGENTS.md / CLAUDE.md snippet: [docs/integrations/AGENTS-snippet.md](docs/integrations/AGENTS-snippet.md)

One command installs the snippet:

```bash
spectrace init --agents            # writes AGENTS.md
spectrace init --agents CLAUDE.md  # or any other file
```

It also writes `spectrace.toml` when there is none. The snippet goes between `<!-- spectrace:start -->` and
`<!-- spectrace:end -->` markers. If the file does not exist it is created. If it exists, only the marked block is added
or replaced and every other byte stays as it was, including CRLF line endings. Running the command again changes
nothing and prints `AGENTS.md is already up to date`. The write is atomic.

## How it works

A **requirement** is an ID defined in a spec file. A **reference** is an occurrence of the same ID in another file. A
reference in a test file counts as a test. A reference in a documentation file (`.md`, `.rst`, `.txt`, `.adoc`) counts as
a doc reference. Any other reference counts as code.

Each requirement gets one status:

| Status | Meaning |
|--------|---------|
| `done` | Has code and a test. |
| `untested` | Has code but no test. |
| `unimplemented` | Has no code. |
| `deprecated` | Retired with a strikethrough or a keyword. Not counted. |

Issues found by the analysis:

| Kind | Severity | Meaning |
|------|----------|---------|
| `unimplemented` | error | A requirement with no code reference. |
| `untested` | error | A requirement with code but no test reference. |
| `orphan` | error | A code or test reference to an ID that no spec defines. |
| `duplicate` | error | The same ID is defined more than once. |
| `claimed_untested` | warning | Ticked `[x]` in the spec, but not `done`. |
| `deprecated_referenced` | warning | A retired requirement still has code references. |

Coverage is the share of active requirements with a code reference (`implemented_pct`) and with a test reference
(`tested_pct`).

## File handling

- Text and config files are read as UTF-8. A leading UTF-8 byte order mark (BOM) is skipped, so a definition on the first
  line is still found.
- The directory walk never visits the same real directory twice. It does not enter symlinks, Windows junctions or other
  reparse points.
- A path that is not valid UTF-8 is shown with backslash escapes, for example `bad\xff.py`. Every report format and every
  `-o` file is written as UTF-8.
- Text and markdown reports replace control characters (`\r`, `\n` and other C0 characters) in titles and paths with `?`.
  A file name cannot forge a CI annotation line, such as a fake `::error::` line.
- HTML and markdown reports show only the project folder name, never the absolute path, so they are safe to share. The
  JSON report keeps the full path in `root`.
- Markdown table cells escape `|` as `\|`. Paths are shown as they are, without URL-encoding.

## Comparison

Requirements-management tools such as [Doorstop](https://github.com/doorstop-dev/doorstop),
[StrictDoc](https://github.com/strictdoc-project/strictdoc) and
[OpenFastTrace](https://github.com/itsallcode/openfasttrace) cover formal traceability with their own document formats
and workflows. spectrace takes a narrower path. It reads the Markdown you already keep, needs no configuration to start,
and has no dependencies. Its one job is to answer whether each requirement is built and tested, and to fail CI when it is
not. If you need a full requirements database, use one of those tools. If you want a quick, strict check on an
AI-written project, spectrace is for you.

## This repo traces itself

This repository is its own first user. [docs/spec.md](docs/spec.md) defines every feature as an `OZ-###` ID, and the code and
tests carry the same IDs. The CI workflow runs `spectrace check .` on every push. This is the real output of the scan:

```console
$ python -m spectrace scan . --no-color
spectrace 1.0.0 - ~/spectrace
Specs: docs/spec.md | 50 files scanned

Summary
  Requirements  17 (17 active, 0 deprecated)
  Status        17 done  0 untested  0 unimplemented
  Implemented   [████████████████████] 100.0%
  Tested        [████████████████████] 100.0%
  Issues        0 errors, 0 warnings

Requirements
  ID      STATUS         CODE  TEST  TITLE
  OZ-001  done              5    21  File discovery
  OZ-002  done              1     3  Spec parsing (definitions)
  OZ-003  done              1     2  Lifecycle markers & checkbox state
  OZ-004  done              2     3  Reference extraction
  OZ-005  done              2     3  Analysis & issues
  OZ-006  done              2    11  Configuration
  OZ-007  done              5    16  CLI
  OZ-008  done              4    14  Text report
  OZ-009  done              2     5  JSON report
  OZ-010  done              2    16  Markdown report
  OZ-011  done              4    19  HTML report
  OZ-012  done              1     4  GitHub annotations
  OZ-013  done              1     4  show command
  OZ-014  done              2     6  init command
  OZ-015  done              4    17  badge command
  OZ-016  done              3    10  CI integrations
  OZ-017  done              2    26  Agent integration
```

Look at one requirement in detail:

```bash
spectrace show OZ-006
```

## FAQ

**Does spectrace need an internet connection?** No. It reads local files only. The HTML report has no external requests.

**Is the ID format fixed?** The pattern is `[A-Z][A-Z0-9]{0,11}-\d{1,6}`. Any prefix that matches it works.

**Can I ignore a line?** Yes. Add `spectrace:ignore` to the line.

**Does it work on Windows?** Yes. The CI matrix covers Ubuntu, Windows and macOS. The text report falls back to ASCII when
the console cannot print Unicode.

**Does it modify my code?** No. `init` leaves an existing `spectrace.toml` alone unless `--force` is given, `badge` writes an SVG, and `init --agents` touches only the marked block in the agent file you name.

## Contributing

Read [CONTRIBUTING.md](docs/CONTRIBUTING.md) first. Every change needs an OZ or REQ ID and a test. Pull requests should pass
`spectrace check .` and the test suite.

## License

Apache-2.0. See [LICENSE](LICENSE).

---

Made by ATG ([github.com/atg06](https://github.com/atg06))

## New in 2.0

```
spectrace todo            # what is left, most important first
spectrace skeletons       # write skipped test skeletons (spectrace-skeletons/)
spectrace history --limit 30 --format html -o history.html
spectrace mcp             # MCP server on stdio (tools: spectrace_todo, spectrace_requirement, spectrace_summary)
spectrace scan --format sarif -o spectrace.sarif
```
MCP client config: `{"command": "spectrace", "args": ["mcp", "/path/to/project"]}`. The server is read-only and only sees that folder.
CI templates are in `docs/integrations/` (GitHub code scanning, GitLab, Azure).
