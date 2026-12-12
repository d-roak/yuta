#!/usr/bin/env sh
# Blocks shell commands the rules forbid. Reads tool-call JSON on stdin.
set -eu

command="$(python3 -c '
import json, sys
payload = json.load(sys.stdin)
tool_input = payload.get("tool_input", payload)
value = tool_input.get("command", "")
if not isinstance(value, str):
    raise SystemExit("harness: command must be a string")
print(value)
')"
deny() { echo "harness: blocked. $1" >&2; exit 2; }

HD="$(cd "$(dirname "$0")/.." && pwd)"
reason="$(HARNESS_DIR="$HD" COMMAND="$command" python3 - <<'PY'
import os, re, shlex, subprocess

AGENT_BRANCH = re.compile(r"agent/issue-[A-Za-z0-9._-]+")

def own_agent_branches_only(args):
    if any(arg == "-f" or arg.startswith("-f") or arg == "--force" or arg.startswith("--force=") for arg in args):
        return False
    if any(arg in ("--all", "--mirror", "--delete", "-d", "--tags", "--prune") for arg in args):
        return False
    positional = [arg for arg in args if not arg.startswith("-")]
    refspecs = positional[1:]
    if not refspecs:
        branch = subprocess.run(["git", "branch", "--show-current"], capture_output=True, text=True).stdout.strip()
        return bool(AGENT_BRANCH.fullmatch(branch))
    for spec in refspecs:
        src, _, dst = spec.lstrip("+").partition(":")
        if ":" in spec and not src:
            return False
        target = (dst or src).removeprefix("refs/heads/")
        if not AGENT_BRANCH.fullmatch(target):
            return False
    return True

cwd = None
for part in re.split(r"(?:&&|\|\||;|\n)", os.environ["COMMAND"]):
    try:
        words = shlex.split(part)
    except ValueError:
        continue
    if not words:
        continue
    if words[0] == "cd" and len(words) > 1:
        cwd = os.path.join(cwd or os.getcwd(), os.path.expanduser(words[1]))
        continue
    if words[:2] == ["git", "push"]:
        args = words[2:]
        if any(arg == "-f" or arg.startswith("-f") or arg == "--force" or arg.startswith("--force=") or arg.startswith("--force-with-lease") for arg in args):
            if not own_agent_branches_only(args):
                print("No force push. Rebase locally, push a new branch if you must. Exception: --force-with-lease to your own agent/issue-* branch.")
                raise SystemExit
    if words[:2] == ["git", "commit"] and not any(a in ("--amend", "-n", "--no-verify") for a in words[2:]):
        r = subprocess.run([os.environ["HARNESS_DIR"] + "/bin/check-hygiene", "--staged"], capture_output=True, text=True, cwd=cwd)
        if r.returncode == 2:
            print(r.stderr.strip())
            raise SystemExit
    if words[:2] == ["git", "push"] and not any(a in ("--delete", "-d", "--dry-run", "-n", "--tags") for a in words[2:]):
        r = subprocess.run([os.environ["HARNESS_DIR"] + "/bin/check-hygiene"], capture_output=True, text=True, cwd=cwd)
        if r.returncode == 2:
            print(r.stderr.strip())
            raise SystemExit
        r = subprocess.run([os.environ["HARNESS_DIR"] + "/bin/gate", "--check"], capture_output=True, text=True, cwd=cwd)
        if r.returncode:
            print(r.stderr.strip())
            raise SystemExit
    if words[:2] in (["git", "commit"], ["git", "push"]) and "--no-verify" in words[2:]:
        print("--no-verify skips the gate. Fix what the hook complains about.")
        raise SystemExit
    if words[:3] == ["git", "reset", "--hard"] or words[:2] == ["git", "clean"] and any("f" in arg.lstrip("-") for arg in words[2:] if arg.startswith("-")) or words[:3] == ["git", "checkout", "--"] or words[:3] == ["git", "restore", "."]:
        print("Destructive git on the working tree. Ask first.")
        raise SystemExit
    if words[0] == "rm":
        options = [arg for arg in words[1:] if arg.startswith("-")]
        short = "".join(arg[1:] for arg in options if not arg.startswith("--"))
        recursive = "r" in short or "--recursive" in options
        force = "f" in short or "--force" in options
        targets = [arg for arg in words[1:] if not arg.startswith("-") and arg != "--"]
        if recursive and force and any(target in {"/", "~", "$HOME"} or target.startswith(("~/", "$HOME/", "/Users/")) for target in targets):
            print("rm recursively on root or home. Ask first.")
            raise SystemExit
PY
)"
[ -z "$reason" ] || deny "$reason"

if [ -f pnpm-lock.yaml ]; then
	printf '%s\n' "$command" | grep -Eq '(^|[^a-z])(npm|yarn) +(i|install|add|remove|ci)([^a-z]|$)' && deny "This repo uses pnpm."
fi
exit 0
