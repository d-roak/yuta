from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERIFY_APP = Path(".claude/skills/verify-app")


def git_root(directory: Path) -> Path:
    result = subprocess.run(
        ["git", "-C", str(directory), "rev-parse", "--show-toplevel"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError("target must be a Git repository")
    return Path(result.stdout.rstrip("\n")).resolve()


def create(args: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="yuta verification-skill")
    parser.add_argument("repository", type=Path)
    target = parser.parse_args(args).repository.resolve()
    try:
        if git_root(target) != target:
            parser.error("target must be the repository root")
        destination = target / VERIFY_APP
        shutil.copytree(
            ROOT / "templates/verification-skill",
            destination,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    except (ValueError, OSError) as exc:
        parser.exit(1, f"yuta verification-skill: {exc}\n")
    print(f"verification: created {destination}")
    print(
        "Fill config.example.json and save it as config.json, then run yuta verify-app doctor from the repository."
    )


def run(args: list[str]) -> None:
    if not args or args[0] in ("-h", "--help"):
        print("usage: yuta verify-app <command> [args]")
        return
    try:
        root = git_root(Path.cwd())
        script = root / VERIFY_APP / "control-app.py"
        if not script.is_file():
            if script.with_suffix(".mjs").is_file():
                raise ValueError(
                    f"port {script.with_suffix('.mjs')} to Python and save it as {script}."
                )
            raise ValueError(
                f"missing {script}. Run yuta verification-skill at the repository root."
            )
        os.chdir(root)
        if args[0] == "test":
            test = script.with_name("test_control_app.py")
            if not test.is_file():
                raise ValueError(
                    f"missing {test}. Add the app's Python verification tests there."
                )
            os.execv(sys.executable, [sys.executable, "-E", "-s", str(test), *args[1:]])
        os.execv(sys.executable, [sys.executable, "-E", "-s", str(script), *args])
    except (ValueError, OSError) as exc:
        sys.exit(f"yuta verify-app: {exc}")


if __name__ == "__main__":
    action, *args = sys.argv[1:]
    (create if action == "create" else run)(args)
