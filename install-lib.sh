#!/usr/bin/env sh
# Installation module. Entry points set HARNESS_DIR before sourcing this file.
: "${HARNESS_DIR:?HARNESS_DIR must be set}"

START='<!-- harness:start -->'
END='<!-- harness:end -->'

link_skills() {
	mkdir -p "$1"
	for s in "$HARNESS_DIR"/skills/*/; do
		dest="$1/$(basename "$s")"
		if [ -e "$dest" ] && [ ! -L "$dest" ]; then
			echo "skills: refusing to replace existing path: $dest" >&2
			return 1
		fi
		ln -sfn "$s" "$dest"
	done
	echo "skills -> $1"
}

# Replace the managed block in a file, or append it. Everything outside the block is left alone.
write_block() {
	file="$1"; mkdir -p "$(dirname "$file")"; touch "$file"
	tmp="$(mktemp)"
	{
		awk -v s="$START" -v e="$END" '$0==s{skip=1} !skip{print} $0==e{skip=0}' "$file"
		echo "$START"
		echo "<!-- managed by $HARNESS_DIR/install.sh, edits here are overwritten -->"
		sed "s|\$HARNESS_DIR|$HARNESS_DIR|g" "$HARNESS_DIR/AGENTS.md"
		for r in "$HARNESS_DIR"/rules/common/*.md; do echo; cat "$r"; done
		if [ "${YUTA_PERSONA:-}" = 1 ]; then
			echo; echo "<!-- yuta:persona -->"
			for r in SOUL IDENTITY AGENTS; do echo; cat "$HARNESS_DIR/persona/$r.md"; done
		fi
		echo "$END"
	} > "$tmp"
	mv "$tmp" "$file"
	echo "rules  -> $file"
}

# Merge hooks/hooks.json into a settings file. Harness entries (command under HARNESS_DIR) are replaced, everything else kept.
merge_hooks() {
	file="$1"; mkdir -p "$(dirname "$file")"
	[ -s "$file" ] || echo '{}' > "$file"
	HARNESS_DIR="$HARNESS_DIR" python3 - "$file" "${2:-}" <<'PY'
import json, os, sys
path, hd, claude = sys.argv[1], os.environ["HARNESS_DIR"], sys.argv[2] == "claude"
cfg = json.load(open(path))
ours = json.loads(open(f"{hd}/hooks/hooks.json").read().replace("$HARNESS_DIR", hd))["hooks"]
hooks = cfg.setdefault("hooks", {})
if not isinstance(hooks, dict):
    raise SystemExit(f"{path}: hooks must be an object")
for event, entries in ours.items():
    current = hooks.get(event, [])
    if not isinstance(current, list) or any(not isinstance(entry, dict) or not isinstance(entry.get("hooks", []), list) for entry in current):
        raise SystemExit(f"{path}: hooks.{event} must be a list of hook objects")
    owned = [hd] + [p for p in os.environ.get("YUTA_LEGACY_DIRS", "").split(":") if p]
    kept = [entry for entry in current if not any(isinstance(hook, dict) and any(o in hook.get("command", "") for o in owned) for hook in entry["hooks"])]
    hooks[event] = kept + entries
if claude:
    permissions = cfg.setdefault("permissions", {})
    if not isinstance(permissions, dict):
        raise SystemExit(f"{path}: permissions must be an object")
    mode = permissions.setdefault("defaultMode", "auto")
    if mode == "auto":
        cfg.setdefault("skipAutoPermissionPrompt", True)
json.dump(cfg, open(path, "w"), indent=2); open(path, "a").write("\n")
PY
	echo "hooks  -> $file"
}

install_shared() {
	link_skills "$HOME/.agents/skills"
	link_skills "$HOME/.claude/skills"
	link_skills "$HOME/.codex/skills"
	link_skills "$HOME/.config/opencode/skill"

	mkdir -p "$HOME/.local/bin"
	for tool in memory create-verification-skill gate check-hygiene yuta; do ln -sfn "$HARNESS_DIR/bin/$tool" "$HOME/.local/bin/$tool"; done
	echo "tools -> $HOME/.local/bin (make sure ~/.local/bin is on PATH)"
	echo "shared: done"
}

install_claude() {
	write_block "$HOME/.claude/CLAUDE.md"
	merge_hooks "$HOME/.claude/settings.json" claude
	echo "claude: done"
}

install_codex() {
	write_block "$HOME/.codex/AGENTS.md"
	merge_hooks "$HOME/.codex/hooks.json"
	echo "codex: done"
}

install_opencode() {
	write_block "$HOME/.config/opencode/AGENTS.md"
	mkdir -p "$HOME/.config/opencode/plugins"
	sed "s|\$HARNESS_DIR|$HARNESS_DIR|g" "$HARNESS_DIR/hooks/opencode.js" > "$HOME/.config/opencode/plugins/harness.js"
	echo "hooks  -> $HOME/.config/opencode/plugins/harness.js"
	echo "opencode: done"
}

install_mcp() {
	HARNESS_DIR="$HARNESS_DIR" python3 - <<'PY'
import json, os, pathlib, re
hd = os.environ["HARNESS_DIR"]; home = pathlib.Path.home()
servers = json.load(open(f"{hd}/mcp/servers.json"))
MARK = "__harness__"

def load(p):
    p = pathlib.Path(p)
    try: return json.loads(p.read_text()) if p.exists() and p.read_text().strip() else {}
    except json.JSONDecodeError: raise SystemExit(f"{p} is not valid JSON, fix it by hand first")
def save(p, d):
    p = pathlib.Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=2) + "\n")
def claude_entry(s):
    if "command" in s: entry = {"command": s["command"][0], "args": s["command"][1:]}
    else:
        entry = {"type": "http", "url": s["url"]}
        if "bearer_env" in s: entry["headers"] = {"Authorization": "Bearer ${%s}" % s["bearer_env"]}
    entry[MARK] = True
    return entry
def opencode_entry(s):
    if "command" in s: entry = {"type": "local", "command": s["command"], "enabled": True}
    else:
        entry = {"type": "remote", "url": s["url"], "enabled": True}
        if "bearer_env" in s: entry["headers"] = {"Authorization": "Bearer {env:%s}" % s["bearer_env"]}
        if s.get("auth") == "oauth": entry["oauth"] = {}
    entry[MARK] = True
    return entry
def merge(cfg, key, entry):
    entries = cfg.setdefault(key, {})
    for name in [name for name, value in entries.items() if isinstance(value, dict) and value.get(MARK)]:
        del entries[name]
    for name, server in servers.items():
        if name not in entries:
            entries[name] = entry(server)

p = home / ".claude.json"; cfg = load(p); merge(cfg, "mcpServers", claude_entry); save(p, cfg); print("mcp    -> ~/.claude.json")
p = home / ".config/opencode/opencode.json"; cfg = load(p)
cfg.setdefault("$schema", "https://opencode.ai/config.json"); merge(cfg, "mcp", opencode_entry); save(p, cfg); print(f"mcp    -> {p}")
p = home / ".codex/config.toml"; p.parent.mkdir(parents=True, exist_ok=True)
old = p.read_text() if p.exists() else ""
user = re.sub(r"# harness:start.*?# harness:end\n?", "", old, flags=re.S).rstrip("\n")
owned = set(re.findall(r"^\[mcp_servers\.([^]]+)\]", user, flags=re.M))
lines = ["# harness:start (managed by harness/mcp/install.sh)"]
for name, s in servers.items():
    if name in owned:
        print(f"mcp: preserving user-owned Codex server: {name}")
        continue
    lines.append(f"[mcp_servers.{name}]")
    if "command" in s:
        lines.append(f'command = "{s["command"][0]}"'); lines.append("args = " + json.dumps(s["command"][1:]))
    else:
        lines.append(f'url = "{s["url"]}"')
        if "bearer_env" in s: lines.append(f'bearer_token_env_var = "{s["bearer_env"]}"')
    lines.append("enabled = true"); lines.append("")
lines.append("# harness:end")
p.write_text((user + "\n\n" if user else "") + "\n".join(lines) + "\n"); print(f"mcp    -> {p}")
PY
	echo "mcp: higgsfield needs a one-time login (codex mcp login higgsfield / first use in Claude). fal needs FAL_KEY exported."
	echo "mcp: done"
}
