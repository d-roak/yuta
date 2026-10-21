# Lifecycle

```
implement → targeted check
plan → tdd / implement → review → verify → ship
                 ↑ debug (something is broken)
                 ↑ audit (money, auth, data, prod)
memory runs underneath all of it. handoff closes an unfinished session.
```

| Work | Path | Proof |
|---|---|---|
| obvious localized change | `implement` | targeted check |
| small localized bug | `debug` | focused regression |
| substantive, cross-module, ambiguous, or architectural work | `plan` → `tdd` / `implement` → `review` → `verify` | full gate and relevant behavior checks |
| money, auth, user-data handling, secrets, production infra | substantive path + `audit` | full gate and security checks |
| ship | `ship` on explicit instruction | exactly the named action |

`/goal` authorizes planning, coding, review, testing, and verification without a conversational pause. Pause for missing access, ambiguity unsafe to assume, destructive or irreversible actions, production, credentials/access changes, external writes, or explicit git actions.

A targeted check is the narrowest relevant command or behavior check. Full verification includes the repository gate, behavior check where relevant, negative check at trust boundaries, and scope check. See [`rules/common/workflow.md`](../rules/common/workflow.md).

Creative work follows `brand` → `copy` → `imagegen` / `videogen` / `blender` → `design` → `implement`. These are substantive workflows. See [`landing-page.md`](../workflows/landing-page.md), [`media.md`](../workflows/media.md), and [`3d.md`](../workflows/3d.md).

## Why one skill per stage

Skills that overlap get invoked at the wrong time. Each one says what it is not for and names the sibling. The agent should never have to guess between two.
