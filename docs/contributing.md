# Contributing

## A skill

1. `mkdir skills/<name>`, write `SKILL.md` with `name` and `description` frontmatter. Explain when the skill applies.
2. Keep instructions concise. Specify the scope, steps and evidence needed.
3. Add a row to `docs/skills.md` and, if it is a lifecycle stage, `docs/lifecycle.md`.
4. Run `yuta install` to link it. Run `yuta test`.

## An app verification skill

Run `yuta verification-skill <repo>`. It writes an app-owned `.claude/skills/verify-app/` CLI and Feature Map. Fill local runtime, test-data reset, and test-user instructions before running it. Keep Feature Map files behavior-level with the required headings. Never place credentials or shared profiles in the global harness.

## A rule

Use `correct` first. For decisions requiring judgment, edit the relevant file in `rules/`. Common if it applies to every language, otherwise the language file. Re-run `yuta install` so the managed block picks it up.

## A hook

1. Add the handler to `yuta hook`. Read structured JSON on stdin. A pre-tool hook exits 2 with a reason on stderr to block.
2. Add a case to `yuta test` for the behavior and one for the rejection.
3. Wire the command in `hooks/hooks.json`.

## An external CLI

Add the setup steps and example commands to the relevant skill and [External CLIs](getting-started.md#external-clis).

## Style

Same rules as the code: direct, specific, no filler. The `writing.md` banned-word list applies to docs and skills too.
