---
name: spectrace
description: Makes coding agents tag code and tests with requirement IDs from the spec and run spectrace check before work is declared done.
---

# spectrace

Use this skill when a project has a spec with requirement IDs, or when the user asks for every requirement to be built and tested.

## Rules

1. Give each new feature an ID in the spec file, using the existing prefix. Use the next free number and never reuse an ID.
2. Add a comment with the ID to the code that implements the feature. Add a comment with the same ID to each test that covers it.
3. Before you say the work is done, run `spectrace check` from the project root.
4. If `spectrace check` reports `unimplemented`, `untested`, `orphan` or `duplicate`, fix the problem and run it again.
5. Confirm the result with `spectrace show ID` for each ID you changed. The status must be `done`.
6. Report the final `spectrace check` output to the user. Do not claim the work is done while issues remain.

## Notes

- Install with `pip install spectrace` if the command is missing.
- Do not add IDs that the spec does not define. That creates `orphan` issues.
- Do not tick a checkbox in the spec unless the status is `done`.
