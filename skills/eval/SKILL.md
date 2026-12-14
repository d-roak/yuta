---
name: eval
description: Compare a proposed Yuta workflow with its previous version using a historical miss and a valid control.
---

# Evaluate workflow changes

Choose a past failure and a nearby task where intervention would be wasteful. Freeze the input revision, expected behavior, forbidden side effects and acceptance checks before comparing versions.

Replay both in disposable workspaces with identical inputs and budgets. Disable external writes. Score observable behavior, false positives and cost. For subjective findings hide the version labels and require a specific simplification with preserved behavior.

Report both outcomes and uncertainty. Keep the existing rule if the change misses the original failure or breaks the control. Add a runnable regression check for deterministic cases.

## Run the cases

Run `yuta eval run --output before.json` for the deterministic CLI cases. Use the same test suite for the candidate. Run `yuta eval report before.json` and `yuta eval compare before.json after.json`. The comparison fails if a passing case regresses.

For agent decisions, use `yuta eval tasks` to get prompts and action choices. Present each prompt separately. Record one entry per task ID with the selected action and measured usage, for example `{"partial":{"action":"leave-open","tokens":100,"seconds":2,"cost_usd":0.01,"interventions":0}}`. Grade the complete set with `yuta eval run --observations observations.json --output before.json`. The grader reads supplied observations. It never calls a model. Compare agent runs separately from CLI results.
