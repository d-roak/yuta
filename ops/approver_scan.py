from __future__ import annotations

import json, os, re, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L
from identity import allowed_author
from policy import ci_state, policy_for

STATE = L.state_path("approver-seen.json")
CONF = L.CFG["approver"]
REPOS = CONF["repos"]
RECHECK = 6 * 3600

def run(*cmd: str, timeout: int=90) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

def gh_json(*args: str) -> list[dict]:
    p = run("gh", *args)
    if p.returncode:
        raise RuntimeError(p.stderr.strip()[:200])
    return json.loads(p.stdout)

def running_issue_agents() -> set[tuple[str,str]]:
    if not (os.path.exists(L.paseo_bin()) or shutil.which(L.paseo_bin())):
        return set()
    p = subprocess.run([L.paseo_bin(), "ls", "-g", "--json"], capture_output=True, text=True, timeout=60, env=L.paseo_env())
    by_name = {r.split("/")[1]: r for r in REPOS}
    by_name.update(CONF.get("title_aliases", {}))
    out = set()
    for a in json.loads(p.stdout or "[]"):
        if str(a.get("status")).lower() == "running":
            m = re.match(r"issues: (\S+) #(\d+)", a.get("name", ""))
            if m and m.group(1) in by_name:
                out.add((by_name[m.group(1)], m.group(2)))
    return out

def eligible_branch(repo: str,branch: str) -> bool:
    if repo in L.CFG["issues"]["auto_approve_repos"] and re.fullmatch(r"agent/maintain-[0-9]{8}", branch):
        return True
    prefixes = CONF["branch_prefixes"] + CONF["extra_prefixes"].get(repo, [])
    return any(branch.startswith(p) for p in prefixes)

def scan() -> tuple[list[str],dict[str,dict]]:
    seen = json.load(open(STATE)) if os.path.exists(STATE) else {}
    agents = running_issue_agents()
    work, live = [], {}
    for repo in REPOS:
        if repo in L.CFG["issues"]["paused"]:
            continue
        automatic = repo in L.CFG["issues"]["auto_approve_repos"]
        try:
            required = policy_for(repo, L.CFG["merge"]["policies"]).checks if automatic else frozenset()
            prs = gh_json("pr", "list", "-R", repo, "--state", "open", "--limit", "100", "--json",
                          "number,isDraft,baseRefName,headRefName,headRefOid,isCrossRepository,author,labels,mergeable,statusCheckRollup")
        except Exception as err:
            print("scan %s failed: %s" % (repo, err), file=sys.stderr)
            continue
        for d in prs:
            branch = d["headRefName"]
            if d["baseRefName"] != "main" or d["isCrossRepository"] or not allowed_author((d.get("author") or {}).get("login",""), branch.startswith("agent/")):
                continue
            if not eligible_branch(repo, branch) or d["number"] <= CONF["min_pr"].get(repo, 0):
                continue
            key = "%s#%d" % (repo, d["number"])
            ci = ci_state(d["statusCheckRollup"], required)
            held = any(l["name"] == "hold" for l in d["labels"])
            conflict = d["mergeable"] == "CONFLICTING"
            tup = [d["headRefOid"], ci, conflict, held]
            live[key] = {"tuple": tup, "at": (seen.get(key) or {}).get("at", 0)}
            if held or (ci == "pending" and not d["isDraft"]):
                continue
            m = re.match(r"agent/issue-(\d+)", branch)
            if ci == "failing" and m and (repo, m.group(1)) in agents:
                continue
            prev = seen.get(key)
            age = time.time() - prev["at"] if prev else RECHECK
            if prev and prev["tuple"] == tup and age < RECHECK:
                continue
            work.append(key)
            live[key]["at"] = int(time.time())
    return work, live

def save(live: dict[str,dict]) -> None:
    json.dump(live, open(STATE + ".tmp", "w"))
    os.replace(STATE + ".tmp", STATE)

def main() -> None:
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
              "For automatic PRs request revisions with yuta changes. After correctness and maintainability pass, approve that commit on GitHub as the designated independent reviewer. "
              "Then use yuta merge with --reviewed and the full reviewed SHA. Manual PRs need explicit user approval.")
    command = [prompt if arg == "{review}" else arg for arg in CONF["trigger"]]
    p = subprocess.run(command, capture_output=True, text=True, timeout=90,
                       env={**os.environ, "YUTA_REVIEW_PROMPT": prompt})
    if p.returncode == 0:
        save(live)
    print("TRIGGERED %s rc=%s" % (" ".join(work), p.returncode))
    sys.exit(p.returncode)

main()
