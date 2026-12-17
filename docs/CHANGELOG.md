# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] — 2026-12-17

First stable release.

### Added

- Spec parsing for headings, list items, checkboxes and table rows, with `~~ID~~` and explicit markers (`[deprecated]`, `(dropped)`, `status: removed`, `@wontfix`) for deprecated requirements (OZ-002, OZ-003).
- Reference extraction from code, test and documentation files, with `spectrace:ignore` (OZ-004).
- Analysis with the issue kinds `unimplemented`, `untested`, `orphan`, `duplicate`, `claimed_untested` and `deprecated_referenced`, and coverage percentages (OZ-005).
- Configuration through `spectrace.toml`, `.spectrace.json` or `pyproject.toml` (OZ-006).
- CLI commands `scan`, `check`, `show`, `init` and `badge`, with exit codes 0, 1 and 2 (OZ-007, OZ-013, OZ-014, OZ-015).
- Output formats `text`, `json`, `markdown`, `html` and `github` (OZ-008 to OZ-012).
- Badge generation as SVG (OZ-015).
- GitHub Action, pre-commit hook and CI matrix for Python 3.9 to 3.13 on Ubuntu, Windows and macOS (OZ-016).
- Integration guides for Claude Code and AGENTS.md, and `spectrace init --agents [FILE]` to install the snippet idempotently (OZ-017).
- `init --agents DIR` treats an existing directory as the project path and writes `AGENTS.md` there (OZ-014, OZ-017).
- UTF-8 BOM support: a leading BOM is skipped, so a definition on line 1 is found (OZ-002).
- Config globs (`specs`, `tests`, `exclude`) normalise `\` to `/` on load (OZ-006).
- Spec and test glob matching is case-insensitive, so `SPEC.MD` is a spec file (OZ-001).
- The directory walk never visits the same real directory twice and does not enter symlinks or Windows junctions (OZ-001).
- Paths that are not valid UTF-8 are shown with backslash escapes, for example `bad\xff.py` (OZ-008, OZ-010).
- Text and markdown reports replace control characters in titles and paths with `?`, so a file name cannot forge a CI annotation line (OZ-008, OZ-010, OZ-012).
- `-o` into a path that cannot be written exits with code 2 and prints `cannot write <target>: <reason>` (OZ-007).
- `badge` without `-o` writes `spectrace-badge.svg` into the project root (OZ-015).
- `-q/--quiet` silences warnings and status lines on stderr. `check` prints nothing when it passes (OZ-007).
- IDs are exact tokens: `REQ-0001` and `REQ-1` are different requirements (OZ-002).
- HTML and markdown reports show only the project folder name, not the absolute path. The JSON report keeps `root` (OZ-009, OZ-010, OZ-011).
- Deprecation is set only by explicit markers: `~~ID~~`, `[deprecated]`, `(dropped)`, `status: removed` and `@wontfix`, in any letter case (OZ-003).

## 2.0.0
- `todo` command: unfinished work by priority (text, json, markdown).
- `skeletons` command: skipped test skeletons that never count as tests.
- `history` command: completion per git commit, with a chart (text, json, html).
- `mcp` command: stdio MCP server so agents can ask what is left to do.
- SARIF 2.1.0 output (`--format sarif`) and a per-spec-file breakdown (`by_spec`) in every report.
- HTML report: per-spec table and "Next up" list. CI templates for GitHub code scanning, GitLab and Azure.
