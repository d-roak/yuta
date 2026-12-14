from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from typing import TypedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yuta_lib as L
from identity import BOT, allowed_author, app_env, login, valid_commits
from policy import Decision, Snapshot, approved, ci_state, decide, policy_for

parser = argparse.ArgumentParser(prog="yuta merge")
parser.add_argument("repo")
parser.add_argument("pr", type=lambda value: int(value.removeprefix("#")))
parser.add_argument("--queued-head", help=argparse.SUPPRESS)
parser.add_argument(
    "--reviewed",
    metavar="HEAD",
    help="approver attests correctness and maintainability for this exact head",
)
args = parser.parse_args()
repo, pr = args.repo, str(args.pr)
if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", repo) or args.pr <= 0:
    parser.error("expected owner/repo and a positive PR number")
QUEUE = L.state_path("merge-queue.json")
if L.CONFIG_ERROR:
    sys.exit(L.CONFIG_ERROR)
automatic = repo.casefold() in {
    name.casefold() for name in L.CFG["issues"]["auto_approve_repos"]
}


try:
    policy = policy_for(repo, L.CFG["merge"]["policies"]) if automatic else None
except ValueError as error:
    sys.exit(f"NOT MERGED: {error}")


class PullRequest(TypedDict):
    reviewDecision: str | None
    state: str
    baseRefName: str
    headRefName: str
    headRefOid: str
    isDraft: bool
    isCrossRepository: bool
    mergeable: str
    mergeStateStatus: str
    author: dict[str, str] | None
    labels: list[dict[str, str]]
    statusCheckRollup: list[dict[str, str]] | None
    url: str


try:
    ENV = app_env(repo)
except (ValueError, subprocess.SubprocessError) as error:
    sys.exit(f"NOT MERGED: {error}")


def gh(*a: str) -> subprocess.CompletedProcess[str]:
    try:
        p = subprocess.run(
            ("gh",) + a,
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
            env=ENV,
        )
    except subprocess.TimeoutExpired:
        if args.queued_head and (a[:2] == ("pr", "view") or a[0] == "api"):
            sys.exit(L.MERGE_PENDING)
        sys.exit("NOT MERGED: GitHub operation timed out. Check the PR state.")
    if p.returncode and args.queued_head and (a[:2] == ("pr", "view") or a[0] == "api"):
        print("GitHub PR read failed. Retry on the next queue run.", file=sys.stderr)
        sys.exit(L.MERGE_PENDING)
    if p.returncode:
        sys.exit(
            "NOT MERGED: gh {} failed: {}".format(
                " ".join(a[:2]), p.stderr.strip()[:400]
            )
        )
    return p


def view() -> PullRequest:
    d = json.loads(
        gh(
            "pr",
            "view",
            pr,
            "-R",
            repo,
            "--json",
            "state,isDraft,reviewDecision,baseRefName,headRefName,headRefOid,statusCheckRollup,url,mergeable,mergeStateStatus,isCrossRepository,author,labels",
        ).stdout
    )
    if d["state"] != "OPEN":
        sys.exit("NOT MERGED: PR is {}".format(d["state"]))
    if d["isCrossRepository"] or not allowed_author(
        (d.get("author") or {}).get("login", ""), d["headRefName"].startswith("agent/")
    ):
        sys.exit(
            "NOT MERGED: PR comes from a fork or an unapproved author ({})".format(
                (d.get("author") or {}).get("login")
            )
        )
    if d["baseRefName"] != "main":
        sys.exit("NOT MERGED: base is {}, not main".format(d["baseRefName"]))

    if automatic:
        if repo.casefold() in {name.casefold() for name in L.CFG["issues"]["paused"]}:
            sys.exit("NOT MERGED: repository is paused")
        state = L.state_path("issue-agent.json")
        if os.path.exists(state):
            with open(state) as stream:
                if L.revision_prefix(repo, pr) + d["headRefOid"] in json.load(stream):
                    sys.exit(
                        "NOT MERGED: changes requested on this head. Review the revised PR."
                    )
    return d


def queue(d: PullRequest) -> None:
    if args.queued_head:
        sys.exit(L.MERGE_PENDING)
    os.makedirs(os.path.dirname(QUEUE), exist_ok=True)
    with open(QUEUE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        q = {}
        if os.path.exists(QUEUE):
            with open(QUEUE) as stream:
                q = json.load(stream)
        q[f"{repo}#{pr}"] = {
            "repo": repo,
            "pr": pr,
            "head": d["headRefOid"],
            "reviewed": args.reviewed,
            "automatic": automatic,
            "at": int(time.time()),
        }
        with open(QUEUE + ".tmp", "w") as stream:
            json.dump(q, stream, indent=1)
        os.replace(QUEUE + ".tmp", QUEUE)
    print(f"QUEUED {d['url']} at {d['headRefOid'][:8]}")
    sys.exit(0)


d = view()
head = d["headRefOid"]
current = all(
    expected is None or expected == head
    for expected in (args.queued_head, args.reviewed)
)
held = any(label["name"] == "hold" for label in d["labels"])
ci = ci_state(d["statusCheckRollup"], policy.checks if policy else frozenset())
review_ok = d["reviewDecision"] in (None, "", "APPROVED")
if policy and current and not held and ci != "failing":
    if args.reviewed != head:
        sys.exit(f"REVIEW REQUIRED: pass --reviewed {head} after independent approval")
    pages = json.loads(
        gh(
            "api",
            f"repos/{repo}/pulls/{pr}/reviews?per_page=100",
            "--paginate",
            "--slurp",
        ).stdout
    )
    review_ok = review_ok and approved(
        pages, policy, login((d["author"] or {})["login"]), head
    )
if (
    current
    and review_ok
    and not held
    and ci != "failing"
    and login((d["author"] or {})["login"]) == BOT
):
    commits = json.loads(
        gh(
            "api",
            f"repos/{repo}/pulls/{pr}/commits?per_page=100",
            "--paginate",
            "--slurp",
        ).stdout
    )
    if not valid_commits(commits, head):
        sys.exit(
            "NOT MERGED: every agent commit must use Yuta identity and a single conventional subject"
        )
snapshot = Snapshot(
    current=current,
    held=held,
    approved_head=review_ok,
    draft=d["isDraft"],
    mergeable=d["mergeable"],
    status=d["mergeStateStatus"],
    ci=ci,
)
decision = decide(**snapshot)
with open(L.state_path("review-events.jsonl"), "a", encoding="utf-8") as stream:
    stream.write(
        json.dumps({"input": snapshot, "head": head, "decision": decision.value}) + "\n"
    )
if decision == Decision.BLOCK:
    sys.exit(
        f"NOT MERGED: head current={current}, hold={held}, approval={review_ok}, CI={ci}"
    )
if decision == Decision.CONFLICT:
    print("CONFLICTS: resolve on the PR branch, verify, and request fresh review.")
    sys.exit(3)
if decision == Decision.READY:
    if args.queued_head:
        sys.exit("NOT MERGED: PR returned to draft")
    gh("pr", "ready", pr, "-R", repo)
    queue(d)
if decision == Decision.UPDATE:
    if login((d["author"] or {})["login"]) == BOT:
        sys.exit("NOT MERGED: update the agent branch as Yuta and review the new head.")
    gh("pr", "update-branch", pr, "-R", repo)
    sys.exit("NOT MERGED: branch updated against main. Review the new head.")
if decision == Decision.WAIT:
    queue(d)
if decision != Decision.MERGE:
    sys.exit("NOT MERGED: unexpected state")
gh("pr", "merge", pr, "-R", repo, "--squash", "--match-head-commit", head)
print(f"MERGED {d['url']}")
