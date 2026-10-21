#!/usr/bin/env sh
# Blocks configured production-capable shell adapters before execution.
set -eu

[ -n "${HARNESS_POLICY_FILE:-}" ] || exit 0
HARNESS_DIR="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
command="$(python3 -c '
import json, sys
payload = json.load(sys.stdin)
tool_input = payload.get("tool_input", payload)
value = tool_input.get("command", "")
if not isinstance(value, str):
    raise SystemExit("harness: command must be a string")
print(value)
')"

request="$(HARNESS_POLICY_FILE="$HARNESS_POLICY_FILE" COMMAND="$command" python3 - <<'PY'
import json, os, sys

try:
    policy = json.load(open(os.environ["HARNESS_POLICY_FILE"]))
except (OSError, json.JSONDecodeError) as error:
    raise SystemExit(f"harness: policy unavailable: {error}")

adapters = policy.get("command_adapters", [])
if not isinstance(adapters, list):
    raise SystemExit("harness: policy.command_adapters must be a list")
for adapter in adapters:
    if not isinstance(adapter, dict) or set(adapter) != {"command_prefix", "request"}:
        raise SystemExit("harness: command adapters must contain only command_prefix and request")
    prefix = adapter["command_prefix"]
    if not isinstance(prefix, str) or not prefix:
        raise SystemExit("harness: command adapter command_prefix must be a non-empty string")
    if os.environ["COMMAND"].startswith(prefix):
        print(json.dumps(adapter["request"], separators=(",", ":")))
        break
PY
)"
[ -n "$request" ] || exit 0

result="$(printf '%s' "$request" | "$HARNESS_DIR/bin/production-policy" --policy "$HARNESS_POLICY_FILE")" || {
	echo "harness: blocked production-capable command. Use the typed executor with a valid approval." >&2
	exit 2
}
if printf '%s' "$result" | grep -q '"would_deny": true'; then
	echo "harness: report-only production policy would deny this command" >&2
fi
