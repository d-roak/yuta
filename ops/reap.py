from __future__ import annotations

import fcntl, json, os, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

PASEO = L.paseo_bin()
DRY = "--dry-run" in sys.argv

FETCH_TIMEOUT = float(os.environ.get("YUTA_REAP_FETCH_TIMEOUT", "60"))
FETCHED: dict[str,bool] = {}

def run(*cmd: str,cwd: str|None=None,check: bool=True,timeout: float=600,env: dict[str,str]|None=None) -> subprocess.CompletedProcess[str]:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env=env or L.paseo_env(), cwd=cwd, start_new_session=True)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        raise
    p = subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    if check and p.returncode:
        raise RuntimeError("%s failed: %s" % (" ".join(cmd[:3]), p.stderr.strip()[:300]))
    return p

def js(*cmd: str,cwd: str|None=None) -> list[dict]:
    return json.loads(run(*cmd, cwd=cwd).stdout)

def git(cwd: str,*a: str,check: bool=True,timeout: float=600,env: dict[str,str]|None=None) -> subprocess.CompletedProcess[str]:
    return run("git", "-C", cwd, *a, check=check, timeout=timeout, env=env)

def dirty(cwd: str) -> bool:
    return any(line != "?? .feedback/" for line in git(cwd, "status", "--porcelain", "--untracked-files=normal").stdout.splitlines())

def fetched_main(cwd: str) -> bool:
    key = os.path.realpath(os.path.join(cwd, git(cwd, "rev-parse", "--git-common-dir").stdout.strip()))
    if key not in FETCHED:
        try:
            FETCHED[key] = git(cwd, "fetch", "origin", "main", check=False, timeout=FETCH_TIMEOUT,
                               env={**L.paseo_env(), "GIT_TERMINAL_PROMPT": "0"}).returncode == 0
        except subprocess.TimeoutExpired:
            FETCHED[key] = False
    return FETCHED[key]

def landed_in_main(cwd: str,branch: str) -> bool:
    return (branch.startswith("agent/") and not dirty(cwd) and fetched_main(cwd)
            and git(cwd, "merge-base", "--is-ancestor", "HEAD", "origin/main", check=False).returncode == 0)

def inactive(cwd: str,branch: str,settled: bool) -> tuple[dict|None,str]:
    prs = [p for p in js("gh", "pr", "list", "--state", "all", "--head", branch, "--limit", "20",
                         "--json", "number,state,headRefOid,isCrossRepository", cwd=cwd) if not p["isCrossRepository"]]
    if any(p["state"] == "OPEN" for p in prs):
        return None, "PR open"
    m = L.ISSUE_BRANCH.fullmatch(branch)
    closed = [p for p in prs if p["state"] == "CLOSED"]
    if not closed and not (m and json.loads(run("gh", "issue", "view", m[1], "--json", "state", cwd=cwd).stdout)["state"] == "CLOSED"):
        if settled and landed_in_main(cwd, branch):
            return {"headRefName": ""}, "work already in main"
        return None, "still active (no merged or closed PR, issue open)"
    if dirty(cwd):
        return None, "unfinished: has uncommitted changes"
    for ref in [p["headRefOid"] for p in closed] + ["origin/main"]:
        if git(cwd, "merge-base", "--is-ancestor", "HEAD", ref, check=False).returncode == 0:
            if closed:
                return {"headRefName": ""}, "PR #%d closed unmerged" % closed[0]["number"]
            if not m:
                return None, "unknown branch"
            return {"headRefName": ""}, "issue #%s closed, no commits of its own" % m[1]
    return None, "unfinished: has commits that exist only here"

def examine(w: dict,agents: list[dict],merged: dict[str,list[dict]]) -> tuple[dict|None,str]:
    cwd = w["cwd"]
    if any(a.get("workspaceId") == w["workspaceId"] and str(a.get("status")).lower() not in ("idle", "error", "closed")
           for a in agents):
        return None, "agent still running"
    mine = [a for a in agents if a.get("workspaceId") == w["workspaceId"]]
    settled = not any(str(a.get("status")).lower() != "closed" for a in mine) and (
        any(str(a.get("status")).lower() == "closed" for a in mine) or time.time() - os.stat(cwd).st_mtime > 3600)
    branch = git(cwd, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch in ("main", "master", "HEAD"):
        return None, "on %s" % branch
    if cwd not in merged:
        merged[cwd] = js("gh", "pr", "list", "--state", "merged", "--head", branch, "--base", "main", "--limit", "20",
                         "--json", "number,headRefName,headRefOid,isCrossRepository", cwd=cwd)
    prs = [p for p in merged[cwd] if not p["isCrossRepository"]]
    if not prs:
        return inactive(cwd, branch, settled)
    if dirty(cwd):
        return None, "merged, but has uncommitted changes"
    head = git(cwd, "rev-parse", "HEAD").stdout.strip()
    for p in prs:
        if head == p["headRefOid"] or git(cwd, "merge-base", "--is-ancestor", head, p["headRefOid"], check=False).returncode == 0:
            return p, "PR #%d merged" % p["number"]
    return None, "has commits that are not in the merged PR"

def main() -> None:
    lock = open(L.state_path("issue-reap.lock"), "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    spaces = [w for w in js(PASEO, "workspace", "ls", "--json")
              if w.get("isolation") == "worktree" and w["cwd"].startswith(L.paseo_home() + "/worktrees/") and os.path.isdir(w["cwd"])]
    merged: dict[str,list[dict]] = {}
    for w in spaces:
        try:
            pr, why = examine(w, js(PASEO, "ls", "--json"), merged)
            name = os.path.basename(w["cwd"])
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
