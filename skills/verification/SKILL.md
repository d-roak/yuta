---
name: verification
description: Create or maintain an app-owned verification CLI and Feature Map for reproducible local behavior checks. Use when an application lacks agent-controllable runtime verification or its map is stale.
---

# verification

## Create

1. Confirm the target is a Git repository.
2. Run `yuta verification-skill <repo>`.
3. Fill `.claude/skills/verify-app/config.json` with local-only runtime, test data reset, and test-user details. Never add credentials.
4. Run `yuta verify-app doctor`.
5. Add Feature Map entries for the first user path. Run it, snapshot it, then prove one rejected path.

## Maintain

1. Update only files describing changed behavior.
2. Keep entries behavior-level, selector/state-grounded, and runnable without source inspection.
3. Run `doctor`, changed paths, and a rejection. State blocked account, OS, entitlement, or driver paths.

## Rules

- The application owns its Python command handlers and configuration. The Yuta CLI loads them from the repository.
- Commands need strict arguments, JSON output, help text, one seam test, and a Feature Map path.
- Start read-only. External writes require an app-specific `--dry-run`, explicit approval, and test.
- Do not add remote origins, arbitrary evaluation, uploads, feature flags, or persistent shared sessions by default.

## Not this skill

- Repository gate: `verify`.
- Bug root cause: `debug`.

## Check runtime behavior

Copy `contracts.example.json` to `contracts.json` beside `control-app.py` once the gate can reach the local app. Map each Feature Map slug to read-only commands and expected JSON fields. Run `yuta verify-app contracts`. Each command gets 30 seconds. The gate runs these checks whenever the manifest exists and records only feature names, commands and outcomes.
