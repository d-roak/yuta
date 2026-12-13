---
name: verify
description: Prove substantive or risk-bearing changes work. Choose a targeted check for obvious localized work; run the full gate when scope or risk requires it.
---

# verify

"Done" is a claim. This skill is the evidence.

## Targeted verification

For an obvious localized change, run the narrowest check that could fail because of it: focused test, formatter, package check, CLI invocation, or direct inspection for docs/comments. Report the command and output.

## Full verification

1. **Gate.** Run `yuta gate --worktree` for uncommitted changes. Run `yuta gate` on the committed tree for the push stamp. Then, only for substantive work, the repo's full chain from `AGENTS.md` or `package.json`. If none: `typecheck && lint && test && build`. Rust: `cargo fmt --check && cargo clippy -- -D warnings && cargo test`. Solidity: `forge fmt --check && forge test`.
2. **Behaviour.** For user-visible work, run it. A server gets a curl. A page gets opened in the browser. A CLI gets invoked with the new flag. Compare against main when the substantive change alters behaviour.
3. **Negative check.** Exercise the rejection path when code accepts untrusted input or changes a stated invariant.
4. **Scope check.** `git status` and `git diff --stat`. Every changed file is explained by the task. Nothing generated, nothing stray.
5. **Report.** Paste the gate tail. State what was verified and how. If something could not be verified, say that first.

## Rules
- Use full verification for substantive or risk-bearing work.
- Never write "tests pass" without output.
- Screenshots are for your own eyes. Verify, then delete them.
- A failing check is a report, not a reason to weaken the check.

## Not this skill
- Fixing what fails: `debug`.
- Committing: `ship`.
