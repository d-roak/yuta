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


ATTRIBUTION = re.compile(
    r"^\s*(co-authored-by|assisted-by):.*(claude|anthropic)"
    r"|^[^\w\n]*generated with .*claude"
    r"|^\s*\S*(by|author):.*noreply@anthropic\.com",
    re.IGNORECASE | re.MULTILINE,
)
IDENTITY = re.compile(r"claude|anthropic", re.IGNORECASE)
ENV_IDENTITY = re.compile(
    r"GIT_(AUTHOR|COMMITTER)_(NAME|EMAIL)=\S*(claude|anthropic)", re.IGNORECASE
)
HEREDOC = re.compile(
    r"<<-?[ \t]*(['\"]?)(\w+)\1[^\n]*\n.*?^[ \t]*\2[ \t]*$",
    re.DOTALL | re.MULTILINE,
)
MESSAGE_LIMIT = 65536
GIT_COMMIT = re.compile(r"\bgit\b[^\n;&|]*\bcommit\b")
COMMIT_SEGMENT = re.compile(
    r"^\s*(?:(?:env|command)\s+|[A-Za-z_]\w*=\S*\s+|-\S+\s+)*"
    r"git\b[^\n;&|]*\bcommit\b"
)
RAW_COMMIT = re.compile(r"\bgit\b.*\bcommit\b", re.DOTALL)
FILE_OPTION = re.compile(r"-[aveisqnp]*F(.*)")
GLOBAL_WITH_VALUE = {
    "-c",
    "-C",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--super-prefix",
    "--config-env",
    "--exec-path",
}
OWNER_ONLY = (
    "Commits are authored by the owner or the droak-yuta app. "
    "No Claude or Anthropic author, co-author or trailer."
)


def split_commands(command: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    quote = ""
    index = 0
    while index < len(command):
        char = command[index]
        if quote:
            current.append(char)
            if char == "\\" and quote == '"' and index + 1 < len(command):
                index += 1
                current.append(command[index])
            elif char == quote:
                quote = ""
        elif char == "\\" and index + 1 < len(command):
            current.append(char)
            index += 1
            current.append(command[index])
        elif char in "'\"":
            quote = char
            current.append(char)
        elif char in ";\n|&":
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
        index += 1
    parts.append("".join(current))
    return parts


def is_directory(path: Path) -> bool:
    try:
        return path.is_dir()
    except (OSError, ValueError):
        return False


def existing(path: Path) -> Path:
    while not is_directory(path) and path != path.parent:
        path = path.parent
    return path


def expand(name: str) -> Path:
    path = Path(name)
    try:
        return path.expanduser()
    except (RuntimeError, OSError):
        return path


def variants(text: str) -> list[str]:
    decoded = re.sub(r"\\[nr]", "\n", text)
    forms = [text, decoded]
    try:
        forms.append(text.encode("latin-1", "backslashreplace").decode("unicode_escape"))
    except ValueError:
        pass
    return [*forms, *(form.lstrip("$") for form in forms)]


def attributed(text: str) -> bool:
    return any(ATTRIBUTION.search(form) for form in variants(text))


def parse_git(
    words: list[str],
) -> tuple[list[tuple[str, str]], list[str], str, list[str]]:
    settings: list[tuple[str, str]] = []
    directories: list[str] = []
    index = 1
    while index < len(words) and words[index].startswith("-"):
        option = words[index]
        name, equals, value = option.partition("=")
        if name in GLOBAL_WITH_VALUE and not equals and index + 1 < len(words):
            index += 1
            value = words[index]
        if name == "-c":
            key, _, setting = value.partition("=")
            settings.append((key, setting))
        elif name == "-C":
            directories.append(value)
        index += 1
    action = words[index] if index < len(words) else ""
    return settings, directories, action, words[index + 1 :]


def resolve_alias(action: str, args: list[str], cwd: Path) -> tuple[str, list[str]]:
    for _ in range(3):
        if action in ("commit", "push") or not re.fullmatch(r"[A-Za-z0-9_-]+", action):
            break
        try:
            found = subprocess.run(
                ["git", "config", "--get", f"alias.{action}"],
                check=False,
                cwd=existing(cwd),
                capture_output=True,
                text=True,
            )
        except OSError:
            break
        value = found.stdout.strip()
        if found.returncode or not value:
            break
        if value.startswith("!"):
            if re.search(r"\bcommit\b", value):
                try:
                    tokens = shlex.split(value[1:])
                    tokens = tokens[tokens.index("commit") + 1 :]
                except ValueError:
                    tokens = [value]
                return "commit", [*tokens, *args]
            break
        try:
            expanded = shlex.split(value)
        except ValueError:
            break
        if not expanded:
            break
        action, args = expanded[0], [*expanded[1:], *args]
    return action, args


def config_denial(key: str, value: str) -> str | None:
    key = key.lower()
    if key in ("user.name", "user.email") and IDENTITY.search(value):
        return OWNER_ONLY
    if (
        key.startswith("alias.")
        and re.search(r"\bcommit\b", value)
        and (IDENTITY.search(value) or ATTRIBUTION.search(value))
    ):
        return OWNER_ONLY
    return None


def message_files(args: list[str]) -> list[str]:
    files: list[str] = []
    index = 0
    while index < len(args):
        arg = args[index]
        match = FILE_OPTION.fullmatch(arg) if not arg.startswith("--") else None
        if arg == "--file" or (match and not match.group(1)):
            if index + 1 < len(args):
                files.append(args[index + 1])
                index += 1
        elif arg.startswith("--file="):
            files.append(arg[7:])
        elif match:
            files.append(match.group(1))
        index += 1
    return files


def commit_denial(args: list[str], raw: str, cwd: Path) -> str | None:
    if ATTRIBUTION.search(raw) or ENV_IDENTITY.search(raw):
        return OWNER_ONLY
    for index, arg in enumerate(args):
        value = None
        if arg.startswith("--author="):
            value = arg[9:]
        elif arg == "--author" and index + 1 < len(args):
            value = args[index + 1]
        if value is not None and IDENTITY.search(value):
            return OWNER_ONLY
        for text in (arg, arg.partition("=")[2], arg[2:]):
            if attributed(text):
                return OWNER_ONLY
    for name in message_files(args):
        if name == "-":
            if "<<" not in raw:
                return "git commit -F - reads a message that cannot be checked. Use -m or a heredoc."
            continue
        path = cwd / expand(name)
        try:
            if not path.is_file():
                raise OSError(name)
            with path.open("rb") as handle:
                data = handle.read(MESSAGE_LIMIT + 1)
        except OSError:
            return f"Cannot read the commit message file {name} to check it."
        if len(data) > MESSAGE_LIMIT:
            return f"The commit message file {name} is too large to check."
        if attributed(data.decode("utf-8", errors="replace")):
            return OWNER_ONLY
    return None


def git_denial(words: list[str], cwd: Path, raw: str = "") -> str | None:
    settings, directories, action, args = parse_git(words)
    for directory in directories:
        cwd = cwd / expand(directory)
    cwd = existing(cwd)
    for key, value in settings:
        if reason := config_denial(key, value):
            return reason
    action, args = resolve_alias(action, args, cwd)
    if action in ("commit", "push") and "--no-verify" in args:
        return "--no-verify skips the gate. Fix what the hook complains about."
    if action == "config":
        positional = [arg for arg in args if not arg.startswith("-")]
        if len(positional) > 1 and (
            reason := config_denial(positional[0], " ".join(positional[1:]))
        ):
            return reason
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
    if action == "commit" and (reason := commit_denial(args, raw, cwd)):
        return reason
    if action == "commit" and not set(args).intersection(("--amend", "-n")):
        result = yuta("hygiene", "--staged", cwd=cwd)
        if result.returncode:
            return result.stderr.strip() or "yuta hygiene failed."
    if [action, *args[:1]] in (
        ["reset", "--hard"],
        ["checkout", "--"],
    ) or (action, args[:1]) == ("restore", ["."]) or (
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
    for part in split_commands(HEREDOC.sub("", command)):
        try:
            words = shlex.split(part)
        except ValueError:
            if COMMIT_SEGMENT.search(part):
                return "Cannot parse this git commit command. Simplify the quoting."
            continue
        while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):
            words = words[1:]
        if words[:1] == ["env"]:
            words = [word for word in words[1:] if "=" not in word or word[0] == "-"]
        if not words:
            continue
        if words[0] == "cd" and len(words) > 1:
            cwd = cwd / expand(words[1])
        elif words[0] == "git" and len(words) > 1:
            reason = git_denial(words, cwd, command)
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
            try:
                reason = bash_denial(command, cwd / workdir)
            except Exception as exc:
                reason = (
                    f"Cannot check this git commit command: {exc or type(exc).__name__}."
                    if RAW_COMMIT.search(command)
                    else None
                )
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
        reason = str(exc) or type(exc).__name__
    except Exception:
        reason = None
    if reason:
        if event == "format":
            print(f"yuta hook format: {reason}", file=sys.stderr)
            return 0
        print(f"harness: blocked. {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
