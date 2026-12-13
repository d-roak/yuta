---
name: debug
description: Take a bug report, failing test, stack trace, or broken CI run to a root-cause fix with a regression check. Use whenever something that used to work does not, or a test is red.
---

# debug

## Steps

1. **Reproduce.** Get the failure locally or in a test before touching code. Capture the exact error text. For an obvious localized bug, the reported path or focused test is enough.
2. **Localise.** Narrow the failing input and code path. For substantive bugs, use history, isolation, or structured logs.
3. **Root cause.** Write one sentence: "X happens because Y." If the sentence has "sometimes" or "probably", keep going.
4. **Regression check.** Add a focused test when logic needs one; otherwise preserve a runnable reproduction that fails before the fix.
5. **Fix** the cause. Not the symptom, not the caller. Verify dependency fixes against the failing case. Request authorization before contacting maintainers.
6. **Proof.** Run the focused regression check for a localized fix. Run the full gate for substantive or risk-bearing work. Paste output.
7. **Look sideways.** For substantive bugs, inspect the same pattern elsewhere. Fix affected callers within scope. Report unrelated findings separately.

## Rules
- Preserve regression coverage when repairing flaky checks. Report unresolved failures.
- Never widen a type or catch an exception to make red go away.
- Investigate failures in assigned PRs. Separate pre-existing failures from regressions.
- Report faithfully. If it still fails, show the output.

## Not this skill
- Nothing is broken, the user wants different behaviour: `implement`.
- The fix implies a redesign: `plan`, with the root cause as context.
