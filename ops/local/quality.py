from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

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


def candidates(ref: str | None) -> dict[str, str]:
    result = subprocess.run(
        [
            "git",
            "grep",
            "--full-name",
            "-l",
            "-z",
            "-I",
            "-i",
            "-E",
            *([] if ref else ["--untracked"]),
            "except|any|@ts-nocheck",
            *([ref] if ref else []),
            "--",
            *[
                ":(top,glob)**/*." + ext
                for ext in ("py", "ts", "tsx", "cts", "mts", "js", "jsx", "mjs", "cjs")
            ],
        ],
        check=False,
        capture_output=True,
        timeout=90,
    )
    if result.returncode == 1:
        return {}
    result.check_returncode()
    names = result.stdout.decode().rstrip("\0").split("\0")
    paths = [name[len(ref) + 1 :] if ref else name for name in names]
    paths = [path for path in paths if not SKIP.search(path)]
    if not ref:
        return {
            path: Path(path).read_text(encoding="utf-8-sig")
            for path in paths
            if not Path(path).is_symlink()
        }
    if any("\n" in path for path in paths):
        raise ValueError("unsupported newline in source path")
    specs = "".join(f"{ref}:{path}\n" for path in paths)
    blobs = io.BytesIO(
        subprocess.check_output(
            ["git", "cat-file", "--batch"], input=specs.encode(), timeout=90
        )
    )
    sources = {}
    for path in paths:
        _, kind, size = blobs.readline().split()
        if kind != b"blob":
            raise ValueError(f"expected a blob at {path}")
        sources[path] = blobs.read(int(size)).decode("utf-8-sig")
        blobs.read(1)
    return sources


def typescript(files: dict[str, str]) -> list[tuple[str, str, int]]:
    local = Path("node_modules/typescript/lib/typescript.js").resolve()
    compiler = shutil.which("tsc")
    if not local.is_file() and compiler:
        local = Path(compiler).resolve().parents[1] / "lib/typescript.js"
    if not local.is_file():
        raise ValueError(
            "TypeScript analysis requires a local typescript package or tsc on PATH"
        )
    output = subprocess.check_output(
        ["node", str(Path(__file__).with_name("typescript.cjs")), str(local)],
        input=json.dumps(files),
        text=True,
        timeout=90,
    )
    return json.loads(output)


def findings(ref: str | None) -> Iterator[tuple[tuple[str, str, str], int]]:
    sources = candidates(ref)
    web = {}
    for path, source in sources.items():
        if path.endswith(".py"):
            if "except" not in source:
                continue
            lines = source.split("\n")
            for node in ast.walk(ast.parse(source, filename=path)):
                if isinstance(node, ast.ExceptHandler) and node.type is None:
                    yield (
                        ("bare-except", path, lines[node.lineno - 1].strip()),
                        node.lineno,
                    )
        elif "any" in source or "@ts-nocheck" in source.lower():
            web[path] = source
    if web:
        line_map = {path: source.split("\n") for path, source in web.items()}
        for path, rule, line in typescript(web):
            yield (rule, path, line_map[path][line - 1].strip()), line


def main() -> int:
    parser = argparse.ArgumentParser(prog="yuta quality")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("scan", help="list findings at HEAD")
    commands.add_parser("baseline").add_argument("--base")
    diff = commands.add_parser("diff")
    diff.add_argument("--base")
    diff.add_argument("--worktree", action="store_true")
    args = parser.parse_args()
    os.chdir(git("rev-parse", "--show-toplevel"))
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
    except (subprocess.SubprocessError, OSError, ValueError, SyntaxError) as error:
        sys.exit(f"quality scan failed: {error}")
