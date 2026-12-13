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

1. **Clarify.** Resolve questions from the repository first. Ask only when a consequential choice cannot be safely inferred. Typical ones:
   - Who calls this and what do they do with the result?
   - What must never happen? (money moved twice, a row without an owner, a 500 on bad input)
   - What exists already that this must fit? Read it before asking.
   - What is out of scope, explicitly?
   State safe assumptions and continue independent work. Leave decisions requiring authority open.

2. **Spec.** Keep the plan proportional to the decision.
   - Goal, one sentence.
   - Behaviour: inputs, outputs, errors. Tables beat prose here.
   - Constraints: what must not happen. Identify a check for each consequential failure mode.
   - Out of scope.
   - Assumptions made on the user's behalf.

3. **Decide.** Test consequential assumptions with a small experiment. State the choice and tradeoff in the reply.

4. **Tasks.** Ordered list, each one shippable on its own, each with its verification command. Small enough that a reviewer can hold the diff in their head.

5. **Proceed.** Present the plan, state any unmentioned scope as an assumption, then implement without waiting for approval. Pause only at the boundaries in `rules/common/workflow.md`.

## Output
The spec and task list, in the reply. Use a handoff for unfinished work. Update GitHub only when authorized. Never a todo file in the repo.

## Not this skill
- Writing code: `implement` or `tdd`.
- Something is broken and you know it: `debug`.
