from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

HOME = os.path.expanduser("~")
SLOTS = int(os.environ.get("HARNESS_GATE_SLOTS", "2"))
for extra in (HOME + "/.cargo/bin", HOME + "/.local/bin"):
    if extra not in os.environ.get("PATH", "").split(":"):
        os.environ["PATH"] = extra + ":" + os.environ.get("PATH", "")


def git(*args: str) -> str:
    return subprocess.run(
        ("git",) + args, check=False, capture_output=True, text=True
    ).stdout.strip()


def tree() -> str:
    return git("rev-parse", "HEAD^{tree}")


def stamp_path() -> str:
    return os.path.join(
        git("rev-parse", "--path-format=absolute", "--git-common-dir"),
        "harness-gate",
        tree(),
    )


def base_ref() -> str:
    for ref in ("origin/main", "main"):
        if git("rev-parse", "--verify", "-q", ref):
            return ref
    return "HEAD~1"


def package_for(path: str, root: str) -> str | None:
    d = os.path.dirname(path)
    while d:
        toml = os.path.join(root, d, "Cargo.toml")
        if os.path.exists(toml):
            m = re.search(
                r'^\[package\][^\[]*?^name\s*=\s*"([^"]+)"',
                Path(toml).read_text(),
                re.DOTALL | re.MULTILINE,
            )
            if m:
                return m.group(1)
        d = os.path.dirname(d)
    return None


def plan(root: str, changed: list[str]) -> list[list[str]]:
    custom = os.path.join(root, ".agents", "gate")
    if os.access(custom, os.X_OK):
        return [[custom]]
    cmds = []
    rust = [c for c in changed if c.endswith((".rs", "Cargo.toml", "Cargo.lock"))]
    if rust and os.path.exists(os.path.join(root, "Cargo.toml")):
        pkgs = sorted(
            {name for c in rust if (name := package_for(c, root)) is not None}
        )
        scope = (
            [arg for package in pkgs for arg in ("-p", package)]
            if pkgs
            else ["--workspace"]
        )
        try:
            nextest = (
                subprocess.run(
                    ["cargo", "nextest", "--version"], check=False, capture_output=True
                ).returncode
                == 0
            )
        except FileNotFoundError:
            nextest = False
        test = (
            ["cargo", "nextest", "run", "--locked", "--offline", "--no-tests=pass"]
            if nextest
            else ["cargo", "test", "--locked", "--offline"]
        )
        cmds += [
            ["cargo", "fmt", "--all", "--check"],
            [
                "cargo",
                "clippy",
                "--locked",
                *scope,
                "--all-targets",
                "--",
                "-D",
                "warnings",
            ],
            [*test, *scope],
        ]
    web = [
        c
        for c in changed
        if c.endswith((".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".css", ".json"))
    ]
    pkg = os.path.join(root, "package.json")
    if web and os.path.exists(pkg):
        scripts = json.loads(Path(pkg).read_text()).get("scripts", {})
        cmds += [
            ["pnpm", "run", s]
            for s in ("typecheck", "lint", "check", "test", "build")
            if s in scripts
        ]
    py = [c for c in changed if c.endswith(".py")]
    if py and os.path.exists(os.path.join(root, "pyproject.toml")):
        present = [path for path in py if os.path.isfile(os.path.join(root, path))]
        if present:
            cmds += [
                ["uv", "run", "ruff", "format", "--check", "--", *present],
                ["uv", "run", "ruff", "check", "--", *present],
            ]
        if git("ls-files", "--", "*test_*.py", "*_test.py", "test.py"):
            cmds.append(["uv", "run", "pytest", "-x", "-q"])
    return cmds


@contextmanager
def slot() -> Iterator[None]:
    if SLOTS < 1:
        sys.exit("HARNESS_GATE_SLOTS must be positive")
    directory = Path(HOME) / ".cache/harness"
    directory.mkdir(parents=True, exist_ok=True)
    while True:
        for i in range(SLOTS):
            with (directory / f"gate-{i}.lock").open("w") as fd:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                yield
                return
        time.sleep(5)


def check() -> int:
    if tree() and os.path.isfile(stamp_path()):
        return 0
    print(
        "harness: no passing local gate for this tree. Commit, run `yuta gate`, then push.",
        file=sys.stderr,
    )
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(prog="yuta gate")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument(
        "--worktree",
        action="store_true",
        help="include uncommitted files without stamping",
    )
    parser.add_argument("--base")
    args = parser.parse_args()
    if args.check:
        if args.worktree or args.plan or args.base:
            parser.error("--check only validates the current committed tree")
        return check()
    root = git("rev-parse", "--show-toplevel")
    if not root:
        parser.error("expected a Git repository")
    os.chdir(root)
    base = args.base or base_ref()
    if base.startswith("-"):
        parser.error("expected a base revision")
    start_tree = tree()
    dirty = bool(git("status", "--porcelain", "--untracked-files=normal"))
    worktree = args.worktree or (args.plan and dirty)
    if dirty and not worktree:
        parser.error(
            "uncommitted changes. Run yuta gate --worktree to verify without a stamp"
        )
    merge_base = git("merge-base", "HEAD", base)
    if not merge_base:
        parser.error(f"no common ancestor with {base}")
    revisions = [merge_base] if worktree else [merge_base, "HEAD"]

    def paths(*command: str) -> list[str]:
        output = subprocess.check_output(["git", *command], text=True)
        return output.rstrip("\0").split("\0") if output else []

    changed = paths("diff", "--name-only", "-z", *revisions, "--")
    quality = [
        sys.executable,
        "-I",
        os.path.join(os.path.dirname(__file__), "quality.py"),
        "diff",
        "--base",
        base,
    ]
    if worktree:
        changed.extend(paths("ls-files", "--others", "--exclude-standard", "-z"))
        quality.append("--worktree")
    cmds = [quality, *plan(root, changed)]
    verify = [
        sys.executable,
        "-I",
        os.path.join(os.path.dirname(__file__), "verification.py"),
        "run",
        "contracts",
    ]
    if Path(".claude/skills/verify-app/contracts.json").is_file():
        cmds.append(verify)
    if args.plan:
        print("\n".join(shlex.join(cmd) for cmd in cmds))
        return 0
    if not worktree:
        Path(stamp_path()).unlink(missing_ok=True)
    with slot():
        results: list[dict[str, object]] = []
        for cmd in cmds:
            started = time.time()
            p = subprocess.run(
                ["nice", "-n", "10", *cmd], check=False, capture_output=True, text=True
            )
            took = int(time.time() - started)
            display = shlex.join(cmd)
            if p.returncode:
                print(f"gate failed: {display} ({took}s)", file=sys.stderr)
                print(
                    "\n".join((p.stdout + p.stderr).strip().splitlines()[-40:]),
                    file=sys.stderr,
                )
                return 1
            results.append({"cmd": display, "seconds": took})
            if cmd == verify:
                results[-1]["runtime"] = json.loads(p.stdout)["checks"]
            print(f"ok {took}s {display}")
    if worktree:
        print(f"worktree gate passed ({len(cmds)} checks, no push stamp)")
        return 0
    if tree() != start_tree or git("status", "--porcelain"):
        sys.exit("tree changed during verification, rerun the gate")
    path = stamp_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Path(path).write_text(
        json.dumps(
            {
                "at": int(time.time()),
                "head": git("rev-parse", "HEAD"),
                "base": merge_base,
                "tree": start_tree,
                "checks": results,
            }
        )
    )
    print(f"gate passed for tree {start_tree[:10]} ({len(cmds)} checks)")
    return 0


sys.exit(main())
