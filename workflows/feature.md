# Feature

```
implement → targeted check
plan → (tdd | implement) → review → verify → ship
```

1. Classify the work with `rules/common/workflow.md`.
2. **Obvious localized change**: use `implement`, then one targeted check. No plan, subagent, audit, or review.
3. **Substantive work**: use `plan` for major features or refactors, architectural/schema/API changes, redesigns, or material ambiguity. Then use `tdd` where there is a seam and a "must not" line; use `implement` for glue and UI. Review the whole diff, then fully verify.
4. **Risk-bearing code**: add `audit` for money, auth, user-data handling, secrets, or production infra.
5. `ship` only on instruction, one action at a time.
6. `handoff` if it did not finish in the session.
