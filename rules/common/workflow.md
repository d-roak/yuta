# Workflow

## Choose the lightest path

- **Obvious localized change**: one bounded area, clear requested result, no trust-boundary or cross-module effect. Use `implement` directly. No plan, subagent, audit, or review. Run one targeted check.
- **Small localized bug**: reproduce the reported path, state the cause, fix it, and run a focused regression check. Escalate if the cause crosses a module boundary or changes the design.
- **Substantive work**: major features or refactors, architectural/schema/API changes, redesigns, material ambiguity, cross-module changes, or risk-bearing code. Plan, then implement, review, and fully verify.
- **Risk-bearing code**: money, auth, user-data handling, secrets, or production infra. Run `audit` plus the substantive path. Docs, comments, and tests that do not alter handling are not risk-bearing.

`/goal` authorizes unattended planning, coding, review, testing, and verification. Select safe assumptions and report them with the result. Use subagents only when independent investigation saves time or scope needs parallel coverage.

Pause only for missing access, ambiguity that cannot be safely assumed, destructive or irreversible actions, production-facing actions, credential/access changes, or external writes. `rules/common/git.md` separately requires explicit instructions for commit, push, PR, merge, and deploy.

## Proof

- **Targeted check**: the narrowest command or behavior check that could fail for an obvious localized change: focused test, formatter, package check, CLI invocation, or direct inspection for docs/comments.
- **Full verification**: repository gate plus relevant behavior, negative, and scope checks. Required for substantive and risk-bearing work.
- If the plan stops matching reality, re-plan without asking unless a pause boundary applies.

## Local first, CI second
- Before every push run `gate`: it runs only the checks that touch the changed files (scoped cargo fmt, clippy and tests, the package's typecheck, lint and test scripts, ruff) and stamps the tree. The bash guard blocks a push without a stamp, and blocks commits and pushes that add comments or doc files.
- CI confirms. Never wait for it and never poll it: push, report the PR, start the next unit. A red run is a new unit of work, not a blocker for the current one.
- Verify behaviour locally against the running app or CLI before the PR, not through CI.

## Spend
- One independent verifier at most, only for risk-bearing work, and only after the local gate passed. No swarms for routine changes.
- Read the diff and the failing output, not the whole repo. Do not restate what you read. Report in a few lines.

## Change vs investigate
- A change request gets the change. Do not go find out why the current behaviour exists first.
- A bug report gets fixed. Point at the log, the error, the failing test, then resolve it. No hand-holding needed.
- Telling those two apart is the whole skill. "Make X the default, mine is Y" is a change request.

## Scope
- The request is the deliverable. Do not narrow it, widen it, or transform it.
- Found a real problem with the task as specified? Say so in two sentences, then build it anyway under stated assumptions.
- Blocked on part of it? Finish every other part in full, then say what was left out and why.

## External clients
- Map the provider boundary before code. Keep provider-specific code behind one boundary.
- Use a sandbox or test endpoint where available. Bound timeouts and retries.
- External writes must be idempotent or explicitly approved. Never invent, print, or persist credentials.

## Done means proven
- Run the targeted check or full verification required by the work class. Report its output.
- Diff behaviour against main when the change is behavioural and substantive.
- Ask: would a staff engineer approve this diff? If not, keep going.

## After a correction
- Record it: `memory add feedback <slug> "<what>"` with why and how to avoid it in the body. If it is a repo trap everyone should know, put it in the repo's `AGENTS.md` instead. The mistake should be impossible to repeat, not just unlikely.

## Build the lever
- Do the first unit manually. Repeated mechanical work earns one small script, hook, or generator plus a negative test.
- Keep judgment in skills. Reuse the repository's tooling before adding a wrapper.

## Simplicity
- Simplest thing that works. Stdlib before a dependency, platform feature before a library, one line before fifty.
- No interface with one implementation, no factory for one product, no config for a value that never changes.
- A deliberate shortcut with a real ceiling gets a GitHub issue naming the ceiling and the upgrade path, not a comment.
- Find root causes. No temporary fixes.
