from __future__ import annotations

import json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

if len(sys.argv) not in (3, 4) or not sys.argv[2].strip():
    sys.exit("usage: yuta close-fixed <commit on main> <evidence> [<what is left>]")
commit, evidence = sys.argv[1], sys.argv[2].strip()
left = sys.argv[3].strip() if len(sys.argv) == 4 else ""

def run(*cmd: str, check: bool=True) -> subprocess.CompletedProcess[str]:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if check and p.returncode:
        sys.exit("NOT CLOSED: %s failed: %s" % (" ".join(cmd[:3]), p.stderr.strip()[:300]))
    return p

branch = run("git", "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
m = re.fullmatch(r"agent/issue-(\d+)(?:-r\d+)?", branch)
if not m:
    sys.exit("NOT CLOSED: branch %s is not agent/issue-N" % branch)
n = m[1]
run("git", "fetch", "-q", "origin", "main")
if run("git", "status", "--porcelain").stdout.strip():
    sys.exit("NOT CLOSED: uncommitted changes")
for ref, label in (("HEAD", "this branch has its own commits"), (commit, "cited commit is not on origin/main")):
    if run("git", "merge-base", "--is-ancestor", ref, "origin/main", check=False).returncode:
        sys.exit("NOT CLOSED: " + label)
sha = run("git", "rev-parse", commit + "^{commit}").stdout.strip()
issue = json.loads(run("gh", "issue", "view", n, "--json", "state,author,url").stdout)
if issue["author"]["login"] != L.owner():
    sys.exit("NOT CLOSED: issue was not written by the repo owner's account")
if issue["state"] != "OPEN":
    sys.exit("issue #%s is already closed" % n)
note = "Already fixed on main (%s), checked by an agent.\n\n%s" % (sha, evidence)
if left:
    note += "\n\nStill outstanding (not missing code):\n\n" + left
run("gh", "issue", "close", n, "--comment", note)
print("CLOSED %s" % issue["url"])
