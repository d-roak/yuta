---
name: verify-app
description: Drive this application's local verification CLI and maintain its Feature Map. Use after app changes and before calling user-visible behavior verified.
---

# verify app

## Create

1. Copy `config.example.json` to `config.json`. Fill the local origin, dev command, test data reset, and test-user procedure.
2. Run `yuta verify-app doctor`. Fix every reported prerequisite before feature work.
3. Add one Feature Map entry for each behavior this CLI drives.
4. Start the local app. `home` checks HTTP status and `snapshot` fingerprints the response body. Use the app driver for rendered behavior. Add a rejection case and run `yuta verify-app test`.

## Maintain

1. Update only Feature Map entries changed by the work.
2. Run `doctor`, the changed feature path, and a rejection path.
3. State blocked paths with the account, OS, entitlement, or driver reason.

## Rules

- This CLI controls only configured localhost runtime behavior.
- Add a command only with an explicit contract, a Feature Map entry, and a seam test.
- Do not add credentials, remote origins, arbitrary eval, uploads, or destructive commands without an app-specific approval and dry run.

## Not this skill

- Repository gate and scope review: `verify`.
- Root-cause work: `debug`.

## Check runtime behavior

Copy `contracts.example.json` to `contracts.json` beside `control-app.py` once the gate can reach the local app. Map each Feature Map slug to read-only commands and expected JSON fields. Run `yuta verify-app contracts`. Each command gets 30 seconds. The gate runs these checks whenever the manifest exists and records only feature names, commands and outcomes.
