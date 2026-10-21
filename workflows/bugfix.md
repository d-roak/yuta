# Bugfix

```
debug → targeted regression
plan → debug → review → verify → ship
```

1. **Small localized bug**: use `debug` to reproduce the reported path, state the cause, fix it, and run a focused regression check. No plan, subagent, audit, or review.
2. **Substantive bug**: if it crosses modules, changes the design, or has material risk, use the full `debug` path, review, and full verification.
3. Add `audit` when code handles money, auth, user data, secrets, or production infra.
4. If the root cause implies a redesign, run `plan` with the root cause as context.
5. `ship` on instruction. Commit subject `fix(scope): ...`.
