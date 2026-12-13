---
name: simplify
description: Reduce the current change before verification. Use on worker diffs and requested revisions.
---

# Simplify the change

1. Read the diff against its merge base. Search for an existing owner of each new behavior and inspect callers outside the diff. Check whether the nearest example still fits.
2. Remove redundant state, unused compatibility paths, pass-through layers and duplicate rules introduced by this change. Keep boundaries that enforce an invariant. Prefer one canonical implementation when callers share the same contract.
3. Preserve public behavior, rejection paths and authorization. Leave unrelated debt for maintenance. A smaller line count alone never justifies a change.
4. Run the affected checks again after simplification. Report a concrete removal or explain the tradeoff behind any contested complexity. An unchanged diff is valid.
