import fcntl, json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

WAIT = "--wait" in sys.argv
sys.argv = [a for a in sys.argv if a != "--wait"]
QUEUE = L.state_path("merge-queue.json")

if len(sys.argv) not in (3, 4):
    sys.exit("usage: merge.py <owner/repo> <pr> [--wait]")
repo, pr = sys.argv[1], str(int(sys.argv[2].lstrip("#")))

def app_env():
    env = dict(os.environ)
    try:
        owner = subprocess.run(["gh", "repo", "view", repo, "--json", "owner", "-q", ".owner.login"], capture_output=True, text=True,
                               timeout=60).stdout.strip() or repo.split("/")[0]
        t = subprocess.run(["python3", "-I", L.ops_path("github_app", "token.py"), owner],
                           capture_output=True, text=True, timeout=60).stdout.strip()
        if t:
            env["GH_TOKEN"] = t
    except Exception:
        pass
    return env
ENV = None
def gh(*a, ok=False):
    global ENV
    if ENV is None:
        ENV = app_env()
    p = subprocess.run(("gh",) + a, capture_output=True, text=True, timeout=120, env=ENV)
    if p.returncode and not ok:
        sys.exit("NOT MERGED: gh %s failed: %s" % (" ".join(a[:2]), p.stderr.strip()[:400]))
    return p

def view():
    d = json.loads(gh("pr", "view", pr, "-R", repo, "--json",
                      "state,isDraft,baseRefName,headRefOid,statusCheckRollup,url,mergeable,mergeStateStatus,isCrossRepository,author").stdout)
    if d["state"] != "OPEN":
        sys.exit("NOT MERGED: PR is %s" % d["state"])
    if d.get("isCrossRepository") or (d.get("author") or {}).get("login") not in L.CFG["merge"]["authors"]:
        sys.exit("NOT MERGED: PR comes from a fork or an unapproved author (%s)" % (d.get("author") or {}).get("login"))
    if d["baseRefName"] != "main":
        sys.exit("NOT MERGED: base is %s, not main" % d["baseRefName"])
    return d

def queue(d):
    diff = subprocess.run(["gh", "pr", "diff", pr, "-R", repo], capture_output=True, text=True, timeout=120, env=ENV)
    pid = subprocess.run(["git", "patch-id", "--stable"], input=diff.stdout, capture_output=True, text=True).stdout.split()[:1]
    os.makedirs(os.path.dirname(QUEUE), exist_ok=True)
    with open(QUEUE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        q = json.load(open(QUEUE)) if os.path.exists(QUEUE) else {}
        q["%s#%s" % (repo, pr)] = {"repo": repo, "pr": pr, "head": d["headRefOid"], "patch_id": pid[0] if pid else "", "at": int(time.time())}
        json.dump(q, open(QUEUE + ".tmp", "w"), indent=1)
        os.replace(QUEUE + ".tmp", QUEUE)
    print("QUEUED %s at %s: merges when its checks pass; the owner is told if they fail" % (d["url"], d["headRefOid"][:8]))
    sys.exit(0)

def conflicts():
    print("CONFLICTS: PR #%s conflicts with main. Rebase the branch onto origin/main, resolve (assume the PR adapts to what "
          "main now has), run the repo checks, push with --force-with-lease, then run merge.py again." % pr)
    sys.exit(3)

d = view()
if d["isDraft"]:
    gh("pr", "ready", pr, "-R", repo)
    if not WAIT:
        queue(view())
    time.sleep(45)
    d = view()
for _ in range(6):
    if d["mergeable"] != "UNKNOWN":
        break
    time.sleep(5)
    d = view()
if d["mergeable"] == "CONFLICTING" or d["mergeStateStatus"] == "DIRTY":
    conflicts()
if d["mergeStateStatus"] == "BEHIND":
    p = gh("pr", "update-branch", pr, "-R", repo, ok=True)
    if p.returncode:
        if "conflict" in p.stderr.lower():
            conflicts()
        sys.exit("NOT MERGED: update-branch failed: %s" % p.stderr.strip()[:400])
    print("updated branch onto main")
    if not WAIT:
        time.sleep(5)
        queue(view())
    time.sleep(45)
deadline = time.time() + 1500
while True:
    d = view()
    if d["mergeable"] == "CONFLICTING":
        conflicts()
    states = [(c.get("name") or c.get("context"), c.get("conclusion") or c.get("state") or "") for c in d["statusCheckRollup"] or []]
    bad = [n for n, s in states if s in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE")]
    waiting = [n for n, s in states if s in ("", "PENDING", "EXPECTED", "QUEUED", "IN_PROGRESS")]
    if bad:
        sys.exit("NOT MERGED: failing checks: %s" % ", ".join(bad))
    if not waiting:
        break
    if not WAIT:
        queue(d)
    if time.time() > deadline:
        sys.exit("NOT MERGED: checks still pending: %s" % ", ".join(waiting))
    time.sleep(30)
gh("pr", "merge", pr, "-R", repo, "--squash", "--match-head-commit", d["headRefOid"])
print("MERGED %s (%d checks passed or skipped)" % (d["url"], len(states)))
