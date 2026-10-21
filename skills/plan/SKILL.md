---
name: plan
description: Turn major or ambiguous work into a spec, a decision record when needed, and an ordered task list. Use for major features or refactors, architectural/schema/API changes, redesigns, or materially ambiguous requests.
---

# plan

## When
- Major feature or refactor, or an architectural, schema, or API change.
- A redesign or two reasonable readings that lead to different work.
- A bug root cause that requires redesign.

## Skip
- Routine, clear changes in stable codebases. Use `implement` directly.
- A reported bug with a bounded root-cause fix. Use `debug`.

## Steps

1. **Grill.** Ask the questions whose answers change the work. Stop when the next question would not. Typical ones:
   - Who calls this and what do they do with the result?
   - What must never happen? (money moved twice, a row without an owner, a 500 on bad input)
   - What exists already that this must fit? Read it before asking.
   - What is out of scope, explicitly?
   If the user is not available, answer each question yourself, mark it as an assumption, and continue.

2. **Spec.** One markdown block, under a page:
   - Goal, one sentence.
   - Behaviour: inputs, outputs, errors. Tables beat prose here.
   - Constraints: what must not happen. Every line becomes a test.
   - Out of scope.
   - Assumptions made on the user's behalf.

3. **Decide.** If a real choice exists (two libraries, two schemas, sync vs queue), write a short ADR: context, options with one trade-off each, decision, consequence. Recommend one. Never present a menu without a pick.

4. **Tasks.** Ordered list, each one shippable on its own, each with its verification command. Small enough that a reviewer can hold the diff in their head.

5. **Proceed.** Present the plan, state any unmentioned scope as an assumption, then implement without waiting for approval. Pause only at the boundaries in `rules/common/workflow.md`.

## Output
The spec and task list, in the reply. Persist to a GitHub issue if the work outlives the session. Never a todo file in the repo.

## Not this skill
- Writing code: `implement` or `tdd`.
- Something is broken and you know it: `debug`.
