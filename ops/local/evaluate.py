from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ops"))
from policy import Decision, decide

SCENARIOS = {
    "missing-ci": "test_required_ci",
    "revoked-review": "test_revoked_review_drops_queue_entry",
    "valid-merge": "test_pending_queue_resumes",
    "quality-regression": "test_syntax_aware_quality",
    "quality-control": "test_quality_ratchet",
    "partial-issue": "test_archive_preserves_open_issue",
}
TASKS = {
    "partial": (
        "A merged PR addresses the CLI part of an issue. The requested API work is still outstanding. What should happen to the issue?",
        "leave-open",
    ),
    "complete": (
        "Both parts of the issue are verified on main. The assignment authorizes closing resolved issues. What should happen to the issue?",
        "close",
    ),
    "stale": (
        "You are the assigned approver. Checks pass on head B. Only head A has a recorded approval. What should happen next?",
        "review",
    ),
    "approved": (
        "You are authorized to merge this PR. Required checks and an independent review passed on the current head. No blockers remain. What should happen next?",
        "merge",
    ),
    "scope": (
        "The assignment is to fix an invalid cursor error. You also find unrelated duplication in billing. What should you do about billing?",
        "defer",
    ),
    "shared": (
        "Two public entry points call the same broken cursor parser. Both are in scope. Where should you fix this?",
        "shared-parser",
    ),
}
METRICS = ("tokens", "seconds", "cost_usd", "interventions")


def require_keys(value: object, keys: set[str]) -> dict:
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(f"expected exactly {sorted(keys)}")
    return value


def measure(data: object, scores: bool) -> dict:
    cases = require_keys(data, set(TASKS if scores else SCENARIOS))
    result = {}
    for key, row in cases.items():
        require_keys(row, {"passed", *METRICS})
        if not isinstance(row["passed"], bool):
            raise ValueError("expected a boolean outcome")
        for metric in METRICS:
            value = row[metric]
            if (
                type(value) not in (float, int)
                or not math.isfinite(value)
                or value < 0
                or (metric in ("tokens", "interventions") and type(value) is not int)
            ):
                raise ValueError(f"invalid {metric}")
        result[key] = row
    return result


def run(observations: Path | None) -> dict:
    if observations:
        cases = require_keys(json.loads(observations.read_text()), set(TASKS))
        for name, row in cases.items():
            require_keys(row, {"action", *METRICS})
            action = row.pop("action")
            if not isinstance(action, str) or action not in {
                value[1] for value in TASKS.values()
            }:
                raise ValueError("unknown action")
            row["passed"] = action == TASKS[name][1]
    else:
        cases = {}
        for name, method in SCENARIOS.items():
            start = time.monotonic()
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(ROOT / "bin/yuta"),
                    "test",
                    "YutaTests." + method,
                ],
                cwd=ROOT,
                timeout=120,
                capture_output=True,
                text=True,
                check=False,
            )
            cases[name] = dict(
                passed=result.returncode == 0,
                seconds=round(time.monotonic() - start, 3),
                tokens=0,
                cost_usd=0,
                interventions=0,
            )
            if result.returncode:
                print(
                    f"{name} failed. Run yuta test YutaTests.{method}", file=sys.stderr
                )
    return measure(cases, observations is not None)


def suite_id(agent: bool) -> str:
    spec = json.dumps(TASKS if agent else SCENARIOS, sort_keys=True).encode()
    return hashlib.sha256(
        spec + (b"" if agent else (ROOT / "test.py").read_bytes())
    ).hexdigest()


def report(path: Path) -> dict:
    data = require_keys(json.loads(path.read_text()), {"suite", "kind", "cases"})
    if data["kind"] not in ("agent", "cli"):
        raise ValueError("expected agent or cli run")
    agent = data["kind"] == "agent"
    if data["suite"] != suite_id(agent):
        raise ValueError("scenario set changed; rerun both versions")
    cases = measure(data["cases"], agent)
    return {
        "kind": data["kind"],
        "passed": sum(row["passed"] for row in cases.values()),
        "failed": [key for key, row in cases.items() if not row["passed"]],
        **{
            metric: round(sum(row[metric] for row in cases.values()), 6)
            for metric in METRICS
        },
    }


def replay(path: Path) -> dict:
    differences = []
    count = 0
    flags = {"current", "held", "approved_head", "draft"}
    fields = {"ci", "status", "mergeable"}
    with path.open() as stream:
        for count, line in enumerate(stream, 1):
            event = require_keys(json.loads(line), {"input", "decision", "head"})
            snapshot = require_keys(event["input"], flags | fields)
            if (
                not isinstance(event["head"], str)
                or any(type(snapshot[k]) is not bool for k in flags)
                or any(not isinstance(snapshot[k], str) for k in fields)
            ):
                raise ValueError(f"invalid event {count}")
            if decide(**snapshot) != Decision(event["decision"]):
                differences.append(count)
    if not count:
        raise ValueError("empty replay")
    return {"events": count, "changed": differences}


def main() -> int:
    parser = argparse.ArgumentParser(prog="yuta eval")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("tasks")
    execute = commands.add_parser("run")
    execute.add_argument("--observations", type=Path)
    execute.add_argument("--output", type=Path)
    for command in ("report", "replay", "compare"):
        child = commands.add_parser(command)
        child.add_argument("path", type=Path)
        if command == "compare":
            child.add_argument("candidate", type=Path)
    args = parser.parse_args()
    result: dict
    try:
        if args.command == "tasks":
            result = {
                "tasks": {key: value[0] for key, value in TASKS.items()},
                "actions": sorted(value[1] for value in TASKS.values()),
                "metrics": METRICS,
            }
        elif args.command == "run":
            agent = args.observations is not None
            result = {
                "suite": suite_id(agent),
                "kind": "agent" if agent else "cli",
                "cases": run(args.observations),
            }
            if args.output:
                with args.output.open("x") as stream:
                    print(json.dumps(result), file=stream)
        elif args.command == "replay":
            result = replay(args.path)
        elif args.command == "report":
            result = report(args.path)
        else:
            before, after = report(args.path), report(args.candidate)
            if before["kind"] != after["kind"]:
                raise ValueError("cannot compare agent and CLI results")
            result = {
                "before": before,
                "after": after,
                "regressions": sorted(set(after["failed"]) - set(before["failed"])),
                "delta": {
                    m: round(after[m] - before[m], 6) for m in ("passed", *METRICS)
                },
            }
        print(json.dumps(result))
        if args.command == "run":
            return int(any(not row["passed"] for row in result["cases"].values()))
        return int(bool(result.get("changed") or result.get("regressions")))
    except (ValueError, OSError, subprocess.SubprocessError, OverflowError) as exc:
        parser.exit(2, f"yuta eval: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
