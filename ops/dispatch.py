import fcntl, json, os, re, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

A = L.CFG["agents"]
TRUSTED = L.owner()
REPOS = L.CFG["issues"]["repos"]
RETRY_REPOS = set(L.CFG["issues"]["retry_repos"])
NO_RETRY = set(L.CFG["issues"]["no_retry"])
PAUSED = set(L.CFG["issues"]["paused"])
MAX_OPEN_PRS = A["max_open_prs"]
MAX_PARALLEL = A["max_parallel"]
MIN_WEEKLY_LEFT = A["min_weekly_left"]
MIN_SESSION_LEFT = A["min_session_left"]
MIN_MEM_MB, MIN_DISK_GB = A["min_mem_mb"], A["min_disk_gb"]
PREVIEW_GRACE = 3600 - 120
SKIP_LABELS = set(A["skip_labels"])
HOME = os.path.expanduser("~")
STATE = L.state_path("issue-agent.json")
PASEO = L.paseo_bin()

def run(*cmd, timeout=120):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=L.paseo_env())
    if p.returncode:
        raise RuntimeError("%s failed: %s" % (" ".join(cmd[:3]), p.stderr.strip()[:300]))
    return p.stdout

def js(*cmd):
    return json.loads(run(*cmd))

def load():
    return json.load(open(STATE)) if os.path.exists(STATE) else {}

def save(state):
    json.dump(state, open(STATE + ".tmp", "w"), indent=1)
    os.replace(STATE + ".tmp", STATE)

def blocker(state, dry):
    busy = [a for a in js(PASEO, "ls", "--json") if str(a.get("status")).lower() not in ("idle", "error", "closed")]
    if len(busy) >= MAX_PARALLEL:
        return "%d agents already running: %s" % (len(busy), ", ".join("%s (%s)" % (a.get("name"), a.get("status")) for a in busy))
    free = next(int(l.split()[1]) // 1024 for l in open("/proc/meminfo") if l.startswith("MemAvailable"))
    if free < MIN_MEM_MB:
        since = state.setdefault("mem_blocked_since", time.time())
        if not dry and time.time() - since >= PREVIEW_GRACE:
            for w in js(PASEO, "workspace", "ls", "--json"):
                if os.path.isdir(w["cwd"]):
                    subprocess.run([PASEO, "script", "stop", "preview", "--cwd", w["cwd"]], capture_output=True, timeout=60,
                                   env=L.paseo_env())
            state.pop("mem_blocked_since")
            save(state)
            return "only %d MB memory free; stopped previews, will retry next check" % free
        if not dry:
            save(state)
        return "only %d MB memory free" % free
    if state.pop("mem_blocked_since", None) and not dry:
        save(state)
    if shutil.disk_usage(HOME).free < MIN_DISK_GB * 1e9:
        return "under %d GB disk free" % MIN_DISK_GB
    reports = js(PASEO, "usage", "--refresh", "--json")
    windows = {w["id"]: w for r in reports if r.get("sourceId") == "codex" and r["report"].get("status") == "available"
               for w in r["report"].get("windows", [])}
    if "weekly" not in windows:
        return "Codex weekly quota unknown"
    for key, floor in (("weekly", MIN_WEEKLY_LEFT), ("five_hour", MIN_SESSION_LEFT)):
        if key in windows and windows[key].get("remainingPct", 0) < floor:
            return "Codex %s quota at %s%% left (floor %s%%)" % (key, windows[key].get("remainingPct"), floor)

def checkout_ready(repo):
    path = L.checkout(repo)
    return subprocess.run(["git", "-C", path, "rev-parse", "--verify", "-q", "HEAD"], capture_output=True).returncode == 0

def candidate(repo, state):
    if repo in PAUSED:
        return None
    if not checkout_ready(repo):
        print("skip %s: no usable local checkout" % repo)
        return None
    prs = js("gh", "pr", "list", "-R", repo, "--state", "all", "--limit", "500", "--json", "headRefName,state")
    if sum(p["state"] == "OPEN" for p in prs) >= MAX_OPEN_PRS:
        return None
    tried = {p["headRefName"] for p in prs}
    open_heads = {p["headRefName"] for p in prs if p["state"] == "OPEN"}
    issues = js("gh", "issue", "list", "-R", repo, "--state", "open", "--author", TRUSTED, "--limit", "500",
                "--json", "number,labels,author,body")
    open_nums = {i["number"] for i in js("gh", "issue", "list", "-R", repo, "--state", "open", "--limit", "1000", "--json", "number")}
    ready = []
    for i in issues:
        labels = {l["name"] for l in i["labels"]}
        n = i["number"]
        if i["author"]["login"] != TRUSTED or labels & SKIP_LABELS:
            continue
        m = re.search(r"Depends on:\s*(.+)", i.get("body") or "")
        if m and any(int(d) in open_nums for d in re.findall(r"#(\d+)", m.group(1))):
            continue
        key, branch = "%s#%d" % (repo, n), "agent/issue-%d" % n
        if key in state or branch in tried:
            rust = "rust" in labels
            if not rust:
                if repo not in RETRY_REPOS or key in NO_RETRY:
                    continue
                if not any(p["state"] == "MERGED" and p["headRefName"].startswith("agent/issue-%d" % n) for p in prs):
                    continue
            if any(h.startswith("agent/issue-%d" % n) for h in open_heads):
                continue
            k = 2
            while "%s@r%d" % (key, k) in state:
                k += 1
            if k > (12 if rust else 4):
                continue
            last = state.get(key if k == 2 else "%s@r%d" % (key, k - 1), "")
            try:
                if time.time() - time.mktime(time.strptime(last, "%Y-%m-%dT%H:%MZ")) + time.timezone < 600:
                    continue
            except ValueError:
                pass
            key, branch = "%s@r%d" % (key, k), "agent/issue-%d-r%d" % (n, k)
        priority = next((k for k, name in enumerate(("P0", "P1", "P2", "P3")) if name in labels), 4)
        ready.append((priority, "bug" not in labels, n, branch, key))
    return min(ready)[2:] if ready else None

def main(args):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    lock = open(STATE + ".lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    state = load()
    if args[:1] == ["--release"]:
        print("released" if state.pop(args[1], None) else "not claimed")
        return save(state)
    dry = "--dry-run" in args
    why = blocker(state, dry)
    if why:
        print("skip:", why)
        if not dry:
            return
    served = lambda r: max([v for k, v in state.items() if k.startswith(r + "#") and v[:1].isdigit()], default="")
    for repo in sorted(REPOS, key=served):
        try:
            pick = candidate(repo, state)
        except Exception as e:
            print("skip %s: %s" % (repo, e))
            continue
        if pick is None:
            continue
        n, branch, key = pick
        if dry:
            print("would start %s#%d on %s" % (repo, n, branch))
            return
        issue = js("gh", "issue", "view", str(n), "-R", repo, "--json", "number,title,body,labels,comments,url,author")
        if issue.pop("author")["login"] != TRUSTED:
            continue
        issue["comments"] = [c["body"] for c in issue["comments"] if c["author"]["login"] == TRUSTED]
        issue["labels"] = [l["name"] for l in issue["labels"]]
        text = open(L.ops_path("prompts", "issue.md")).read()
        if "@r" in key:
            issue["note"] = ("Earlier pull requests for this issue were merged or closed and the issue is still open: read origin/main, "
                             "the closed/merged PRs (gh pr list --search 'issue-%d') and the issue's owner-decision notes, then deliver the "
                             "next self-contained slice of what is still missing; reuse good work from earlier agent/issue-%d* branches." % (n, n))
        for k_, v_ in (("repo", repo), ("number", str(n)), ("branch", branch), ("home", HOME), ("review_step", L.review_step(repo)), ("ops", L.OPS),
                       ("issue", json.dumps(issue, indent=1))):
            text = text.replace("{%s}" % k_, v_)
        state[key] = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
        save(state)
        try:
            out = run(PASEO, "run", "--no-wait", "--json", "--title", "issues: %s #%d" % (repo.split("/")[1], n),
                      "--provider", A["provider"], "--thinking", A["thinking"], "--mode", A["mode"],
                      "--new-workspace", "worktree", "--cwd", L.checkout(repo), "--label", A["label"],
                      *[x for k, v in A["env"].items() for x in ("--env", "%s=%s" % (k, L.expand(v)))], text, timeout=900)
        except Exception:
            state.pop(key)
            save(state)
            raise
        print("started", key, out.strip()[:300])
        return
    print("skip: no eligible open issue")

try:
    main(sys.argv[1:])
except Exception as e:
    sys.exit("dispatch error: %s" % e)
