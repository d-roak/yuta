# Getting started

## Install

```sh
git clone git@github.com:d-roak/yuta.git ~/code/yuta
~/code/yuta/bin/yuta install
```

With no targets, `yuta install` links shared skills and the `yuta` executable, then configures Claude Code and Codex. Add `~/.local/bin` to your `PATH` to run `yuta` from any directory.

Install the shared skills and one agent's rules and hooks.

```sh
~/code/yuta/bin/yuta install claude
~/code/yuta/bin/yuta install codex
```

Run `yuta install shared` for the executable and shared skills. Add `--persona` to install the persona with the selected agent rules.

What `all` does:

| Piece | Where it lands |
|---|---|
| skills | symlinks in `~/.agents/skills`, `~/.codex/skills`, and `~/.claude/skills` |
| `AGENTS.md` + `rules/common` | a managed block in `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` |
| hooks | `~/.claude/settings.json` and `~/.codex/hooks.json`. See [hooks.md](hooks.md). |
| CLI | `~/.local/bin/yuta` |

Yuta stores its instructions between `<!-- harness:start -->` and `<!-- harness:end -->`. It preserves instructions outside that block and stops if an existing skill directory conflicts with a link.

Re-run `yuta install` after upgrading. It removes the old Yuta-managed MCP entries from the selected agents and retires the old command symlinks in `~/.local/bin`. It preserves your own server entries and executables. Update commands in your scripts or schedules to use `yuta memory`, `yuta gate`, `yuta hygiene`, or `yuta verification-skill`.

For an app with existing verification handlers, keep its config and Feature Map and port the handlers to `control-app.py` before running `yuta verify-app`.

## External CLIs

Install the tools required for your work and run `yuta doctor` to check which commands are on your path.

| Task | Setup and commands |
|---|---|
| Browser interaction | Install `@playwright/cli` with `pnpm add -g @playwright/cli`, then run `playwright-cli install-browser`. Use `playwright-cli open <url>`, `snapshot`, `screenshot`, `console`, and `requests`. Use `tracing-start` and `tracing-stop` to capture a trace. [Playwright CLI installation](https://playwright.dev/agent-cli/installation) |
| Web performance | Install Chrome and Node 22 or later. Run `pnpm dlx lighthouse <url> --output=json --output-path=report.json --save-assets` to save the report, trace, and DevTools log. [Lighthouse CLI options](https://github.com/GoogleChrome/lighthouse#cli-options) |
| Blender | Install Blender and add its executable to your path. Run `blender --background scene.blend --python-exit-code 1 --python scene.py` to edit or render an existing scene with a Python script. [Blender command-line arguments](https://docs.blender.org/manual/en/4.2/advanced/command_line/arguments.html) |
| Higgsfield | Install `@higgsfield/cli` with `pnpm add -g @higgsfield/cli`. Run `higgsfield auth login`, then `higgsfield model list` and `higgsfield generate create --help`. [Higgsfield CLI](https://github.com/higgsfield-ai/cli) |
| fal | Install `genmedia` from its releases and supply `FAL_KEY` in the environment. Use `genmedia models <query> --json`, `genmedia schema <endpoint> --json`, and `genmedia run <endpoint> --help`. [fal genmedia guide](https://fal.ai/learn/devs/genmedia-cli-guide), [genmedia releases](https://github.com/fal-ai-community/genmedia-cli/releases) |

## Wire a repo

1. Copy `templates/AGENTS.md` to the repo root. Fill in the gate command and the traps. Delete the placeholders you have nothing for.
2. Pick a CI template from `templates/github/` into `.github/workflows/ci.yml`.
3. Make sure the gate passes on a clean checkout before the first agent session.

## Check Yuta changes

Install uv for the pinned Ruff and mypy checks in `.agents/gate`. JavaScript and TypeScript analysis needs Node and either a local TypeScript package or a `tsc` executable from the TypeScript package on PATH. The CI job uses TypeScript 5.9.3. Run `yuta gate --worktree` before committing.

## Create requested GitHub issues

For an explicit interactive request, use the user’s signed-in GitHub CLI account. Check the login with `gh api user --jq .login` and confirm the target with `gh repo view OWNER/REPO --json nameWithOwner,hasIssuesEnabled`. Use `gh issue create --repo OWNER/REPO --title "…" --body-file PATH` or the GitHub API through `gh` for linked sub-issues. Verify each returned URL. If a request times out, check for an existing issue before retrying. Keep automation on its configured identity.

## Publish agent work

Use `yuta commit -m "<subject>"` for staged changes. Git records `Yuta <yuta@droak.sh>` as both author and committer. The command leaves personal Git settings alone. Run `yuta gate`, then `yuta push` and `yuta pr --title "<subject>" --body "<evidence>"` when authorized. Fetch `origin/main` before starting.

Yuta checks each agent commit on push, PR creation and merge. A branch can contain both Yuta commits and commits from `droak-yuta[bot] <365540166+droak-yuta[bot]@users.noreply.github.com>`. Each commit must use the same identity for author and committer and have a one-line Conventional Commit subject.

Pushes and pull requests require the droak-yuta GitHub App on the target repository. The configured `github_app.config_dir` defaults to `~/.config/yuta-github-app`. It needs `app.json` with `{"id":6084119}` and the matching `private-key.pem`. Keep both outside repositories. Pushes use HTTPS even for SSH origins. GitHub controls account attribution and metadata for server-created squash commits.

## Configure automatic review

For each repository in `issues.auto_approve_repos`, set `merge.policies[owner/repo]` in your local config. See `config/yuta.example.json`. Include `droak-yuta[bot]` in `merge.authors`. List exact GitHub check names in `checks` and independent GitHub logins in `reviewers`. Include the repository in `approver.repos` and configure its trigger for unattended scans. Run `yuta doctor` and `yuta scan --dry-run` before enabling the schedule.

Give the reviewer a GitHub identity separate from the PR author. Keep reviewer credentials out of worker sessions. Require the same checks and fresh approvals in GitHub branch protection to cover other merge paths and changes between the final read and merge. Yuta checks names locally. Configure trusted check sources on GitHub.

The approver records approval on the reviewed commit and runs `yuta merge owner/repo 123 --reviewed <full-sha>`. Missing or skipped required checks leave the PR pending. The queue rechecks the head, reviews and checks before merging. Review queued PRs again after upgrading from a version that did not record approval mode. Replay recorded decisions offline with `yuta eval replay ~/.local/state/yuta/review-events.jsonl` or use the configured state directory.

## First session

The session-start hook prints your memory index. The agent reads `AGENTS.md`, then the language rule for whatever it touches first. From there:

- major, redesign, architectural, or materially ambiguous request: `plan`
- obvious localized request: `implement`, then one targeted check
- something broken: `debug`, then focused regression proof when localized
- substantive or risk-bearing work: `review`, then full `verify`
- app runtime lacks repeatable controls: `verification`
- on your instruction only: `ship`
- anything a person will look at or read: `design`, `copy`, `imagegen`

Prefix a request with `/goal` for unattended execution. The agent selects safe assumptions, then plans when needed, implements, reviews, and verifies without waiting. It pauses for missing access, unsafe ambiguity, destructive or irreversible work, production actions, credential or access changes, external writes, and the explicit git actions in `rules/common/git.md`.

Existing installs: re-run `~/code/yuta/bin/yuta install claude`. New Claude settings default to auto permission mode without its routine prompt; an existing permission mode is preserved.

## Uninstall

Remove the managed rules blocks, the Yuta hook entries, the skill links to this checkout, and the `~/.local/bin/yuta` symlink.
