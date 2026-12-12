#!/usr/bin/env sh
# The one runnable check. Fails if memory or a guard hook stops doing its job.
set -eu
HARNESS_DIR="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
cd "$HARNESS_DIR"
TMP="$(mktemp -d)"
export HOME="$TMP/home"
export HARNESS_MEMORY_DIR="$TMP/memory"
trap 'rm -rf "$TMP"' EXIT
pass=0; fail=0
ok()   { pass=$((pass+1)); }
bad()  { fail=$((fail+1)); echo "FAIL: $1"; }
blocks() { printf '%s' "$2" | "$1" >/dev/null 2>&1 && bad "$1 allowed: $2" || ok; }
allows() { printf '%s' "$2" | "$1" >/dev/null 2>&1 && ok || bad "$1 blocked: $2"; }

# memory
echo "body" | bin/memory add feedback test-fact "a test fact" >/dev/null
bin/memory list | grep -q 'test-fact.*a test fact' && ok || bad "memory index"
bin/memory show test-fact | grep -q '^type: feedback' && ok || bad "memory show"
echo "x" | bin/memory add bogus slug "d" >/dev/null 2>&1 && bad "memory accepted bad type" || ok
echo "x" | bin/memory add user "Bad Slug" "d" >/dev/null 2>&1 && bad "memory accepted bad slug" || ok
echo "x" | bin/memory add user safe "bad: description" >/dev/null 2>&1 && bad "memory accepted unsafe description" || ok
bin/memory show ../../etc/passwd >/dev/null 2>&1 && bad "memory show accepted traversal" || ok
bin/memory rm ../../sentinel >/dev/null 2>&1 && bad "memory rm accepted traversal" || ok
bin/memory rm absent >/dev/null && ok || bad "memory rm missing scope"
bin/memory rm test-fact; [ -s "$HARNESS_MEMORY_DIR/global/MEMORY.md" ] && bad "memory rm left index" || ok
echo "b" | bin/memory add project repo-fact "repo scoped" --repo >/dev/null
repo_name="$(git rev-parse --git-common-dir | xargs dirname | xargs basename)"
bin/memory context | grep -q "## memory: $repo_name" && ok || bad "memory context in repo"
bin/memory rm repo-fact --repo

sh install.sh codex >/dev/null 2>&1
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if set(d)=={"hooks"} else 1)' "$HOME/.codex/hooks.json" && ok || bad "codex hooks.json has keys besides hooks"
sh install.sh claude >/dev/null 2>&1
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if "permissions" in d else 1)' "$HOME/.claude/settings.json" && ok || bad "claude settings lost permissions defaults"

# guard-bash
G=hooks/guard-bash.sh
blocks $G '{"tool_input":{"command":"git push --force origin feat"}}'
blocks $G '{"tool_input":{"command":"git push -f"}}'
blocks $G '{"tool_input":{"command":"git push --force-with-lease origin feat"}}'
blocks $G '{"tool_input":{"command":"git push --force-with-lease origin main"}}'
blocks $G '{"tool_input":{"command":"git push --force-with-lease origin agent/issue-1 main"}}'
blocks $G '{"tool_input":{"command":"git push --force-with-lease origin :agent/issue-1"}}'
blocks $G '{"tool_input":{"command":"git push --force-with-lease origin HEAD:main"}}'
blocks $G '{"tool_input":{"command":"git push --force-with-lease --all origin"}}'
blocks $G '{"tool_input":{"command":"git push --force origin agent/issue-1"}}'
blocks $G '{"tool_input":{"command":"git push -f origin agent/issue-1"}}'
blocks $G '{"tool_input":{"command":"git push --force --force-with-lease origin agent/issue-1"}}'
blocks $G '{"tool_input":{"command":"git push --force-with-lease"}}'
blocks $G '{"tool_input":{"command":"git commit -m x --no-verify"}}'
blocks $G '{"tool_input":{"command":"git commit -m \\"x\\" --no-verify"}}'
blocks $G '{"tool_input":{"command":"git reset --hard HEAD~1"}}'
blocks $G '{"tool_input":{"command":"rm -rf ~"}}'
blocks $G '{"tool_input":{"command":"rm -fr /"}}'
blocks $G '{"tool_input":{"command":"rm --force --recursive -- /Users/test"}}'
allows $G '{"tool_input":{"command":"rm -rf ./dist"}}'
allows $G '{"tool_input":{"command":"git commit -m \"fix: x\""}}'
allows $G '{"tool_input":{"command":"npm install"}}'   # no pnpm-lock here
d="$(mktemp -d)"; touch "$d/pnpm-lock.yaml"
( cd "$d" && printf '%s' '{"command":"npm install"}' | "$HARNESS_DIR/$G" >/dev/null 2>&1 ) && bad "npm allowed in pnpm repo" || ok
( cd "$d" && printf '%s' '{"command":"pnpm install"}' | "$HARNESS_DIR/$G" >/dev/null 2>&1 ) && ok || bad "pnpm blocked"

# installers preserve user-owned collisions
mkdir -p "$HOME/.config/opencode" "$HOME/.codex"
printf '%s\n' '{"mcpServers":{"blender":{"command":"user-blender"}}}' > "$HOME/.claude.json"
printf '%s\n' '{"mcp":{"blender":{"type":"local","command":["user-blender"]}}}' > "$HOME/.config/opencode/opencode.json"
printf '%s\n' '[mcp_servers.blender]' 'command = "user-blender"' > "$HOME/.codex/config.toml"
mcp/install.sh >/dev/null
python3 - "$HOME" <<'PY' && ok || bad "mcp preserved user collisions"
import json, pathlib, sys
home = pathlib.Path(sys.argv[1])
assert json.loads((home / '.claude.json').read_text())['mcpServers']['blender']['command'] == 'user-blender'
assert json.loads((home / '.config/opencode/opencode.json').read_text())['mcp']['blender']['command'] == ['user-blender']
toml = (home / '.codex/config.toml').read_text()
assert toml.count('[mcp_servers.blender]') == 1 and 'command = "user-blender"' in toml
PY
before="$(cat "$HOME/.claude.json" "$HOME/.config/opencode/opencode.json" "$HOME/.codex/config.toml")"
mcp/install.sh >/dev/null
after="$(cat "$HOME/.claude.json" "$HOME/.config/opencode/opencode.json" "$HOME/.codex/config.toml")"
[ "$before" = "$after" ] && ok || bad "mcp install idempotence"
mkdir -p "$HOME/.agents/skills/plan"
( ./install.sh >/dev/null 2>&1 ) && bad "installer replaced skill directory" || ok
[ ! -e "$HOME/.agents/skills/plan/plan" ] && ok || bad "installer nested skill link"

# target installer
install_home="$(mktemp -d)"
run_install() { HOME="$install_home/$1" ./install.sh "$1"; }
for target in claude codex opencode mcp; do
	run_install "$target" | grep -qx "$target: done" && ok || bad "installer $target output"
done
[ -f "$install_home/claude/.claude/CLAUDE.md" ] && [ ! -e "$install_home/claude/.codex/AGENTS.md" ] && ok || bad "installer claude isolation"
[ -f "$install_home/codex/.codex/AGENTS.md" ] && [ ! -e "$install_home/codex/.claude/CLAUDE.md" ] && ok || bad "installer codex isolation"
[ -f "$install_home/opencode/.config/opencode/AGENTS.md" ] && [ ! -e "$install_home/opencode/.claude/CLAUDE.md" ] && ok || bad "installer opencode isolation"
[ -f "$install_home/mcp/.claude.json" ] && [ ! -e "$install_home/mcp/.claude/CLAUDE.md" ] && ok || bad "installer mcp isolation"
[ ! -e "$install_home/claude/.agents" ] && [ ! -e "$install_home/codex/.agents" ] && [ ! -e "$install_home/opencode/.agents" ] && [ ! -e "$install_home/mcp/.agents" ] && ok || bad "installer target skips shared phase"
invalid_home="$install_home/invalid"
HOME="$invalid_home" ./install.sh unknown >/dev/null 2>&1 && bad "installer accepted unknown target" || ok
[ ! -e "$invalid_home" ] && ok || bad "installer wrote unknown target"
HOME="$invalid_home" ./install.sh claude extra >/dev/null 2>&1 && bad "installer accepted extra argument" || ok
[ ! -e "$invalid_home" ] && ok || bad "installer wrote extra argument"
HOME="$install_home/all" ./install.sh > "$install_home/all.out"
grep -qx 'shared: done' "$install_home/all.out" && grep -qx 'claude: done' "$install_home/all.out" && grep -qx 'codex: done' "$install_home/all.out" && grep -qx 'opencode: done' "$install_home/all.out" && grep -qx 'mcp: done' "$install_home/all.out" && grep -qx 'all: done' "$install_home/all.out" && ok || bad "installer all targets"
[ -L "$install_home/all/.agents/skills/plan" ] && [ -L "$install_home/all/.local/bin/memory" ] && ok || bad "installer shared phase"
all_before="$(find "$install_home/all" -type f -exec shasum {} \; | sort)"
HOME="$install_home/all" ./install.sh >/dev/null
all_after="$(find "$install_home/all" -type f -exec shasum {} \; | sort)"
[ "$all_before" = "$all_after" ] && ok || bad "installer all idempotence"
mcp_home="$install_home/mcp-wrapper"
HOME="$mcp_home" ./install.sh mcp >/dev/null
from_target="$(cat "$mcp_home/.claude.json" "$mcp_home/.codex/config.toml" "$mcp_home/.config/opencode/opencode.json")"
rm -rf "$mcp_home"
HOME="$mcp_home" ./mcp/install.sh >/dev/null
from_wrapper="$(cat "$mcp_home/.claude.json" "$mcp_home/.codex/config.toml" "$mcp_home/.config/opencode/opencode.json")"
[ "$from_target" = "$from_wrapper" ] && ok || bad "mcp compatibility wrapper"
managed_home="$install_home/managed"
mkdir -p "$managed_home/.claude"
printf '%s\n' 'before' '<!-- harness:start -->' 'old' '<!-- harness:end -->' 'after' > "$managed_home/.claude/CLAUDE.md"
HOME="$managed_home" ./install.sh claude >/dev/null
grep -q '^before$' "$managed_home/.claude/CLAUDE.md" && grep -q '^after$' "$managed_home/.claude/CLAUDE.md" && ! grep -q '^old$' "$managed_home/.claude/CLAUDE.md" && ok || bad "installer replaces managed block"
python3 - "$install_home/claude/.claude/settings.json" <<'PY' && ok || bad "installer defaults Claude to auto mode"
import json, pathlib, sys
cfg = json.loads(pathlib.Path(sys.argv[1]).read_text())
assert cfg["permissions"]["defaultMode"] == "auto"
assert cfg["skipAutoPermissionPrompt"] is True
PY
mode_home="$install_home/mode"
mkdir -p "$mode_home/.claude"
printf '%s\n' '{"permissions":{"defaultMode":"plan","allow":["Read(README.md)"]},"skipAutoPermissionPrompt":false}' > "$mode_home/.claude/settings.json"
HOME="$mode_home" ./install.sh claude >/dev/null
python3 - "$mode_home/.claude/settings.json" <<'PY' && ok || bad "installer preserves Claude permission settings"
import json, pathlib, sys
cfg = json.loads(pathlib.Path(sys.argv[1]).read_text())
assert cfg["permissions"] == {"defaultMode": "plan", "allow": ["Read(README.md)"]}
assert cfg["skipAutoPermissionPrompt"] is False
PY
broken_home="$install_home/broken"
mkdir -p "$broken_home/.config/opencode"
printf '{' > "$broken_home/.config/opencode/opencode.json"
HOME="$broken_home" ./install.sh all >/dev/null 2>&1 && bad "installer accepted invalid mcp JSON" || ok
[ -f "$broken_home/.claude/CLAUDE.md" ] && [ -L "$broken_home/.agents/skills/plan" ] && ok || bad "installer leaves earlier writes on later failure"
rm -rf "$install_home"

# proportional workflow policy
python3 - "$HARNESS_DIR" <<'PY' && ok || bad "proportional workflow policy"
import pathlib, sys
root = pathlib.Path(sys.argv[1])
workflow = (root / "rules/common/workflow.md").read_text()
assert "Obvious localized change" in workflow
assert "Targeted check" in workflow
for boundary in ("destructive", "production-facing", "credential/access", "external writes"):
    assert boundary in workflow
assert "every task, no matter how small" not in (root / "skills/verify/SKILL.md").read_text()
assert "any change larger than a one-liner" not in (root / "skills/review/SKILL.md").read_text()
PY

# verification template
fixture="$(mktemp -d)"; git -C "$fixture" init -q
bin/create-verification-skill "$fixture" >/dev/null
node "$fixture/.claude/skills/verify-app/control-app.test.mjs" && ok || bad "verification template"
test -f "$fixture/.claude/skills/verify-app/references/features/example-feature.md" && ok || bad "verification feature map"
grep -q '## Sub-features' "$fixture/.claude/skills/verify-app/references/features/example-feature.md" && grep -q 'multi-surface-journeys.md' "$fixture/.claude/skills/verify-app/references/features/README.md" && ok || bad "verification feature map shape"
mkdir "$fixture/nested"
bin/create-verification-skill "$fixture/nested" >/dev/null 2>&1 && bad "verification generator accepted nested target" || ok
bin/create-verification-skill "$fixture" >/dev/null 2>&1 && bad "verification generator overwrote skill" || ok
rm -rf "$fixture"

# guard-edit
R="$TMP/scratch"
mkdir -p "$R" && cd "$R"
git init -q -b feat/x .
GIT="git -c user.name=t -c user.email=t@t"
$GIT commit -q --allow-empty -m init
git update-ref refs/remotes/origin/main HEAD
GB="$HARNESS_DIR/hooks/guard-bash.sh"
printf '// note\nconst a = 1\n' > a.ts && git add a.ts
blocks $GB '{"tool_input":{"command":"git commit -m x"}}'
printf '// eslint-disable-next-line no-console\nconst a = 1\n' > a.ts && git add a.ts
allows $GB '{"tool_input":{"command":"git commit -m x"}}'
$GIT commit -q -m ok
blocks $GB '{"tool_input":{"command":"git push origin feat/x"}}'
allows $GB '{"tool_input":{"command":"git push origin --delete feat/old"}}'
allows $GB '{"tool_input":{"command":"git push --dry-run origin feat/x"}}'
"$HARNESS_DIR/bin/gate" >/dev/null && ok || bad "gate on a tree with no applicable checks"
allows $GB '{"tool_input":{"command":"git push origin feat/x"}}'
allows $GB '{"tool_input":{"command":"git push github main"}}'
allows $GB '{"tool_input":{"command":"git push --force-with-lease origin agent/issue-408-r2"}}'
allows $GB '{"tool_input":{"command":"git push --force-with-lease=agent/issue-408-r2 origin agent/issue-408-r2"}}'
allows $GB '{"tool_input":{"command":"git push --force-with-lease origin HEAD:agent/issue-12-r3"}}'
allows $GB '{"tool_input":{"command":"git push origin feat/thing"}}'
allows $GB '{"tool_input":{"command":"git push origin main-backup"}}'
mkdir docs && echo x > docs/guide.md && git add docs && $GIT commit -q -m docs
"$HARNESS_DIR/bin/gate" >/dev/null
blocks $GB '{"tool_input":{"command":"git push origin feat/x"}}'
cd "$HARNESS_DIR"

E=hooks/guard-edit.sh
blocks $E '{"tool_input":{"file_path":"/x/app/.env"}}'
blocks $E '{"tool_input":{"file_path":"/x/app/pnpm-lock.yaml"}}'
allows $E '{"tool_input":{"file_path":"/x/app/.env.example"}}'
allows $E '{"tool_input":{"file_path":"/x/app/src/env.ts"}}'
allows $E '{"path":"/x/app/README.md"}'

# yuta cli
Y="$HARNESS_DIR/bin/yuta"
"$Y" version | grep -q '^yuta ' && ok || bad "yuta version"
"$Y" help | grep -q 'usage: yuta' && ok || bad "yuta help"
"$Y" bogus >/dev/null 2>&1 && bad "yuta accepted an unknown command" || ok
export YUTA_CONFIG="$TMP/cfg/config.json"
[ "$("$Y" config path)" = "$YUTA_CONFIG" ] && ok || bad "yuta config path"
"$Y" config init >/dev/null && [ -s "$YUTA_CONFIG" ] && ok || bad "yuta config init"
"$Y" config init >/dev/null 2>&1 && bad "yuta config init overwrote an existing file" || ok
"$Y" config show | grep -q '"owner": "your-github-login"' && ok || bad "yuta config show"
rc=0; "$Y" doctor >/dev/null 2>&1 || rc=$?; [ "$rc" -le 1 ] && ok || bad "yuta doctor crashed"
echo '{bad' > "$TMP/cfg/broken.json"
YUTA_CONFIG="$TMP/cfg/broken.json" "$Y" doctor 2>&1 | grep -q 'config is not valid JSON' && ok || bad "yuta doctor on a broken config"
YH="$install_home/yuta-cli"
HOME="$YH" "$Y" install shared >/dev/null && [ -L "$YH/.local/bin/yuta" ] && ok || bad "yuta install shared"
HOME="$YH" "$Y" install codex --persona >/dev/null && grep -q 'yuta:persona' "$YH/.codex/AGENTS.md" && ok || bad "yuta install --persona"
HOME="$YH" "$Y" install codex >/dev/null && ! grep -q 'yuta:persona' "$YH/.codex/AGENTS.md" && ok || bad "persona stayed after a plain reinstall"
HOME="$YH" "$Y" install nope >/dev/null 2>&1 && bad "yuta install accepted an unknown target" || ok
printf '{"state_dir":"%s/state","owner":"me"}' "$TMP" > "$TMP/cfg/ops.json"
YUTA_CONFIG="$TMP/cfg/ops.json" python3 -I -c "
import sys; sys.path.insert(0, '$HARNESS_DIR/ops')
import yuta_lib as L
assert L.owner() == 'me' and L.state_path('x').startswith('$TMP/state/') and L.get('agents.max_parallel') == 2" && ok || bad "yuta_lib config merge"
YUTA_CONFIG="$TMP/cfg/ops.json" python3 -I "$HARNESS_DIR/ops/approver_scan.py" --dry-run | grep -q '^NOTHING$' && ok || bad "approver scan with no repos"
YUTA_CONFIG="$TMP/cfg/ops.json" python3 -I "$HARNESS_DIR/ops/health.py" | python3 -c 'import json,sys; assert isinstance(json.loads(sys.stdin.read()), dict)' && ok || bad "health output"
YUTA_CONFIG="$TMP/cfg/ops.json" python3 -I "$HARNESS_DIR/ops/merge_queue.py" >/dev/null && ok || bad "merge queue on an empty queue"
unset YUTA_CONFIG

# session-start prints something and never fails
hooks/session-start.sh | grep -q 'harness:' && ok || bad "session-start"

rm -rf "$HARNESS_MEMORY_DIR" "$d"
echo "$pass passed, $fail failed"; [ "$fail" -eq 0 ]
