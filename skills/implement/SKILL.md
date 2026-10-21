---
name: implement
description: Build a clear task in an existing codebase with the smallest diff. Use directly for routine work; use after `plan` for substantive or ambiguous work.
---

# implement

## Before writing
1. Read the repo's `AGENTS.md`, then language rules for files you touch.
2. For non-obvious changes, find the nearest existing example. Copy its shape.
3. For substantive work, run the gate first to establish baseline. Do not run it for an obvious localized change.
4. For a third-party client, build one vertical path first: strict input, provider call at one boundary, normalized result or error, bounded timeout. Use the existing SDK or native `fetch`; defer abstractions until a second provider or caller exists.

## While writing
- Smallest diff. Fewest files. Delete before adding.
- Stdlib → platform feature → already-installed dependency → new code. Never a new dependency for what a few lines do.
- Guard clauses first, with a message that says what was expected. Reject unknown input with the list of what is allowed.
- No `any`, no `unwrap()`, no empty catch, no `?? default` that hides a bug.
- A deliberate shortcut gets a comment: `// ponytail: <what>, <upgrade path>`.
- Any state change a user cares about emits an event or a log line with structured fields.

## After writing
- Run the targeted check for an obvious localized change. Run the full gate for substantive or risk-bearing work. Paste the relevant output.
- Non-trivial logic leaves one runnable check behind (see `tdd`).
- For external writes, verify idempotency or replay safety. State a skipped production smoke first when credentials or approval are unavailable.
- Update docs the change made wrong. Do not add docs the change does not need.
- Hand over to `review` for cross-module, ambiguous, risk-bearing, or substantive diffs.

## Not this skill
- Deciding what to build: `plan`.
- Something already broken: `debug`.
- Commit, PR, deploy: `ship`.
