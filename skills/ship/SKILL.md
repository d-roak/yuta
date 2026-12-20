---
name: ship
description: Commit, branch, PR, and deploy by the house rules. Use for explicitly requested actions or an authorized automation assignment.
---

# ship

Check authority under `rules/common/git.md`. Interactive requests and configured jobs authorize only their named actions. Stop at the last authorized step.

## commit

- If on `main`, create a feature branch first unless the user explicitly requested a direct commit to `main`.
- `git status` and `git diff` first. Stage only what the task changed.
- Conventional Commits, one-line subject: `type(scope): description`. No body. No attribution trailers.
- Use `yuta commit -m "<subject>"` for one logical change. The command sets the author and committer for this commit only.

## push

- Push to the current feature branch. If on `main`, create a branch first (`type/short-name`) unless the user explicitly requested a direct push to `main`.
- Run `yuta gate`, then `yuta push`. A detached revision uses `yuta push --branch <assigned-agent-branch>`. Stop if App authentication fails. Never force push.

## pr
- `yuta pr --title "<subject>" --body "<evidence>"` opens a draft against `main` as the Yuta App. Use `--ready` only for an authorized non-draft PR. Title is the commit subject. Body: what changed, why, how it was verified (paste the gate tail), what is out of scope.
- No attribution lines. No "Generated with".
- The local gate (`yuta gate`) passes before pushing and before asking for review. Do not wait for CI: report the PR and move on; a red run is new work.

## merge

- In automatic repositories the designated approver records an independent GitHub approval for the exact commit under the review skill, then passes `--reviewed <full-head>` to `yuta merge`. Any head change requires fresh review.

- For an interactive review queue, merge as the prompter with `gh pr merge --squash --match-head-commit <reviewed-sha>` under `workflows/review-queue.md`.

- For manual approval through `yuta merge`, pass the full SHA presented to the user with `--reviewed`. Stop on a changed head. Let the queue handle pending checks.

## deploy
Deploy only on an explicit instruction. Use the named target; ask only if the target is ambiguous:
- **Dokploy**: build the image, push to the registry, trigger the redeploy. Env changes go in Dokploy first.
- **Vercel**: merge to `main` deploys. Preview deploys come from the PR.
- **GitHub Pages**: the `ci.yml` / `deploy.yml` workflow on `main`.
- **Contracts**: `forge script` with `--broadcast` only after a dry run and `audit`. Verify on the explorer.
Never deploy from a dirty tree, from red CI, or from a branch other than the one the user named.

## release notes
When asked: bullets grouped by feat / fix / chore from `git log main..HEAD --oneline`. Plain words, no adjectives.

## Not this skill
- Deciding if it is ready: `verify` and `review` come first.
