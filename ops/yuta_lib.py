from __future__ import annotations

import json, os, re, shutil, sys

HOME = os.path.expanduser("~")
OPS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(OPS)

MERGE_PENDING = 4

ISSUE_BRANCH = re.compile(r"agent/issue-(\d+)(?:-r?\d+)?")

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
        "max_revision_rounds": 4,
        "min_mem_mb": 1500,
        "min_disk_gb": 15,
        "min_weekly_left": 2,
        "min_session_left": 30,
        "skip_labels": ["epic", "proposal", "prd", "no-agent"],
    },
    "issues": {"repos": [], "retry_repos": [], "no_retry": [], "paused": [], "checkouts": {}, "auto_approve_repos": []},
    "merge": {"authors": [], "policies": {}},
    "approver": {"repos": [], "branch_prefixes": ["agent/issue-"], "min_pr": {}, "extra_prefixes": {}, "title_aliases": {}, "trigger": [], "busy": []},
    "health": {"url": "", "disk_percent": 88, "commands": []},
    "github_app": {"config_dir": "~/.config/yuta-github-app", "cache_dir": "~/.cache/yuta-github-app"},
}

def config_path() -> str:
    explicit = os.environ.get("YUTA_CONFIG")
    if explicit:
        return os.path.expanduser(explicit)
    return os.path.join(os.environ.get("XDG_CONFIG_HOME", HOME + "/.config"), "yuta", "config.json")

def _merge(base: dict,extra: dict) -> dict:
    out = dict(base)
    for k, v in extra.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out

def load() -> dict:
    path = config_path()
    if not os.path.exists(path):
        return DEFAULTS
    with open(path) as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("expected a configuration object")
    config = _merge(DEFAULTS, data)
    for section, field in (("issues", "auto_approve_repos"), ("issues", "paused"), ("merge", "authors")):
        if not isinstance(config[section], dict):
            raise ValueError(f"expected a {section} configuration object")
        values = config[section][field]
        pattern = r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+" if section == "issues" else r"\S+"
        if not isinstance(values, list) or any(
            not isinstance(value, str) or not re.fullmatch(pattern, value) for value in values
        ):
            raise ValueError(f"invalid {section}.{field} list")
    return config

CONFIG_ERROR = None
try:
    CFG = load()
except ValueError as err:
    CONFIG_ERROR = str(err)
    CFG = DEFAULTS

def expand(p: str) -> str:
    return os.path.expanduser(os.path.expandvars(p))

def get(dotted: str,default: object=None) -> object:
    node = CFG
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node

def owner() -> str:
    return CFG["owner"]

def state_path(name: str) -> str:
    d = expand(CFG["state_dir"])
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)

def checkout(repo: str) -> str:
    return os.path.join(expand(CFG["repos_dir"]), CFG["issues"]["checkouts"].get(repo, repo))

def paseo_bin() -> str:
    return CFG["paseo"]["bin"] and expand(CFG["paseo"]["bin"]) or shutil.which("paseo") or HOME + "/.npm-global/bin/paseo"

def paseo_password() -> str:
    path = expand(CFG["paseo"]["password_file"])
    return open(path).read().strip() if os.path.exists(path) else ""

def paseo_env() -> dict[str,str]:
    env = dict(os.environ)
    password = paseo_password()
    if password:
        env["PASEO_PASSWORD"] = password
    env["PATH"] = os.path.dirname(paseo_bin()) + ":" + env.get("PATH", "")
    return env

def paseo_home() -> str:
    return expand(CFG["paseo"]["home"])

def ops_path(*parts: str) -> str:
    return os.path.join(OPS, *parts)

def yuta(*args: str) -> list[str]:
    return [sys.executable, "-I", os.path.join(ROOT, "bin", "yuta"), *args]

def review_step(repo: str) -> str:
    if repo in CFG["issues"]["auto_approve_repos"]:
        return ("For UI changes include a review page with the evidence. "
                "Hand the PR link, head SHA, results and remaining scope to the independent approver. "
                "Never approve or merge this PR yourself.")
    return f"Follow {OPS}/prompts/feedback.md for manual review. Wait for explicit user approval before merging."


def running_agents(agents: list[dict]) -> tuple[list[dict], list[dict]]:
    busy = [a for a in agents if str(a.get("status")).lower() not in ("idle", "error", "closed")]
    revisions = [a for a in busy if str(a.get("name")).startswith("revision:")]
    return [a for a in busy if a not in revisions], revisions

def revision_prefix(repo: str, number: str) -> str:
    return f"{repo.casefold()}#changes-{number}-"
