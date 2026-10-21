# Production policy

Copy this directory into a separate private, protected repository. Do not put production credentials, raw provider IDs, or approval tokens in it.

## Bootstrap

1. Replace every example immutable ID with the provider's immutable resource ID.
2. Set `mode` to `report-only` for 14 days. Review would-deny audit events. Add only declared targets and adapters.
3. Create a GitHub App that reads approval comments. Map immutable GitHub user IDs to `approvers`.
4. Configure GitHub Actions OIDC and protected production environments. Use no long-lived deployment key.
5. Configure an append-only external audit sink with at least one-year retention.
6. Set `mode` to `blocking` only after an executor integration test proves target resolution, approval validation, locks, health checks, and audit delivery.

## Approval comments

The GitHub App accepts only this exact line:

```text
/approve-prod deploy prod-web request=<sha256> expires=2026-10-21T12:00:00Z
```

A scoped approval binds the digest to one request. Standing grants expire within 30 days. `delete`, `dns_change`, and `access_change` always need a scoped approval.

## Executor contract

The executor sends one JSON request to `bin/production-policy`. It never passes a raw shell command, arbitrary SQL, a raw provider ID, or credentials. Each production mutation includes a rollback contract. Deploys also prove source provenance, required CI status, a pinned artifact digest, and target health.

Chat integrations can create verified approval events later. They cannot invoke an executor or access production credentials.
