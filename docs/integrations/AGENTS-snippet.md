# AGENTS.md / CLAUDE.md snippet

Run `spectrace init --agents` (or `spectrace init --agents CLAUDE.md`) to insert or refresh this block automatically, or paste it
into `AGENTS.md` or `CLAUDE.md` at the project root by hand.

```markdown
## Requirement traceability (spectrace)

- This project uses spectrace. Requirements are defined in the spec files under `docs/` (see `spectrace.toml`).
- Every feature has a requirement ID. Put the ID in a comment on the code and on each test that implements or covers it.
- Before you say a task is done, run `spectrace check` from the project root and fix every reported issue.
- Use `spectrace show ID` to confirm that a requirement has status `done`.
- Do not invent IDs that the spec does not define.
```
