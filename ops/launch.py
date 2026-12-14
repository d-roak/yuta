import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L
from identity import IDENTITY

HOME = os.path.expanduser("~")
A = L.CFG["agents"]
PASEO = L.paseo_bin()
TRUSTED = L.owner()
repo, n = sys.argv[1], int(sys.argv[2])
branch = sys.argv[3] if len(sys.argv) > 3 else "agent/issue-%d" % n
issue = json.loads(subprocess.run(["gh", "issue", "view", str(n), "-R", repo, "--json", "number,title,body,labels,comments,url,author"],
                                  capture_output=True, text=True, check=True).stdout)
assert issue.pop("author")["login"] == TRUSTED, "issue not by the trusted account"
issue["comments"] = [c["body"] for c in issue["comments"] if c["author"]["login"] == TRUSTED]
issue["labels"] = [l["name"] for l in issue["labels"]]
if os.environ.get("LAUNCH_NOTE"):
    issue["note"] = os.environ["LAUNCH_NOTE"]
text = open(L.ops_path("prompts", "issue.md")).read()
for key, value in (("repo", repo), ("number", str(n)), ("branch", branch), ("home", HOME), ("review_step", L.review_step(repo)), ("ops", L.OPS), ("issue", json.dumps(issue, indent=1))):
    text = text.replace("{%s}" % key, value)
p = subprocess.run([PASEO, "run", "--no-wait", "--json", "--title", "issues: %s #%d" % (repo.split("/")[1], n),
                    "--provider", A["provider"], "--thinking", A["thinking"], "--mode", A["mode"],
                    "--new-workspace", "worktree", "--cwd", L.checkout(repo), "--label", A["label"],
                    *[x for k, v in {**A["env"],**IDENTITY}.items() for x in ("--env", "%s=%s" % (k, L.expand(v)))], text],
                   capture_output=True, text=True, timeout=900, env=L.paseo_env())
print(p.stdout.strip()[:400] or p.stderr.strip()[:400])
sys.exit(p.returncode)
