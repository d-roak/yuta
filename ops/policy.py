from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TypedDict


class Snapshot(TypedDict):
    current: bool
    held: bool
    approved_head: bool
    draft: bool
    mergeable: str
    status: str
    ci: str


class Decision(str, Enum):
    BLOCK = "blocked"
    CONFLICT = "conflict"
    READY = "mark-ready"
    UPDATE = "update-branch"
    WAIT = "pending"
    MERGE = "merge"


@dataclass(frozen=True)
class Policy:
    checks: frozenset[str]
    reviewers: frozenset[str]


def policy_for(repo: str, policies: object) -> Policy:
    if not isinstance(policies, dict):
        raise ValueError("merge.policies must be a repository map")
    matches = [
        value for key, value in policies.items() if key.casefold() == repo.casefold()
    ]
    if len(matches) != 1:
        raise ValueError(f"configure one merge.policies entry for {repo}")
    entry = matches[0]
    if not isinstance(entry, dict) or set(entry) != {"checks", "reviewers"}:
        raise ValueError(f"{repo} needs checks and reviewers")
    for name, values in entry.items():
        if (
            not isinstance(values, list)
            or not values
            or any(
                not isinstance(value, str)
                or not value.strip()
                or value != value.strip()
                for value in values
            )
        ):
            raise ValueError(f"{repo} needs a nonempty list of {name}")
    return Policy(
        frozenset(entry["checks"]),
        frozenset(login.casefold() for login in entry["reviewers"]),
    )


def ci_state(rollup: object, required: frozenset[str] = frozenset()) -> str:
    if not isinstance(rollup, list):
        return "pending"
    passed: set[str] = set()
    pending = False
    for check in rollup:
        if not isinstance(check, dict):
            return "pending"
        name = check.get("name") or check.get("context")
        state = check.get("conclusion") or check.get("state") or check.get("status")
        if not isinstance(name, str) or not name or not isinstance(state, str):
            return "pending"
        if state in {
            "FAILURE",
            "ERROR",
            "CANCELLED",
            "TIMED_OUT",
            "ACTION_REQUIRED",
            "STARTUP_FAILURE",
            "STALE",
        }:
            return "failing"
        if state == "SUCCESS":
            passed.add(name)
        elif name in required or state not in {"NEUTRAL", "SKIPPED"}:
            pending = True
    return "pending" if pending or not required <= passed else "green"


def approved(pages: object, policy: Policy, author: str, head: str) -> bool:
    if not isinstance(pages, list):
        return False
    latest: dict[str, tuple[str, str]] = {}
    for page in pages:
        if not isinstance(page, list):
            return False
        for review in page:
            if not isinstance(review, dict) or not isinstance(review.get("user"), dict):
                return False
            login = review["user"].get("login")
            state = review.get("state")
            commit = review.get("commit_id")
            if (
                not isinstance(login, str)
                or not isinstance(commit, str)
                or not isinstance(state, str)
            ):
                return False
            if state in ("COMMENTED", "PENDING"):
                continue
            if state not in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
                return False
            latest[login.casefold()] = (state, commit)
    if any(state == "CHANGES_REQUESTED" for state, _ in latest.values()):
        return False
    return any(
        latest.get(login) == ("APPROVED", head)
        for login in policy.reviewers - {author.casefold()}
    )


def decide(
    *,
    current: bool,
    held: bool,
    approved_head: bool,
    draft: bool,
    mergeable: str,
    status: str,
    ci: str,
) -> Decision:
    if not current or held or not approved_head or ci == "failing":
        return Decision.BLOCK
    if mergeable == "CONFLICTING" or status == "DIRTY":
        return Decision.CONFLICT
    if draft:
        return Decision.READY
    if status == "BEHIND":
        return Decision.UPDATE
    if (
        ci != "green"
        or mergeable != "MERGEABLE"
        or status not in ("CLEAN", "HAS_HOOKS")
    ):
        return Decision.WAIT
    return Decision.MERGE
