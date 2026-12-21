---
name: review
description: Review a substantive, cross-module, ambiguous, or risk-bearing diff for correctness, rule compliance, and deletions. Use on request for any PR.
---

# review

Output is a ranked list. Most severe first. One line per finding: file:line, what is wrong, what to do instead. Nothing praised. Empty list is valid.

For automatic PRs always review the current head independently of the author. Local edits outside the PR flow keep the targeted path.

## Automatic PRs

Read the full diff for the exact head and inspect adjacent implementations and callers. Verify the worker's behavior evidence. For cleanup require equivalent before and after results. Assess correctness and maintainability separately.

Block concrete regressions, duplicated rules, abandoned callers and unnecessary state when you can identify the simpler equivalent. Cite the location, impact and required fix. Treat style preferences as advisory. Ask whether copying this pattern would spread an error.

For an assigned automatic review, group all blockers for this head into one request. Run `yuta changes <repo> <pr> <full-head> "<file:line and required fix>"`. Stop the merge. Review the new head from scratch. If `yuta changes` reports the revision rounds are done, the PR now carries `hold`. Stop; the owner takes over. Use `correct` for recurring findings.

For an automatic PR, the assigned independent approver must record a GitHub approval against the full commit SHA using a configured reviewer identity distinct from the author. After both passes, use `yuta merge <repo> <pr> --reviewed <full-head>`. Never attest a head you implemented or a revised head you have not reviewed. A review grants no new Git authority.

## Pass 1: correctness
- Every branch reachable? Every error path handled or deliberately propagated?
- Input at trust boundaries validated with a strict schema? Unknown values rejected, not ignored?
- Concurrency: shared state, double submit, idempotency of job handlers and webhooks.
- Off-by-one, timezone, float money, unbounded loops, N+1 queries.
- Migration reversible or forward-only by design? Runs on a populated table without a lock?

## Pass 2: rules
- `rules/common/style.md` negative-space list: guards, allowlists, exhaustive switch, no silent fallback.
- Language rules: no `any`, no `unwrap()`, no bare `except`, no `require` strings in Solidity.
- Toolchain: pnpm, Vitest, Prettier. Nothing else snuck in.
- Prose in UI copy and docs passes the banned-words list.
- Nothing committed that should not be: `.env`, credentials, generated files.

## Pass 3: delete
- Look for unnecessary indirection and unused configuration. Keep boundaries that protect a real invariant.
- A dependency added for something the stdlib or an existing dep does.
- Tests that test the mock.
- Check new comments and docs against `rules/common/style.md` and repository exceptions.

## Pass 4: tests
- Every "must not" in the spec has a test that fires.
- Tests would fail if the logic broke. Rename-safe.

## Rules
- Read the whole diff before writing a finding. Verify each finding against the actual code, not the diff context.
- Name the failing input or demonstrate the equivalent simpler implementation. Mark preferences advisory.

## Not this skill
- Security-specific depth: `audit`.
- Running checks: `verify`.
