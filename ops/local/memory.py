from __future__ import annotations

import argparse
import datetime
import fcntl
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TYPES = ("user", "feedback", "project", "reference")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")


def repo_name() -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        check=False,
        capture_output=True,
        text=True,
    )
    return (
        Path(result.stdout.strip()).resolve().parent.name
        if result.returncode == 0
        else None
    )


def atomic_text(path: Path, value: str) -> None:
    with tempfile.NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf-8", delete=False
    ) as temporary:
        tmp = Path(temporary.name)
        try:
            temporary.write(value)
            temporary.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def reindex(directory: Path) -> None:
    lines = []
    for fact in sorted(directory.glob("*.md")):
        if fact.name == "MEMORY.md" or not fact.is_file():
            continue
        fields: dict[str, str] = {}
        for line in fact.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition(": ")
            if separator and key in ("name", "description"):
                fields.setdefault(key, value)
        lines.append(
            f"- [{fields.get('name', '')}]({fact.name}) — {fields.get('description', '')}\n"
        )
    atomic_text(directory / "MEMORY.md", "".join(lines))


def index(directory: Path) -> str:
    path = directory / "MEMORY.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def change(directory: Path, args: argparse.Namespace) -> None:
    target = directory / f"{args.slug}.md"
    if args.command == "add":
        body = sys.stdin.read().rstrip("\n")
        content = (
            f"---\nname: {args.slug}\ndescription: {args.description}\ntype: {args.type}\n"
            f"created: {datetime.date.today().isoformat()}\n---\n\n{body}\n"
        )
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.command == "add":
            atomic_text(target, content)
        else:
            target.unlink(missing_ok=True)
        reindex(directory)
    if args.command == "add":
        print(target)


def main() -> None:
    parser = argparse.ArgumentParser(prog="yuta memory")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("add", "list", "show", "rm"):
        command = commands.add_parser(name)
        if name == "add":
            command.add_argument("type", choices=TYPES)
        if name in ("add", "show", "rm"):
            command.add_argument("slug")
        if name == "add":
            command.add_argument("description")
        command.add_argument("--repo", action="store_true")
    commands.add_parser("search").add_argument("term")
    commands.add_parser("context")
    args = parser.parse_args()
    root = Path(os.environ.get("HARNESS_MEMORY_DIR") or Path.home() / ".agents/memory")
    if hasattr(args, "slug") and not SLUG.fullmatch(args.slug):
        parser.error("slug must be kebab-case")
    if args.command == "add" and not re.fullmatch(
        r"[^\x00-\x1f\x7f:#]+", args.description
    ):
        parser.error("description must be one line without : or #")
    try:
        if args.command == "context":
            global_index = index(root / "global")
            if global_index:
                print(f"## memory: global\n{global_index}", end="")
            repo = repo_name()
            if repo and (repo_index := index(root / "repos" / repo)):
                print(f"\n## memory: {repo}\n{repo_index}", end="")
        elif args.command == "search":
            pattern = re.compile(args.term, re.IGNORECASE)
            for path in sorted(root.rglob("*.md")):
                if path.name != "MEMORY.md" and pattern.search(
                    path.read_text(encoding="utf-8")
                ):
                    print(path)
        else:
            directory = root / "global"
            if args.repo:
                repo = repo_name()
                if not repo:
                    parser.error("--repo requires a Git repository")
                directory = root / "repos" / repo
            if args.command == "list":
                print(index(directory), end="")
            elif args.command == "show":
                print(
                    (directory / f"{args.slug}.md").read_text(encoding="utf-8"), end=""
                )
            else:
                change(directory, args)
    except (OSError, re.error) as exc:
        parser.exit(1, f"yuta memory: {exc}\n")


if __name__ == "__main__":
    main()
