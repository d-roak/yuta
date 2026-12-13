import json, os, re, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

STATE = L.state_path("approver-seen.json")
CONF = L.CFG["approver"]
REPOS = CONF["repos"]
AUTHORS = set(L.CFG["merge"]["authors"])
BAD = {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
RECHECK = 6 * 3600

def run(*cmd, timeout=90):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

def gh_json(*args):
    p = run("gh", *args)
    if p.returncode:
        raise RuntimeError(p.stderr.strip()[:200])
    return json.loads(p.stdout)

def ci_state(rollup):
    states = [(c.get("conclusion") or c.get("state") or c.get("status") or "").upper() for c in rollup or []]
    if any(s in BAD for s in states):
        return "failing"
    if any(s in ("", "PENDING", "EXPECTED", "QUEUED", "IN_PROGRESS", "WAITING") for s in states):
        return "pending"
    return "green"

def hold_is_current(repo, pr, head):
    events = gh_json("api", "repos/%s/issues/%s/events" % (repo, pr), "--paginate")
    stamps = [e["created_at"] for e in events if e.get("event") == "labeled" and (e.get("label") or {}).get("name") == "hold"]
    if not stamps:
        return True
    commit = gh_json("api", "repos/%s/commits/%s" % (repo, head))
    return commit["commit"]["committer"]["date"] <= max(stamps)

def running_issue_agents():
    if not (os.path.exists(L.paseo_bin()) or shutil.which(L.paseo_bin())):
        return set()
    p = subprocess.run([L.paseo_bin(), "ls", "-g", "--json"], capture_output=True, text=True, timeout=60, env=L.paseo_env())
    by_name = {r.split("/")[1]: r for r in REPOS}
    by_name.update(CONF.get("title_aliases", {}))
    out = set()
    for a in json.loads(p.stdout or "[]"):
        if str(a.get("status")).lower() in ("running", "idle"):
            m = re.match(r"issues: (\S+) #(\d+)", a.get("name", ""))
            if m and m.group(1) in by_name:
                out.add((by_name[m.group(1)], m.group(2)))
    return out

def eligible_branch(repo, branch):
    if repo in L.CFG["issues"]["auto_approve_repos"] and re.fullmatch(r"agent/maintain-[0-9]{8}", branch):
        return True
    prefixes = CONF["branch_prefixes"] + CONF["extra_prefixes"].get(repo, [])
    return any(branch.startswith(p) for p in prefixes)

def scan():
    seen = json.load(open(STATE)) if os.path.exists(STATE) else {}
    agents = running_issue_agents()
    work, live = [], {}
    for repo in REPOS:
        if repo in L.CFG["issues"]["paused"]:
            continue
        try:
            prs = gh_json("pr", "list", "-R", repo, "--state", "open", "--limit", "100", "--json",
                          "number,baseRefName,headRefName,headRefOid,isCrossRepository,author,labels,mergeable,statusCheckRollup")
        except Exception as err:
            print("scan %s failed: %s" % (repo, err), file=sys.stderr)
            continue
        for d in prs:
            branch = d["headRefName"]
            if d["baseRefName"] != "main" or d["isCrossRepository"] or (d.get("author") or {}).get("login") not in AUTHORS:
                continue
            if not eligible_branch(repo, branch) or d["number"] <= CONF["min_pr"].get(repo, 0):
                continue
            key = "%s#%d" % (repo, d["number"])
            ci = ci_state(d["statusCheckRollup"])
            held = any(l["name"] == "hold" for l in d["labels"])
            conflict = d["mergeable"] == "CONFLICTING"
            tup = [d["headRefOid"], ci, conflict, held]
            live[key] = {"tuple": tup, "at": (seen.get(key) or {}).get("at", 0)}
            if ci == "pending":
                continue
            if held and hold_is_current(repo, d["number"], d["headRefOid"]):
                continue
            m = re.match(r"agent/issue-(\d+)", branch)
            if ci == "failing" and m and (repo, m.group(1)) in agents:
                continue
            prev = seen.get(key)
            age = time.time() - prev["at"] if prev else None
            if prev and prev["tuple"] == tup and age < (RECHECK if ci == "green" and not conflict else 10 ** 9):
                continue
            work.append(key)
            live[key]["at"] = int(time.time())
    return work, live

def save(live):
    json.dump(live, open(STATE + ".tmp", "w"))
    os.replace(STATE + ".tmp", STATE)

def main():
    work, live = scan()
    dry = "--dry-run" in sys.argv
    if not work:
        if not dry:
            save(live)
        print("NOTHING")
        return
    if dry or "--trigger" not in sys.argv or not CONF["trigger"]:
        print("WORK " + " ".join(work))
        return
    if CONF["busy"] and run(*CONF["busy"]).returncode == 0:
        print("WORK (approver busy, retry next scan) " + " ".join(work))
        return
    targets = [f"{key} at {live[key]['tuple'][0]}" for key in work]
    prompt = (f"Review {', '.join(targets)} independently. Read {L.ROOT}/skills/review/SKILL.md. "
              "Confirm the exact head before acting. Respect repository approval rules and holds. "
              "For authorized automatic PRs use yuta changes for blockers or yuta merge with --reviewed "
              "and the full reviewed SHA after both correctness and maintainability pass.")
    command = [prompt if arg == "{review}" else arg for arg in CONF["trigger"]]
    p = subprocess.run(command, capture_output=True, text=True, timeout=90,
                       env={**os.environ, "YUTA_REVIEW_PROMPT": prompt})
    if p.returncode == 0:
        save(live)
    print("TRIGGERED %s rc=%s" % (" ".join(work), p.returncode))
    sys.exit(p.returncode)

main()
