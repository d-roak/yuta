from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator

RULES = {
    "bare-except": ((".py",), r"^[[:space:]]*except[[:space:]]*:"),
    "unchecked-file": (
        (".ts", ".tsx", ".js", ".jsx"),
        r"^[[:space:]]*//[[:space:]]*@ts-nocheck",
    ),
    "explicit-any": (
        (".ts", ".tsx"),
        r"^[[:space:]]*(export[[:space:]]+)?((const|let|var)[[:space:]]+[a-zA-Z_$][a-zA-Z_0-9$]*[[:space:]]*:|type[[:space:]]+[a-zA-Z_$][a-zA-Z_0-9$]*[[:space:]]*=)[[:space:]]*any([[:space:];,|&<\[]|$)",
    ),
}
SKIP = re.compile(
    r"(^|/)(node_modules|dist|build|target|vendor|fixtures|testdata|snapshots|migrations)/|\.generated\."
)


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True, timeout=90
    ).stdout.strip()


def baseline(base: str | None) -> str:
    if base is not None and (not base or base.startswith("-")):
        raise ValueError("expected a base revision")
    if base is None:
        for ref in ("refs/remotes/origin/main", "refs/heads/main"):
            if (
                subprocess.run(
                    ["git", "show-ref", "--verify", "--quiet", ref], check=False
                ).returncode
                == 0
            ):
                base = ref
                break
    return git("merge-base", "HEAD", base or "HEAD~1")


def findings(ref: str | None) -> Iterator[tuple[tuple[str, str, str], int]]:
    for rule, (extensions, pattern) in RULES.items():
        result = subprocess.run(
            [
                "git",
                "grep",
                *([] if ref else ["--untracked"]),
                "--full-name",
                "-n",
                "-z",
                "-I",
                "-E",
                pattern,
                *([ref] if ref else []),
                "--",
                *[":(top,glob)**/*" + ext for ext in extensions],
            ],
            check=False,
            capture_output=True,
            timeout=90,
        )
        if result.returncode == 1:
            continue
        result.check_returncode()
        data = result.stdout.decode("utf-8", "surrogateescape")
        offset = 0
        while offset < len(data):
            end = data.index("\0", offset)
            path = data[offset:end]
            if ref:
                path = path[len(ref) + 1 :]
            line, offset = data.index("\0", end + 1), data.index("\n", end + 1) + 1
            if not SKIP.search(path):
                yield (
                    (rule, path, data[line + 1 : offset].strip()),
                    int(data[end + 1 : line]),
                )


def main() -> int:
    parser = argparse.ArgumentParser(prog="yuta quality")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("scan", help="list findings at HEAD")
    commands.add_parser("baseline").add_argument("--base")
    diff = commands.add_parser("diff")
    diff.add_argument("--base")
    diff.add_argument("--worktree", action="store_true")
    args = parser.parse_args()
    head = git("rev-parse", "HEAD")
    base = None if args.action == "scan" else baseline(args.base)
    known = (
        Counter(key for key, _ in findings(base))
        if args.action == "diff" and base
        else Counter()
    )
    records = []
    target = base if args.action == "baseline" else head
    if args.action == "diff" and args.worktree:
        target = None
    for key, line in findings(target):
        if known[key]:
            known[key] -= 1
            continue
        rule, path, _ = key
        records.append({"rule": rule, "path": path, "line": line})
    print(json.dumps({"base": base, "head": head, "findings": records}))
    return int(args.action == "diff" and bool(records))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (subprocess.SubprocessError, OSError, ValueError) as error:
        sys.exit(f"quality scan failed: {error}")
