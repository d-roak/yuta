import fcntl, json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L

QUEUE = L.state_path("merge-queue.json")
LOG = L.state_path("merge-queue.log")
MAX_AGE = 6 * 3600
BAD = {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
PENDING = {"", "PENDING", "EXPECTED", "QUEUED", "IN_PROGRESS", "WAITING"}

def run(*cmd, stdin=None, timeout=120):
    return subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=timeout)

def gh_json(*args):
    p = run("gh", *args)
    if p.returncode:
        raise RuntimeError(p.stderr.strip()[:200])
    return json.loads(p.stdout)

def patch_id(repo, pr):
    diff = run("gh", "pr", "diff", pr, "-R", repo).stdout
    out = run("git", "patch-id", "--stable", stdin=diff).stdout.split()
    return out[0] if out else ""

def log(line):
    with open(LOG, "a") as f:
        f.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()), line))

def main():
    if not os.path.exists(QUEUE):
        return []
    notes = []
    with open(QUEUE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        queue = json.load(open(QUEUE))
        keep = {}
        for key, e in queue.items():
            repo, pr = e["repo"], e["pr"]
            try:
                d = gh_json("pr", "view", pr, "-R", repo, "--json", "state,headRefOid,statusCheckRollup,mergeable,mergeStateStatus,labels,url,isDraft")
            except Exception as err:
                keep[key] = e
                log("%s view failed: %s" % (key, err))
                continue
            if d["state"] != "OPEN":
                log("%s %s, dropped" % (key, d["state"].lower()))
                continue
            if any(l["name"] == "hold" for l in d["labels"]):
                notes.append("Queued merge of %s dropped: the PR has the hold label." % d["url"])
                continue
            if d["headRefOid"] != e["head"]:
                if not e.get("reviewed") and e.get("patch_id") and patch_id(repo, pr) == e["patch_id"]:
                    e["head"] = d["headRefOid"]
                else:
                    notes.append("Queued merge of %s dropped: its patch changed after approval, so it needs approving again." % d["url"])
                    continue
            if d["mergeable"] == "CONFLICTING" or d["mergeStateStatus"] == "DIRTY":
                notes.append("Queued merge of %s dropped: conflicts with main, needs a rebase." % d["url"])
                continue
            states = [(c.get("name") or c.get("context"), c.get("conclusion") or c.get("state") or "") for c in d["statusCheckRollup"] or []]
            bad = [n for n, s in states if s in BAD]
            if bad:
                notes.append("Queued merge of %s dropped: failing checks: %s." % (d["url"], ", ".join(bad)))
                continue
            if any(s in PENDING for _, s in states):
                if time.time() - e["at"] > MAX_AGE:
                    notes.append("Queued merge of %s dropped: checks still pending after 6 hours." % d["url"])
                else:
                    keep[key] = e
                continue
            if d["mergeStateStatus"] == "BEHIND":
                p = run("gh", "pr", "update-branch", pr, "-R", repo)
                log("%s update-branch rc=%s" % (key, p.returncode))
                if p.returncode or not e.get("reviewed"):
                    keep[key] = e
                else:
                    notes.append(f"{key} updated against main, awaiting fresh review.")
                continue
            verdict = ["--reviewed", e["reviewed"]] if e.get("reviewed") else []
            p = run(*L.yuta("merge", repo, pr, "--wait", *verdict), timeout=300)
            out = (p.stdout + p.stderr).strip().splitlines()
            tail = out[-1] if out else ""
            log("%s merge rc=%s %s" % (key, p.returncode, tail[:200]))
            if p.returncode:
                notes.append("Queued merge of %s failed: %s" % (d["url"], tail[:200]))
        json.dump(keep, open(QUEUE + ".tmp", "w"), indent=1)
        os.replace(QUEUE + ".tmp", QUEUE)
    return notes

if __name__ == "__main__":
    try:
        notes = main()
    except Exception as err:
        notes = ["merge-queue.py crashed: %s" % str(err)[:200]]
    if notes:
        print("\n".join(notes))
