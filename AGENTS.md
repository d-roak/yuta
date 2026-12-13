# Yuta

Shared engineering rules and workflows for Claude Code and Codex.

- `rules/common/` applies to every task. The installer includes these rules in the managed instructions. Read the files directly if the managed block is missing.
- Read the relevant language rules in `$HARNESS_DIR/rules/` before working in that language. For visual work use `design.md` and, when generating media, `media.md`.
- `skills/` contains procedures. `workflows/` selects them by task. Use the lightest path that covers the risk. Follow the Git permissions in `rules/common/git.md`.
- `templates/` holds repository starters and app verification controls. `hooks/` connects the agent tools to Yuta's guards, formatter and session context.

## Commands

Run Yuta through `yuta <command>`. Use `yuta help` for available commands and `$HARNESS_DIR/docs/getting-started.md` for external tools. `$HARNESS_DIR` refers to the Yuta checkout.

- `yuta gate --worktree` checks uncommitted work. `yuta gate` verifies a clean committed tree and records its push stamp. `yuta hygiene` checks new comments and documentation.
- `yuta quality diff` reports new findings against the merge base. Use `simplify` for the active diff and `maintain` for independent cleanup.
- `yuta verification-skill` creates app-owned controls and a Feature Map. Run them with `yuta verify-app`.
- `yuta memory` stores durable context. Use `correct` to prevent recurring failures.

## Working on Yuta

Only in the Yuta repository, the CLI and automation use Python and the standard library. Run `yuta test` for the regression suite. Yuta's own gate includes it. Keep shipped skills, templates, rules and their existing reference pages consistent.
