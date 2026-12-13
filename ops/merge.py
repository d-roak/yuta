import argparse, fcntl, json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

parser = argparse.ArgumentParser(prog="yuta merge")
parser.add_argument("repo")
parser.add_argument("pr", type=lambda value: int(value.removeprefix("#")))
parser.add_argument("--wait", action="store_true")
parser.add_argument("--reviewed", metavar="HEAD", help="approver attests correctness and maintainability for this exact head")
args = parser.parse_args()
repo, pr, WAIT = args.repo, str(args.pr), args.wait
if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", repo) or args.pr <= 0:
    parser.error("expected owner/repo and a positive PR number")
QUEUE = L.state_path("merge-queue.json")
if L.CONFIG_ERROR:
    sys.exit(L.CONFIG_ERROR)
automatic = repo.casefold() in {name.casefold() for name in L.CFG["issues"]["auto_approve_repos"]}

def app_env():
    env = dict(os.environ)
    try:
        owner = subprocess.run(["gh", "repo", "view", repo, "--json", "owner", "-q", ".owner.login"], capture_output=True, text=True,
                               timeout=60).stdout.strip() or repo.split("/")[0]
        t = subprocess.run(L.yuta("github-token", owner),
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
                      "state,isDraft,baseRefName,headRefOid,statusCheckRollup,url,mergeable,mergeStateStatus,isCrossRepository,author,labels").stdout)
    if d["state"] != "OPEN":
        sys.exit("NOT MERGED: PR is %s" % d["state"])
    if d.get("isCrossRepository") or (d.get("author") or {}).get("login") not in L.CFG["merge"]["authors"]:
        sys.exit("NOT MERGED: PR comes from a fork or an unapproved author (%s)" % (d.get("author") or {}).get("login"))
    if d["baseRefName"] != "main":
        sys.exit("NOT MERGED: base is %s, not main" % d["baseRefName"])
    if any(label["name"] == "hold" for label in d["labels"]):
        sys.exit("NOT MERGED: PR is on hold")
    if automatic:
        if repo.casefold() in {name.casefold() for name in L.CFG["issues"]["paused"]}:
            sys.exit("NOT MERGED: repository is paused")
        state = L.state_path("issue-agent.json")
        if os.path.exists(state):
            with open(state) as stream:
                if L.revision_prefix(repo, pr) + d["headRefOid"] in json.load(stream):
                    sys.exit("NOT MERGED: changes requested on this head. Review the revised PR.")
    if (automatic or args.reviewed is not None) and args.reviewed != d["headRefOid"]:
        sys.exit(f"REVIEW REQUIRED for {repo} #{pr} at {d['headRefOid']}. "
                 f"Follow {L.ROOT}/skills/review/SKILL.md as independent approver. "
                 "Pass --reviewed <full reviewed SHA> only after both checks pass. "
                 "If blocked, run yuta changes <repo> <pr> <head> '<file:line and required fix>'.")
    return d

def queue(d):
    diff = subprocess.run(["gh", "pr", "diff", pr, "-R", repo], capture_output=True, text=True, timeout=120, env=ENV)
    pid = subprocess.run(["git", "patch-id", "--stable"], input=diff.stdout, capture_output=True, text=True).stdout.split()[:1]
    os.makedirs(os.path.dirname(QUEUE), exist_ok=True)
    with open(QUEUE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        q = json.load(open(QUEUE)) if os.path.exists(QUEUE) else {}
        q["%s#%s" % (repo, pr)] = {"repo": repo, "pr": pr, "head": d["headRefOid"], "reviewed": args.reviewed, "patch_id": pid[0] if pid else "", "at": int(time.time())}
        json.dump(q, open(QUEUE + ".tmp", "w"), indent=1)
        os.replace(QUEUE + ".tmp", QUEUE)
    print("QUEUED %s at %s: merges when its checks pass; the owner is told if they fail" % (d["url"], d["headRefOid"][:8]))
    sys.exit(0)

def conflicts():
    print("CONFLICTS: PR #%s conflicts with main. Rebase the branch onto origin/main, resolve (assume the PR adapts to what "
          "main now has), run the repo checks, push with --force-with-lease, then run yuta merge again." % pr)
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
    if d["mergeable"] == "CONFLICTING" or d["mergeStateStatus"] == "DIRTY":
        conflicts()
    if d["isDraft"]:
        sys.exit("NOT MERGED: PR is still a draft")
    states = [(c.get("name") or c.get("context"), c.get("conclusion") or c.get("state") or "") for c in d["statusCheckRollup"] or []]
    bad = [n for n, s in states if s in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE")]
    waiting = [n for n, s in states if s not in ("SUCCESS", "NEUTRAL", "SKIPPED")]
    if d["mergeable"] == "UNKNOWN" or d["mergeStateStatus"] == "BEHIND":
        waiting.append("mergeability")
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
