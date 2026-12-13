from __future__ import annotations

import json, os, shutil, sys

HOME = os.path.expanduser("~")
OPS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(OPS)

DEFAULTS = {
    "owner": "",
    "state_dir": "~/.local/state/yuta",
    "repos_dir": "~/repos",
    "paseo": {"bin": "", "password_file": "~/.paseo/password.txt", "home": "~/.paseo", "host": "127.0.0.1", "port": 6767, "public_host": "127.0.0.1"},
    "preview": {"default_mb": 800, "repo_mb": {}},
    "agents": {
        "provider": "codex/gpt-6.2-sol",
        "thinking": "medium",
        "mode": "auto-review",
        "label": "yuta=issue-fixer",
        "env": {},
        "max_parallel": 2,
        "max_open_prs": 20,
        "min_mem_mb": 1500,
        "min_disk_gb": 15,
        "min_weekly_left": 2,
        "min_session_left": 30,
        "skip_labels": ["epic", "proposal", "prd", "no-agent"],
    },
    "issues": {"repos": [], "retry_repos": [], "no_retry": [], "paused": [], "checkouts": {}, "auto_approve_repos": []},
    "merge": {"authors": []},
    "approver": {"repos": [], "branch_prefixes": ["agent/issue-"], "min_pr": {}, "extra_prefixes": {}, "title_aliases": {}, "trigger": [], "busy": []},
    "health": {"url": "", "disk_percent": 88, "commands": []},
    "github_app": {"config_dir": "~/.config/yuta-github-app", "cache_dir": "~/.cache/yuta-github-app"},
}

def config_path():
    explicit = os.environ.get("YUTA_CONFIG")
    if explicit:
        return os.path.expanduser(explicit)
    return os.path.join(os.environ.get("XDG_CONFIG_HOME", HOME + "/.config"), "yuta", "config.json")

def _merge(base, extra):
    out = dict(base)
    for k, v in extra.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out

def load():
    path = config_path()
    if not os.path.exists(path):
        return DEFAULTS
    with open(path) as f:
        return _merge(DEFAULTS, json.load(f))

CONFIG_ERROR = None
try:
    CFG = load()
except ValueError as err:
    CONFIG_ERROR = str(err)
    CFG = DEFAULTS

def expand(p):
    return os.path.expanduser(os.path.expandvars(p))

def get(dotted, default=None):
    node = CFG
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node

def owner():
    return CFG["owner"]

def state_path(name):
    d = expand(CFG["state_dir"])
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)

def checkout(repo):
    return os.path.join(expand(CFG["repos_dir"]), CFG["issues"]["checkouts"].get(repo, repo))

def paseo_bin():
    return CFG["paseo"]["bin"] and expand(CFG["paseo"]["bin"]) or shutil.which("paseo") or HOME + "/.npm-global/bin/paseo"

def paseo_password():
    path = expand(CFG["paseo"]["password_file"])
    return open(path).read().strip() if os.path.exists(path) else ""

def paseo_env():
    env = dict(os.environ)
    password = paseo_password()
    if password:
        env["PASEO_PASSWORD"] = password
    env["PATH"] = os.path.dirname(paseo_bin()) + ":" + env.get("PATH", "")
    return env

def paseo_home():
    return expand(CFG["paseo"]["home"])

def ops_path(*parts):
    return os.path.join(OPS, *parts)

def yuta(*args: str) -> list[str]:
    return [sys.executable, "-I", os.path.join(ROOT, "bin", "yuta"), *args]

REVIEW_PAGE = "Build the PR review page from {ops}/prompts/feedback.md, run the feedback helper, open the tabs, and end your turn with the verdict, URLs and reply codes."
SUMMARY = ("End your turn with the PR link and a three-line summary (what changed, local gate result, what is left out); the approver merges this repo's PRs. "
           "If the change is user-visible UI, build the review page first (see {ops}/prompts/feedback.md).")

def review_step(repo):
    return (SUMMARY if repo in CFG["issues"]["auto_approve_repos"] else REVIEW_PAGE).replace("{ops}", OPS)


def revision_prefix(repo: str, number: str) -> str:
    return f"{repo.casefold()}#changes-{number}-"
