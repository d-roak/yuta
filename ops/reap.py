import fcntl, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

PASEO = L.paseo_bin()
DRY = "--dry-run" in sys.argv

def run(*cmd, cwd=None, check=True):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=L.paseo_env(), cwd=cwd)
    if check and p.returncode:
        raise RuntimeError("%s failed: %s" % (" ".join(cmd[:3]), p.stderr.strip()[:300]))
    return p

def js(*cmd, cwd=None):
    return json.loads(run(*cmd, cwd=cwd).stdout)

def git(cwd, *a, check=True):
    return run("git", "-C", cwd, *a, check=check)

def inactive(cwd, branch):
    prs = [p for p in js("gh", "pr", "list", "--state", "all", "--head", branch, "--limit", "20",
                         "--json", "number,state,headRefOid,isCrossRepository", cwd=cwd) if not p["isCrossRepository"]]
    if any(p["state"] == "OPEN" for p in prs):
        return None, "PR open"
    m = re.fullmatch(r"agent/issue-(\d+)", branch)
    closed = [p for p in prs if p["state"] == "CLOSED"]
    if not closed and not (m and js("gh", "issue", "view", m[1], "--json", "state", cwd=cwd)["state"] == "CLOSED"):
        return None, "still active (no merged or closed PR, issue open)"
    if git(cwd, "status", "--porcelain").stdout.strip():
        return None, "unfinished: has uncommitted changes"
    for ref in [p["headRefOid"] for p in closed] + ["origin/main"]:
        if git(cwd, "merge-base", "--is-ancestor", "HEAD", ref, check=False).returncode == 0:
            if closed:
                return {"headRefName": ""}, "PR #%d closed unmerged" % closed[0]["number"]
            return {"headRefName": ""}, "issue #%s closed, no commits of its own" % m[1]
    return None, "unfinished: has commits that exist only here"

def examine(w, agents, merged):
    cwd = w["cwd"]
    if any(a.get("workspaceId") == w["workspaceId"] and str(a.get("status")).lower() not in ("idle", "error", "closed")
           for a in agents):
        return None, "agent still running"
    branch = git(cwd, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch in ("main", "master", "HEAD"):
        return None, "on %s" % branch
    if cwd not in merged:
        merged[cwd] = js("gh", "pr", "list", "--state", "merged", "--head", branch, "--base", "main", "--limit", "20",
                         "--json", "number,headRefName,headRefOid,isCrossRepository,body,url", cwd=cwd)
    prs = [p for p in merged[cwd] if not p["isCrossRepository"]]
    if not prs:
        return inactive(cwd, branch)
    if git(cwd, "status", "--porcelain").stdout.strip():
        return None, "merged, but has uncommitted changes"
    head = git(cwd, "rev-parse", "HEAD").stdout.strip()
    for p in prs:
        if head == p["headRefOid"] or git(cwd, "merge-base", "--is-ancestor", head, p["headRefOid"], check=False).returncode == 0:
            return p, "PR #%d merged" % p["number"]
    return None, "has commits that are not in the merged PR"

def close_issue(cwd, pr):
    m = re.fullmatch(r"agent/issue-(\d+)", pr["headRefName"])
    if not m:
        return ""
    n = m[1]
    if js("gh", "issue", "view", n, "--json", "state", cwd=cwd)["state"] != "OPEN":
        return ", issue #%s already closed" % n
    if DRY:
        return ", would close issue #%s" % n
    left = re.search(r"^#+\s*(?:remaining scope|still open|left out)[^\n]*\n(.*?)(?=^#+\s|\Z)", pr["body"] or "", re.I | re.M | re.S)
    note = "Closed after %s was merged." % pr["url"]
    if left and left[1].strip():
        note += "\n\nNot covered by that PR:\n\n" + left[1].strip()
    run("gh", "issue", "close", n, "--comment", note, cwd=cwd)
    return ", closed issue #%s" % n

def main():
    lock = open(L.state_path("issue-reap.lock"), "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    spaces = [w for w in js(PASEO, "workspace", "ls", "--json")
              if w.get("isolation") == "worktree" and w["cwd"].startswith(L.paseo_home() + "/worktrees/") and os.path.isdir(w["cwd"])]
    merged = {}
    for w in spaces:
        try:
            pr, why = examine(w, js(PASEO, "ls", "--json"), merged)
            name = os.path.basename(w["cwd"])
            if pr is not None:
                why += close_issue(w["cwd"], pr)
            if pr is None:
                if DRY or why.startswith(("merged, but", "has commits", "unfinished")):
                    print("keep %s (%s): %s" % (name, w["project"], why))
                continue
            if DRY:
                print("would archive %s (%s): %s" % (name, w["project"], why))
                continue
            for script in ("preview", "feedback"):
                run(PASEO, "script", "stop", script, "--cwd", w["cwd"], check=False)
            run(PASEO, "workspace", "archive", w["workspaceId"])
            print("archived %s (%s): %s" % (name, w["project"], why))
        except Exception as e:
            print("error %s: %s" % (w.get("cwd"), e))

main()
