from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yuta_lib as L
from identity import EMAIL, IDENTITY, NAME, REPO, app_env, valid_message


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True, timeout=60).rstrip("\n")


def verify(head: str) -> None:
    if git("status", "--porcelain"):
        raise ValueError("commit all changes before publishing")
    subprocess.run(L.yuta("gate", "--check"), check=True, timeout=30)
    subprocess.run(L.yuta("hygiene"), check=True, timeout=60)
    base = git("merge-base", "refs/remotes/origin/main", head)
    commits = git("rev-list", f"{base}..{head}").splitlines()
    if not commits:
        raise ValueError("no new commits against origin/main")
    for oid in commits:
        metadata = git(
            "show", "-s", "--format=%an%x00%ae%x00%cn%x00%ce%x00%B", oid
        ).split("\0")
        if metadata[:4] != [NAME, EMAIL, NAME, EMAIL] or not valid_message(metadata[4]):
            raise ValueError(
                f"{oid[:12]} needs Yuta as author and committer and a single conventional subject"
            )


def publish(args: argparse.Namespace) -> None:
    head = git("rev-parse", "HEAD")
    branch = git("branch", "--show-current")
    if args.action == "push" and args.branch:
        if branch or not re.fullmatch(
            r"agent/(?:issue-[0-9]+(?:-r[0-9]+)?|maintain-[0-9]{8})", args.branch
        ):
            raise ValueError(
                "--branch requires a detached revision and its assigned agent branch"
            )
        branch = args.branch
    if not branch:
        raise ValueError("expected a checked-out branch or assigned revision target")
    verify(head)
    remote = git("remote", "get-url", "--push", "--all", "origin")
    repo = re.sub(
        r"^(?:git@github\.com:|https://github\.com/|ssh://git@github\.com/)", "", remote
    ).removesuffix(".git")
    if not REPO.fullmatch(repo) or not remote.startswith(
        ("git@github.com:", "https://github.com/", "ssh://git@github.com/")
    ):
        raise ValueError("expected one GitHub origin")
    url = f"https://github.com/{repo}.git"
    rewrites = subprocess.run(
        [
            "git",
            "config",
            "--null",
            "--get-regexp",
            r"^url\..*\.(pushinsteadof|insteadof)$",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if rewrites.returncode not in (0, 1) or any(
        url.startswith(record.partition("\n")[2])
        for record in rewrites.stdout.split("\0")
        if record
    ):
        raise ValueError("remove the GitHub URL rewrite before publishing")
    env = app_env(repo)
    if args.action == "pr":
        if branch == "main":
            raise ValueError("open a PR from a feature branch")
        published = subprocess.check_output(
            [
                "gh",
                "api",
                f"repos/{repo}/git/ref/heads/{quote(branch, safe='/')}",
                "--jq",
                ".object.sha",
            ],
            env=env,
            text=True,
            timeout=60,
        ).strip()
        if published != head:
            raise ValueError("push the verified commit before opening a PR")
        command = [
            "gh",
            "pr",
            "create",
            "--repo",
            repo,
            "--base",
            "main",
            "--head",
            branch,
            "--title",
            args.title,
            "--body",
            args.body,
        ]
        if not args.ready:
            command.append("--draft")
    else:
        env = {
            **os.environ,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_ASKPASS": "/usr/bin/false",
        }
        env.pop("GH_TOKEN", None)
        env.pop("GITHUB_TOKEN", None)
        helper = "credential.helper=!" + shlex.join(
            L.yuta("github-token", "--git-credential")
        )
        command = [
            "git",
            "-c",
            "credential.helper=",
            "-c",
            helper,
            "-c",
            "credential.useHttpPath=true",
            "-c",
            "http.extraHeader=",
            "-c",
            "http.followRedirects=false",
            "push",
            url,
            f"{head}:refs/heads/{branch}",
        ]
    subprocess.run(command, env=env, check=True, timeout=180)


def main() -> None:
    parser = argparse.ArgumentParser(prog="yuta", allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    commit = commands.add_parser("commit", allow_abbrev=False)
    commit.add_argument("-m", "--message", required=True)
    commands.add_parser("push", allow_abbrev=False).add_argument("--branch")
    pr = commands.add_parser("pr", allow_abbrev=False)
    pr.add_argument("--title", required=True)
    pr.add_argument("--body", required=True)
    pr.add_argument("--ready", action="store_true")
    args = parser.parse_args()
    if args.action == "commit":
        if not valid_message(args.message):
            raise ValueError("expected a single Conventional Commit subject")
        subprocess.run(L.yuta("hygiene", "--staged"), check=True, timeout=60)
        subprocess.run(
            ["git", "commit", "-m", args.message],
            env={**os.environ, **IDENTITY},
            check=True,
            timeout=180,
        )
    else:
        publish(args)


try:
    main()
except (OSError, ValueError, subprocess.SubprocessError) as error:
    sys.exit(
        str(error) if isinstance(error, ValueError) else "Yuta Git operation failed"
    )
