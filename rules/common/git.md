# Git

- Commits, feature branches, feature-branch pushes, issues, and PRs are autonomous. Keep the change scoped and verified.
- Default flow: feature branch, push, PR, green CI/review, then merge. Merge requires the repository's configured review/branch-protection policy. Direct commit, push, or merge to `main` requires a matching protected policy rule.
- Conventional Commits, one-line subject, no body: `feat(web): add landing page`, `fix(api): reject empty cursor`.
- Types: feat, fix, chore, refactor, docs, test, ci, style, perf, build.
- No AI attribution anywhere: no `Co-Authored-By`, no "Generated with". Commits are authored by the human.
- Never commit `.env`, keys, or private submodule references from public code.
- Work that must outlive the session becomes a GitHub issue (`gh issue create`), not a todo file in the repo.
