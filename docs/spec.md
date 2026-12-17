# spectrace — Specification (v1.0)

> spectrace answers one question: **"Was every requirement in the spec actually built — and tested?"**
> It links requirement IDs (e.g. `OZ-001`, `FR-012`, `REQ-7`) in spec files to the code and tests that mention them,
> and reports what is unimplemented, untested, orphaned or duplicated. Zero dependencies, Python 3.9+, Windows/macOS/Linux.

This file is spectrace's own spec. The repository traces itself (dogfooding): every feature below has an `OZ-###` ID,
and the code and tests that implement it carry the same ID in a comment.

## Concepts

- **Requirement**: an ID *defined* in a spec file (see OZ-002).
- **Prefix**: the part before the dash (`OZ` in `OZ-001`). Known prefixes = prefixes of defined IDs, plus config `prefixes`.
- **Reference**: an occurrence of a token `PREFIX-NUMBER` (known prefix) in a non-spec file.
  - in a *test file* → test ref; in a *doc file* (`.md .rst .txt .adoc`) → doc ref; otherwise → code ref.
- **Status** of a requirement: `done` (code + test), `untested` (code, no test), `unimplemented` (no code), `deprecated`.
  With `require = ["test"]`: `done` = has test ref, else `untested`. With `require = ["code"]`: `done` = has code ref, else `unimplemented`.

## Features

### OZ-001: File discovery
Walk the project root recursively. Skip default excludes (`.git`, `node_modules`, `__pycache__`, `.venv`, `venv`, `dist`,
`build`, `.tox`, `.mypy_cache`, `.pytest_cache`, `target`, `.next`, `coverage`, `*.egg-info`), config `exclude` globs, and paths ignored
by the root `.gitignore` (subset: comments, blank lines, `*`, `?`, `**`, trailing `/` dir-only, leading `/` anchored,
`!` negation). Skip binary files (NUL byte in first 8 KiB) and files > 2 MiB. Read text as UTF-8 with `errors="replace"`.
Never follow symlinked directories. Output paths are POSIX-style, relative to root.

### OZ-002: Spec parsing (definitions)
Spec files = config `specs` globs (default: `SPEC.md`, `SPECS.md`, `REQUIREMENTS.md`, `docs/**/*.md`, `specs/**/*.md`,
`spec/**/*.md`, `requirements/**/*.md`, `.kiro/specs/**/*.md`) minus `README.md`/`CHANGELOG.md`/`CONTRIBUTING.md` anywhere.
A line *defines* an ID when the ID is the first token in one of these positions (optional `**`/`__`/backticks/`[ ]` around it):
- heading: `## OZ-001: Title`, `### [OZ-001] Title`
- list item: `- OZ-001 Title`, `* **FR-001**: System MUST…`, `1. REQ-3 — Title`, checkbox `- [x] OZ-004 Title`
- table first cell: `| OZ-001 | Title | … |`
Title = rest of the line after the ID with leading separators (`: . - – — )`) stripped, markdown emphasis removed, max 120 chars.
ID token regex: `[A-Z][A-Z0-9]{0,11}-\d{1,6}` (word-bounded; not preceded by `[A-Za-z0-9_-]`, not followed by `[A-Za-z0-9_]`).
Other occurrences of IDs inside spec files are ignored (not refs). Lines inside fenced code blocks (``` or ~~~) never define.

### OZ-003: Lifecycle markers & checkbox state
On a definition line, `~~ID~~` or an explicit marker — `[deprecated]`, `(deprecated)`, `status: deprecated` or `@deprecated`,
with any of the words `deprecated`, `dropped`, `removed`, `wontfix` (case-insensitive) — marks the requirement `deprecated`
(no issues raised for it). A bare word in the title (e.g. "Deprecated flags") is NOT a marker. Checkbox `[x]`/`[X]` → `checked: true`,
`[ ]` → `checked: false`, no checkbox → `checked: null`.

### OZ-004: Reference extraction
Scan every non-spec discovered file for ID tokens with a known prefix. Each (file, line, id) is recorded once.
Lines containing `spectrace:ignore` are skipped. Test files = config `tests` globs (default: `tests/**`, `test/**`,
`**/__tests__/**`, `**/test_*.*`, `**/*_test.*`, `**/*.test.*`, `**/*.spec.*`, `**/src/test/**`, `spec/**/*_spec.rb`).

### OZ-005: Analysis & issues
Issue kinds (each with severity):
- `unimplemented` (error): non-deprecated requirement whose status is `unimplemented`.
- `untested` (error): status `untested`.
- `orphan` (error): code/test ref to an ID with a known prefix that is not defined in any spec (doc refs never orphan).
- `duplicate` (error): the same ID defined more than once (first definition wins).
- `claimed_untested` (warning): `checked: true` but status is not `done`.
- `deprecated_referenced` (warning): a deprecated requirement still has code refs.
Coverage: `implemented_pct` = requirements with a code ref / active requirements × 100; `tested_pct` likewise for test refs.
Active = not deprecated. With zero active requirements both are `100.0`. Round to 1 decimal.

### OZ-006: Configuration
Loaded from, first found: `--config FILE`, `spectrace.toml`, `.spectrace.json`, `pyproject.toml` `[tool.spectrace]`.
Keys: `specs`, `tests`, `exclude` (lists of globs), `prefixes` (list), `require` (subset of `["code","test"]`, default both),
`fail_on` (default `["unimplemented","untested","orphan","duplicate"]`), `min_tested` (0–100, default 0), `min_implemented`.
TOML via `tomllib` (3.11+) or `tomli` if installed; otherwise a clear error suggesting `.spectrace.json`.
Unknown keys → warning on stderr. Wrong types → exit 2 with message.

### OZ-007: CLI
`spectrace [scan] [PATH]`, `spectrace check [PATH]`, `spectrace show ID [PATH]`, `spectrace init [PATH]`, `spectrace badge [PATH]`,
`spectrace --version`. Common options: `--config`, `--format {text,json,markdown,html,github}`, `-o/--output FILE`,
`--no-color` (also honours `NO_COLOR`), `-q/--quiet`. `check` adds `--fail-on LIST`, `--min-tested N`, `--min-implemented N`.
Exit codes: `0` ok, `1` check gate failed, `2` usage/config error. `scan` never exits 1. `python -m spectrace` works.

### OZ-008: Text report
Human terminal output: header, summary (counts + coverage bars), table of requirements (ID, status, code/test ref counts, title),
then issues grouped by kind with `file:line`. Colors only when stdout is a TTY and colors not disabled. ASCII-safe fallback
when the stream encoding cannot print Unicode (Windows cp1252 consoles).

### OZ-009: JSON report
Stable schema (see "Report schema"). Deterministic ordering: requirements by natural ID order, refs by (file, line).

### OZ-010: Markdown report
Summary table + traceability matrix (ID | Title | Status | Code | Tests) + issues list. Suitable for PR comments and `$GITHUB_STEP_SUMMARY`.
All cell text escaped (`|`, newlines).

### OZ-011: HTML report
Single self-contained file (no external requests), inline CSS/JS, light/dark via `prefers-color-scheme`, summary cards,
coverage bars, filter by status, text search, expandable rows showing every ref `file:line`. All data HTML-escaped; data
embedded as JSON inside `<script type="application/json">` with `<` escaped as `\u003c`.

### OZ-012: GitHub annotations
`--format github` prints `::error file=F,line=L,title=spectrace::MESSAGE` / `::warning …` lines (properly escaped: `%`→`%25`,
`\r`→`%0D`, `\n`→`%0A`, and `,`/`:` in properties), one per issue; requirement-level issues point at the definition line.

### OZ-013: show command
`spectrace show OZ-001` prints the definition, status, title and every code/test/doc ref. Unknown ID → message + exit 2.

### OZ-014: init command
Detects the spec files and prefixes present and writes `spectrace.toml` with commented defaults. Idempotent: if the file
exists it is left untouched and a message is printed (exit 0) unless `--force`. Writes atomically (temp file + rename).

### OZ-015: badge command
Writes an SVG badge (shields.io style, no external fonts) `spectrace | 87% tested`, color by threshold
(≥90 green, ≥70 yellow-green, ≥50 yellow, else red). Default output `spectrace-badge.svg`; atomic write.

### OZ-016: CI integrations
`action.yml` (composite GitHub Action: setup-python, `pip install` from the action path, run `spectrace check`, append markdown
report to `$GITHUB_STEP_SUMMARY`), `.pre-commit-hooks.yaml`, and a CI workflow testing Python 3.9–3.13 on ubuntu/windows/macos.

### OZ-017: Agent integration
`docs/integrations/claude-code/SKILL.md` and `docs/integrations/AGENTS-snippet.md`: instructions that make AI coding agents
tag code/tests with requirement IDs and run `spectrace check` before declaring work done.
`spectrace init --agents [FILE]` (default `AGENTS.md`; `CLAUDE.md` also common) inserts or refreshes that snippet between
`<!-- spectrace:start -->` / `<!-- spectrace:end -->` markers: creates the file if missing, replaces only the marked block,
keeps everything else byte-for-byte, idempotent, atomic write. It does not write `spectrace.toml` unless `init` would anyway.

## Report schema (JSON, `schema: 1`)

```json
{
  "tool": "spectrace", "version": "1.0.0", "schema": 1,
  "root": "<absolute path>",
  "config": {"specs": [], "tests": [], "exclude": [], "prefixes": [], "require": ["code","test"],
             "fail_on": [], "min_tested": 0, "min_implemented": 0},
  "files_scanned": 0,
  "spec_files": ["docs/spec.md"],
  "summary": {
    "total": 0, "active": 0, "deprecated": 0,
    "done": 0, "untested": 0, "unimplemented": 0,
    "implemented_pct": 100.0, "tested_pct": 100.0,
    "issues": {"unimplemented": 0, "untested": 0, "orphan": 0, "duplicate": 0,
               "claimed_untested": 0, "deprecated_referenced": 0},
    "errors": 0, "warnings": 0
  },
  "requirements": [
    {"id": "OZ-001", "prefix": "OZ", "title": "File discovery", "status": "done",
     "checked": null, "defined_at": {"file": "docs/spec.md", "line": 12},
     "code_refs": [{"file": "src/x.py", "line": 3}], "test_refs": [], "doc_refs": []}
  ],
  "issues": [
    {"kind": "untested", "severity": "error", "id": "OZ-001",
     "message": "OZ-001 (File discovery) has code but no tests", "file": "docs/spec.md", "line": 12}
  ]
}
```
Issue order: by severity (error first), then kind order as listed in OZ-005, then natural ID, then file/line.
Natural ID order: prefix alphabetically, then number numerically.

## Clarifications (v1.0, from QA)

- Text files and config files are decoded as UTF-8 with an optional BOM (`utf-8-sig`); a BOM never hides a definition.
- Config globs (`specs`, `tests`, `exclude`) always use `/`; any `\` in them is normalised to `/` on load. `.gitignore` keeps its own escape rules.
- Spec/test glob matching is case-insensitive (`SPEC.MD` is a spec file), matching Windows/macOS file systems.
- Directory walking never visits the same real directory twice (loop guard by resolved path / device+inode), and never enters
  symlinks or Windows junctions/reparse points.
- Paths that are not valid UTF-8 are shown with `backslashreplace` (e.g. `bad\xff.py`); every report format and every `-o` file
  can always be written (output files are UTF-8).
- Text and markdown reports replace control characters (`\r`, `\n`, other C0) in titles and paths with `?`, so no report line can be
  forged (e.g. a fake `::error::` line in CI logs).
- `-o` into a missing directory → exit 2 with `cannot write <target>: <reason>` (never an internal temp-file name).
  Atomic replace retries briefly on `PermissionError` (Windows file locks).
- `badge` without `-o` writes `spectrace-badge.svg` into PATH (the project root), not the current directory.
- `-q/--quiet` silences stderr warnings and status lines; `check` prints nothing when it passes; `scan` still prints the report.
- IDs are exact tokens: `REQ-0001` and `REQ-1` are different requirements.
- `init --agents DIR`: if the value after `--agents` is an existing directory, it is treated as PATH and the default `AGENTS.md` is used.
- HTML and markdown reports show only the project folder name, never the absolute root path (reports get shared). JSON keeps `root`.
- Markdown cells escape `|` as `\|` and show paths verbatim (no URL-encoding).
