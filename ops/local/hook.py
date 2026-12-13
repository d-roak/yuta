from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENT_BRANCH = re.compile(r"agent/issue-[A-Za-z0-9._-]+")
PACKAGE_COMMAND = re.compile(
    r"(^|[^a-z])(npm|yarn) +(i|install|add|remove|ci)([^a-z]|$)"
)
LOCKFILES = {
    "pnpm-lock.yaml",
    "package-lock.json",
    "yarn.lock",
    "Cargo.lock",
    "uv.lock",
}
ENV_FILES = {".env", ".env.local", ".env.production", ".env.development"}
PATCH_PATH = re.compile(r"(?m)^\*\*\* (?:(?:Add|Update|Delete) File:|Move to:) (.+)$")


def yuta(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(ROOT / "bin/yuta"), *args],
        check=False,
        capture_output=True,
        text=True,
        cwd=cwd,
    )


def force(arg: str) -> bool:
    return arg.startswith(("-f", "--force=")) or arg == "--force"


def own_agent_branches_only(args: list[str], cwd: Path) -> bool:
    if any(
        force(arg)
        or arg in ("--all", "--mirror", "--delete", "-d", "--tags", "--prune")
        for arg in args
    ):
        return False
    positional = [arg for arg in args if not arg.startswith("-")]
    refspecs = positional[1:]
    if not refspecs:
        branch = subprocess.run(
            ["git", "branch", "--show-current"],
            check=False,
            cwd=cwd,
            capture_output=True,
            text=True,
        )
        return bool(AGENT_BRANCH.fullmatch(branch.stdout.strip()))
    for spec in refspecs:
        source, separator, destination = spec.lstrip("+").partition(":")
        target = re.sub(r"^refs/heads/", "", destination or source)
        if (separator and not source) or not AGENT_BRANCH.fullmatch(target):
            return False
    return True


ATTRIBUTION = re.compile(r"(?i)co-authored-by|assisted-by|generated with|noreply@anthropic\.com|--author[= ]\S*(claude|anthropic)")


def git_denial(words: list[str], cwd: Path) -> str | None:
    action = words[1]
    args = words[2:]
    if action in ("commit", "push") and "--no-verify" in args:
        return "--no-verify skips the gate. Fix what the hook complains about."
    if action == "push":
        if any(
            force(arg) or arg.startswith("--force-with-lease") for arg in args
        ) and not own_agent_branches_only(args, cwd):
            return "No force push. Use --force-with-lease only on your own agent/issue-* branch."
        if not set(args).intersection(("--delete", "-d", "--dry-run", "-n", "--tags")):
            for check in ("hygiene", "gate"):
                command = [check, "--check"] if check == "gate" else [check]
                result = yuta(*command, cwd=cwd)
                if result.returncode:
                    return result.stderr.strip() or f"yuta {check} failed."
    if action == "commit" and ATTRIBUTION.search(" ".join(args)):
        return "Commits are authored by the owner or the droak-yuta app. No Claude or Anthropic author, co-author or trailer."
    if action == "commit" and not set(args).intersection(("--amend", "-n")):
        result = yuta("hygiene", "--staged", cwd=cwd)
        if result.returncode:
            return result.stderr.strip() or "yuta hygiene failed."
    if words[:3] in (
        ["git", "reset", "--hard"],
        ["git", "checkout", "--"],
        ["git", "restore", "."],
    ) or (
        action == "clean"
        and any("f" in arg.lstrip("-") for arg in args if arg.startswith("-"))
    ):
        return "Destructive git on the working tree. Ask first."
    return None


def unsafe_removal(args: list[str]) -> bool:
    options = [arg for arg in args if arg.startswith("-")]
    short = "".join(arg[1:] for arg in options if not arg.startswith("--"))
    recursive = "r" in short or "--recursive" in options
    forced = "f" in short or "--force" in options
    targets = [arg for arg in args if not arg.startswith("-")]
    return (
        recursive
        and forced
        and any(
            target in {"/", "~", "$HOME"}
            or target.startswith(("~/", "$HOME/", "/Users/"))
            for target in targets
        )
    )


def bash_denial(command: str, cwd: Path) -> str | None:
    initial = cwd
    for part in re.split(r"(?:&&|\|\||;|\n)", command):
        try:
            words = shlex.split(part)
        except ValueError:
            continue
        if not words:
            continue
        if words[0] == "cd" and len(words) > 1:
            cwd = cwd / Path(words[1]).expanduser()
        elif words[0] == "git" and len(words) > 1:
            reason = git_denial(words, cwd)
            if reason:
                return reason
        elif words[0] == "rm" and unsafe_removal(words[1:]):
            return "rm recursively on root or home. Ask first."
    if (initial / "pnpm-lock.yaml").is_file() and PACKAGE_COMMAND.search(command):
        return "This repo uses pnpm."
    return None


def edit_denial(path: Path) -> str | None:
    if path.name in ENV_FILES:
        return ".env holds secrets. Edit .env.example and tell the user."
    if path.name in LOCKFILES:
        return "Lockfiles are generated. Run the package manager."
    return None


def edit_paths(value: dict[str, object]) -> list[Path]:
    path = value.get("file_path", value.get("path"))
    if path is not None:
        if not isinstance(path, str):
            raise TypeError("file path must be a string")
        return [Path(path)] if path else []
    patch = value.get("command", "")
    if not isinstance(patch, str):
        raise TypeError("patch must be a string")
    return [Path(name) for name in PATCH_PATH.findall(patch)]


def format_file(path: Path, cwd: Path) -> None:
    if not path.is_file():
        return
    suffix = path.suffix
    if suffix in {
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".json",
        ".css",
        ".md",
        ".yml",
        ".yaml",
    }:
        prettier = cwd / "node_modules/.bin/prettier"
        command = (
            [str(prettier), "--write", "--log-level", "silent"]
            if os.access(prettier, os.X_OK)
            else []
        )
    else:
        commands = {
            ".rs": ["rustfmt", "--edition", "2021"],
            ".py": ["ruff", "format", "-q"],
            ".sol": ["forge", "fmt"],
        }
        command = commands.get(suffix, [])
    if command and shutil.which(command[0]):
        subprocess.run([*command, str(path)], check=False, cwd=cwd)


def payload_fields() -> tuple[dict[str, object], Path]:
    raw = sys.stdin.read()
    payload = json.loads(raw) if raw.strip() else {}
    if not isinstance(payload, dict) or not isinstance(
        payload.get("tool_input", payload), dict
    ):
        raise TypeError("expected a tool input object")
    cwd = payload.get("cwd", os.getcwd())
    if not isinstance(cwd, str) or not Path(cwd).is_dir():
        raise ValueError("cwd must be an existing directory")
    return payload.get("tool_input", payload), Path(cwd).resolve()


def main() -> int:
    parser = argparse.ArgumentParser(prog="yuta hook")
    parser.add_argument(
        "event", choices=("session-start", "guard-bash", "guard-edit", "format")
    )
    event = parser.parse_args().event
    if event == "session-start":
        result = yuta("memory", "context")
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        print(
            f"\nharness: language rules at {ROOT}/rules/<lang>.md, read on first contact. Skills: plan tdd implement debug review audit verify ship handoff memory."
        )
        return 0
    try:
        value, cwd = payload_fields()
        if event == "guard-bash":
            command = value.get("command", "")
            if not isinstance(command, str):
                raise ValueError("command must be a string")
            workdir = value.get("workdir", str(cwd))
            if not isinstance(workdir, str) or not (cwd / workdir).is_dir():
                raise ValueError("workdir must be an existing directory")
            reason = bash_denial(command, cwd / workdir)
        else:
            paths = edit_paths(value)
            if event == "format":
                for path in paths:
                    format_file(cwd / path, cwd)
                return 0
            reason = next(
                (denial for path in paths if (denial := edit_denial(path))), None
            )
    except (ValueError, OSError, TypeError) as exc:
        reason = str(exc)
    if reason:
        if event == "format":
            print(f"yuta hook format: {reason}", file=sys.stderr)
            return 0
        print(f"harness: blocked. {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
