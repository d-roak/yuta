---
name: eval
description: Compare a proposed Yuta workflow with its previous version using a historical miss and a valid control.
---

# Evaluate workflow changes

Choose a past failure and a nearby task where intervention would be wasteful. Freeze the input revision, expected behavior, forbidden side effects and acceptance checks before comparing versions.

Replay both in disposable workspaces with identical inputs and budgets. Disable external writes. Score observable behavior, false positives and cost. For subjective findings hide the version labels and require a specific simplification with preserved behavior.

Report both outcomes and uncertainty. Keep the existing rule if the change misses the original failure or breaks the control. Add a runnable regression check for deterministic cases.
