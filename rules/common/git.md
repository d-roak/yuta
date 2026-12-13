# Git

- In interactive work, perform only the Git actions the user explicitly requested. A request may name several actions. Direct commits, pushes and merges to `main` each require explicit authority. Passing checks grants none.
- In configured automation, an assignment authorizes only its named actions on the assigned repository and branch. Issue and maintenance workers may commit, push their branch and open a draft PR. Revision workers may update the assigned PR branch. Workers cannot approve their own changes or merge under worker authority. An explicit user approval of a presented manual PR authorizes the named merge.
- Only the designated independent approver for a configured automatic repository may merge a reviewed PR through `yuta merge` without a separate user reply. A changed head requires fresh review. Manual approvals apply to the head presented to the user. Deployment needs separate authorization.
- Use a feature branch by default. Inspect the diff, stage only the requested files, commit, run `yuta gate` before pushing, and let the merge queue handle pending CI. Never force push a shared branch.
- Preserve the configured Git identity. Use a one-line Conventional Commit subject without attribution trailers. Types include feat, fix, chore, refactor, docs, test, ci, style, perf, build and revert.
- Never commit secrets, environment files containing values or private submodule references from public code.
- Report outstanding work in the handoff. Create or update an issue only when authorized. Use `Fixes #N` for a complete resolution and `Refs #N` for partial work.
