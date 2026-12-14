# Hooks

`yuta install` adds command hooks to `~/.claude/settings.json` for Claude Code and `~/.codex/hooks.json` for Codex. Existing user hooks are preserved. Run `/hooks` in Codex to trust new hooks.

| Command | Event | Behavior |
|---|---|---|
| `yuta hook session-start` | Session start | Prints the memory index and the path to the language rules. |
| `yuta hook guard-bash` | Before a shell command | Directs agent commits, pushes and PR creation through Yuta. The publishing commands verify the gate and commit identities. |
| `yuta hook guard-edit` | Before a file edit | Blocks edits to protected environment files and dependency lockfiles. |
| `yuta hook format` | After a file edit | Runs the relevant formatter if it is available. |

Command hooks read the agent's JSON payload from stdin. Exit status 2 from a pre-tool hook blocks the command and reports the reason on stderr.

```sh
printf '%s' '{"tool_input":{"command":"git push -f"}}' | yuta hook guard-bash
```

Run `yuta test` for the hook and installer regression suite.
