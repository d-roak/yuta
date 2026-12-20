# Lifecycle

```
implement → targeted check
plan → tdd / implement → simplify → review → verify → ship when authorized
                 ↑ debug (something is broken)
                 ↑ audit (money, auth, data, prod)
Use handoff for unfinished work and correct for recurring mistakes.
```

| Work | Path | Proof |
|---|---|---|
| obvious localized change | `implement` | targeted check |
| small localized bug | `debug` | focused regression |
| substantive, cross-module, ambiguous, or architectural work | `plan` → `tdd` / `implement` → `review` → `verify` | full gate and relevant behavior checks |
| money, auth, user-data handling, secrets, production infra | substantive path + `audit` | full gate and security checks |
| PRs waiting on your review | [`review-queue`](../workflows/review-queue.md): `review` per PR, then approve, request changes or merge | posted review per head |
| ship | `ship` within the assigned role or explicit request | only authorized actions |

`/goal` authorizes planning, coding, review, testing, and verification without a conversational pause. Pause for missing access, ambiguity unsafe to assume, destructive or irreversible actions, production, credentials/access changes, external writes, or explicit git actions.

A targeted check is the narrowest relevant command or behavior check. Full verification includes the repository gate, behavior check where relevant, negative check at trust boundaries, and scope check. See [`rules/common/workflow.md`](../rules/common/workflow.md).

Creative work follows `brand` → `copy` → `imagegen` / `videogen` / `blender` → `design` → `implement`. These are substantive workflows. See [`landing-page.md`](../workflows/landing-page.md), [`media.md`](../workflows/media.md), and [`3d.md`](../workflows/3d.md).

## Assigned automation

Issue workers simplify and verify the change before opening a PR. With spare capacity and no eligible issue, dispatch can assign one maintenance task per eligible repository per UTC day. Each cleanup needs behavior checks against main.

The independent approver reviews the exact head. It can request one grouped revision per head through `yuta changes`. After two rounds, escalate. A queued merge applies only to the reviewed head. Archiving a workspace leaves issue resolution to the PR's closing reference or an explicitly verified `yuta close-fixed` action.
