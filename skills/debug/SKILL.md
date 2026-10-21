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
5. **Fix** the cause. Not the symptom, not the caller. If the fix is in a dependency, pin and file upstream.
6. **Proof.** Run the focused regression check for a localized fix. Run the full gate for substantive or risk-bearing work. Paste output.
7. **Look sideways.** For substantive bugs, inspect the same pattern elsewhere. Fix the same shape now; otherwise file an issue.

## Rules
- Never retry-loop a flaky test. Fix it or delete it and say which.
- Never widen a type or catch an exception to make red go away.
- CI red on a PR you did not write: still fix it. No hand-holding needed.
- Report faithfully. If it still fails, show the output.

## Not this skill
- Nothing is broken, the user wants different behaviour: `implement`.
- The fix implies a redesign: `plan`, with the root cause as context.
