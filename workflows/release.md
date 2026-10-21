# Release

```
verify → audit? → ship (pr) → CI/review green → protected merge → policy-authorized deploy → smoke
```

1. `verify` on the release branch from a clean checkout.
2. `audit` if anything since the last release touched money, auth, data, or infra. Contracts: always.
3. `ship` PR to `main` with release notes grouped by feat / fix / chore.
4. Wait for CI and review. Red CI is a `debug`, never a retry.
5. Merge only after branch protection confirms its required review policy.
6. Deploy non-production targets autonomously. Production deploys require the typed policy executor and durable approval bound to the immutable target and artifact digest.
7. Smoke: hit the health endpoint, load the page, call the contract read. Paste the result.
8. Watch logs for ten minutes. Rollback uses its declared contract and requires its own production policy decision.
