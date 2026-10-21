---
name: ship
description: Ship autonomous non-production work and policy-authorized production actions by the house rules.
---

# ship

Autonomously commit, push feature branches, create or update issues and PRs, and deploy declared non-production targets after verification. Default flow: feature branch, PR, green CI/review, then merge. Merge and direct `main` work follow repository branch protection. Production mutations run only through the typed policy executor with durable approval.

## commit

- If on `main`, create a feature branch first unless repository branch protection permits the direct commit.
- `git status` and `git diff` first. Stage only what the task changed.
- Conventional Commits, one-line subject: `type(scope): description`. No body. No attribution trailers.
- One logical change per commit.

## push

- Push to the current feature branch. If on `main`, create a branch first (`type/short-name`) unless repository branch protection permits a direct push.
- Never force-push a shared branch.

## pr
- `gh pr create` against `main`. Title is the commit subject. Body: what changed, why, how it was verified (paste the gate tail), what is out of scope.
- No attribution lines. No "Generated with".
- CI must be green before asking for review.

## merge

- Merge only after CI is green and repository branch protection confirms the required review/approval policy.
- Direct merge to `main` requires completed verification and a matching protected policy rule.

## deploy
Resolve the target alias before deploy:
- **Non-production**: deploy autonomously after verification.
- **Production**: invoke the typed policy executor. It requires a registered target, durable approval, pinned artifact, clean provenance, green required CI, health check, rollback contract, target lock, and external audit event.
- **Dokploy**: build the image, push to the registry, trigger redeploy. Env changes stay in Dokploy.
- **Vercel**: merge to `main` deploys. Preview deploys come from the PR.
- **GitHub Pages**: the `ci.yml` / `deploy.yml` workflow on `main`.
- **Contracts**: `forge script` with `--broadcast` only after a dry run and `audit`. Verify on the explorer.
Never deploy from a dirty tree, red CI, an unknown target, or an unregistered provider ID.

## release notes
When asked: bullets grouped by feat / fix / chore from `git log main..HEAD --oneline`. Plain words, no adjectives.

## Not this skill
- Deciding if it is ready: `verify` and `review` come first.
