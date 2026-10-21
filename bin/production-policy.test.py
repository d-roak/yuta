#!/usr/bin/env python3
from __future__ import annotations

import datetime as dt
import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path

SOURCE = Path(__file__).with_name("production-policy")
SPEC = importlib.util.spec_from_loader("production_policy", SourceFileLoader("production_policy", str(SOURCE)))
assert SPEC and SPEC.loader
POLICY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(POLICY)

NOW = dt.datetime(2026, 10, 21, tzinfo=dt.timezone.utc)
REQUEST = {
    "action": "deploy",
    "target": "prod-web",
    "artifact_digest": "sha256:abc",
    "requester": "github:42",
    "expires_at": "2026-10-21T12:00:00Z",
    "rollback": "rollback",
}


def policy(mode: str = "blocking") -> dict[str, object]:
    return {
        "mode": mode,
        "targets": {
            "dev-api": {"environment": "development", "immutable_id": "local:api", "actions": ["deploy", "delete"]},
            "prod-web": {"environment": "production", "immutable_id": "provider:web-1", "actions": ["deploy", "read", "delete"]},
        },
        "approvers": ["github:7"],
        "grants": [],
        "command_adapters": [],
    }


def expect_denied(value: object) -> None:
    assert value["allow"] is False, value


assert POLICY.decide(policy(), {**REQUEST, "target": "dev-api"}, NOW)["allow"] is True
expect_denied(POLICY.decide(policy(), {**REQUEST, "target": "provider:web-1"}, NOW))
expect_denied(POLICY.decide(policy(), REQUEST, NOW))
assert POLICY.decide(policy("report-only"), REQUEST, NOW)["would_deny"] is True

invalid = {**REQUEST, "unexpected": True}
try:
    POLICY.decide(policy(), invalid, NOW)
except POLICY.PolicyError:
    pass
else:
    raise AssertionError("unknown request field accepted")

request_digest = POLICY.canonical_request(REQUEST, "provider:web-1")
standing = policy()
standing["grants"] = [
    {
        "kind": "standing",
        "approver_id": "github:7",
        "action": "deploy",
        "target": "prod-web",
        "issued_at": "2026-10-20T12:00:00Z",
        "expires_at": "2026-11-19T12:00:00Z",
    }
]
allowed = POLICY.decide(
    standing,
    {**REQUEST, "approval": {"kind": "standing", "approver_id": "github:7", "request_digest": request_digest}},
    NOW,
)
assert allowed["allow"] is True, allowed

scoped_only = {**REQUEST, "action": "delete"}
expect_denied(POLICY.decide(standing, scoped_only, NOW))
scoped_digest = POLICY.canonical_request(scoped_only, "provider:web-1")
scoped = policy()
scoped["grants"] = [
    {
        "kind": "scoped",
        "approver_id": "github:7",
        "action": "delete",
        "target": "prod-web",
        "issued_at": "2026-10-20T12:00:00Z",
        "expires_at": "2026-10-21T12:00:00Z",
        "request_digest": scoped_digest,
    }
]
assert POLICY.decide(
    scoped,
    {**scoped_only, "approval": {"kind": "scoped", "approver_id": "github:7", "request_digest": scoped_digest}},
    NOW,
)["allow"] is True

assert POLICY.validate_comment(
    "/approve-prod deploy prod-web request=" + "a" * 64 + " expires=2099-01-01T12:00:00Z"
)["target"] == "prod-web"
try:
    POLICY.validate_comment("/approve-prod deploy prod-web")
except POLICY.PolicyError:
    pass
else:
    raise AssertionError("malformed approval comment accepted")

print("production policy passed")
