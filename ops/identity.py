from __future__ import annotations

import os
import re
import subprocess

import yuta_lib as L

APP_ID = 6084119
NAME = "Yuta"
EMAIL = "yuta@droak.sh"
BOT = "droak-yuta[bot]"
BOT_EMAIL = f"365540166+{BOT}@users.noreply.github.com"
COMMIT_RULE = (
    f"Use {NAME} or {BOT} as both author and committer on each commit. "
    "Write a single Conventional Commit subject."
)
IDENTITY = {
    f"GIT_{role}_{key}": value
    for role in ("AUTHOR", "COMMITTER")
    for key, value in (("NAME", NAME), ("EMAIL", EMAIL))
}
SUBJECT = re.compile(
    r"(?:feat|fix|chore|refactor|docs|test|ci|style|perf|build|revert)(?:\([^()\r\n]+\))?!?: \S[^\r\n]*"
)
REPO = re.compile(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+")


def valid_message(message: str) -> bool:
    return bool(SUBJECT.fullmatch(message)) and len(message.splitlines()) == 1


def valid_commit(
    author: tuple[object, object], committer: tuple[object, object], message: object
) -> bool:
    return (
        author == committer
        and author in ((NAME, EMAIL), (BOT, BOT_EMAIL))
        and isinstance(message, str)
        and valid_message(message)
    )


def login(value: str) -> str:
    return BOT if value.casefold() in ("app/droak-yuta", BOT) else value


def allowed_author(value: str, agent: bool) -> bool:
    account = login(value)
    return (not agent or account == BOT) and account in {
        login(user) for user in L.CFG["merge"]["authors"]
    }


def valid_commits(pages: list, head: str) -> bool:
    if not isinstance(pages, list) or not all(isinstance(page, list) for page in pages):
        return False
    commits = [item for page in pages for item in page]
    for item in commits:
        if not isinstance(item, dict) or not isinstance(item.get("commit"), dict):
            return False
        commit = item["commit"]
        author, committer = commit.get("author"), commit.get("committer")
        if not isinstance(author, dict) or not isinstance(committer, dict):
            return False
        if not valid_commit(
            (author.get("name"), author.get("email")),
            (committer.get("name"), committer.get("email")),
            commit.get("message"),
        ):
            return False
    return bool(commits) and commits[-1].get("sha") == head


def app_env(repo: str) -> dict[str, str]:
    if not REPO.fullmatch(repo) or L.CONFIG_ERROR:
        raise ValueError("invalid repository or Yuta configuration")
    result = subprocess.run(
        L.yuta("github-token", repo.split("/")[0]),
        capture_output=True,
        text=True,
        timeout=100,
        check=False,
    )
    if result.returncode or not result.stdout.strip():
        raise ValueError(
            "droak-yuta GitHub App unavailable. Check the App configuration and installation."
        )
    return {
        **os.environ,
        "GH_HOST": "github.com",
        "GH_TOKEN": result.stdout.strip(),
        "GH_PROMPT_DISABLED": "1",
    }
