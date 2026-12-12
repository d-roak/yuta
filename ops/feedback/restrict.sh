#!/usr/bin/env bash
set -euo pipefail
export PATH="$(npm prefix -g)/bin:$PATH"; export PASEO_PASSWORD="${PASEO_PASSWORD:-$(cat ~/.paseo/password.txt)}"
S="$(npm root -g)/@getpaseo/cli/node_modules/@getpaseo/server/dist"
allow='browser_list_hosts browser_list_tabs browser_new_tab browser_navigate browser_reload browser_snapshot browser_screenshot browser_wait browser_close_tab browser_back browser_forward browser_hover'
names=$( { grep -rhozP 'registerTool\(\s*"[a-z_]+"' "$S" --include=*.js | tr '\0' '\n' | grep -oP '"\K[a-z_]+(?=")'; printf '%s\n' "$@"; } | sort -u)
deny=$(python3 -I -c 'import json,sys;a=set(sys.argv[1].split());print(json.dumps([t for t in sys.argv[2].split() if t not in a]))' "$allow" "$names")
cur=$(paseo daemon config get agents.providers --json 2>/dev/null || echo '{}')
merged=$(python3 -I -c 'import json,sys
c=json.loads(sys.argv[1] or "{}").get("value") or {}
for p in ("claude","codex","opencode","pi","copilot"):
    c.setdefault(p,{})["paseoTools"]={"disabledTools":json.loads(sys.argv[2])}
print(json.dumps(c))' "$cur" "$deny")
paseo daemon config set agents.providers "$merged" >/dev/null
echo "denied: $(python3 -I -c 'import json,sys;print(len(json.loads(sys.argv[1])))' "$deny")"
