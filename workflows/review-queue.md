# Review queue

```
list → review each head → request changes | approve | approve + follow-up issue → merge approved heads
```

For "review the PRs waiting on me". Each PR is one independent `review`, so run one subagent per PR and keep the posting in the main session.

## Identity

- **Interactive** (the user asked in a live session): act as the prompter. Check `gh api user --jq .login`, then use `gh pr review`, `gh pr comment`, `gh issue create` and `gh pr merge` under that account. The request to review and merge is the authority for this batch only.
- **Agent mode** (a configured automation assignment): use the configured reviewer identity, `yuta changes` and `yuta merge --reviewed <full-head>` under `skills/review`. Never fall back to a personal account.

## Steps

1. List: `gh search prs --review-requested=@me --state=open --json repository,number,title,author,isDraft`. Skip drafts. Note the head SHA, CI state, mergeability and earlier reviews for each.
2. Review each head with `skills/review`. Where an earlier review requested changes, check every point against the commits since. Run the touched tests in a scratch clone, never in the user's checkout.
3. Pick one verdict per PR:
   - **Request changes**: a correctness bug, an unaddressed earlier request, a missing rejection test for a new guard, or red CI. Post one grouped review with `gh pr review --request-changes` and file:line asks.
   - **Approve**: nothing blocking. `gh pr review --approve` with a one-line reason.
   - **Approve with follow-up**: only non-blocking work remains. Check for an existing issue, then `gh issue create`, link it from the approval, and approve.
4. Merge only approved PRs with green checks and a clean merge state: `gh pr merge <n> -R <repo> --squash --match-head-commit <reviewed-sha>`. A changed head needs a fresh review. Pending checks: leave it to the queue.
5. Report a table: PR, verdict, link to the review, issue or merge commit.

## Must not

- Approve or merge a head that was not reviewed in this pass.
- Approve a PR the session authored.
- Merge with failing checks or a requested-changes review from someone else still standing.
- Post anything outside the listed PRs and their follow-up issues.
