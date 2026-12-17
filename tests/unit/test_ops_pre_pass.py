"""The one reader of a merged PR's `ops-pre` pass for a release (spec 2026-12-09-gates-and-queue
R29c; lens l-security-r2: the pass is bound to the merged head; l-errors-r1: a read that fails is
unknown, never "not verified")."""

from __future__ import annotations

from typing import Any

import pytest
from fr.triage.ops_pre_pass import OpsPreUnreadError, ops_pre_verified

REPO = "o/r"
A = "a" * 40
B = "b" * 40
LABELS = ["gate:ops-pre", "gate:ops-pre-passed"]


class Client:
    def __init__(self, marker_head: str = A) -> None:
        self.events: list[dict[str, Any]] | Exception = [
            {"event": "labeled", "label": "gate:ops-pre-passed", "actor": "op",
             "created_at": "2026-12-01T00:00:00Z"}
        ]  # fmt: skip
        self.perms: dict[str, str | Exception] = {"op": "write"}
        self.comments: list[dict[str, Any]] | Exception = [
            {"body": f"<!-- fr:gate-pass ops-pre head={marker_head} patch-id=c -->",
             "author": "op", "association": "MEMBER"}
        ]  # fmt: skip

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        if isinstance(self.events, Exception):
            raise self.events
        return self.events

    def repo_permission(self, repo: str, login: str) -> str:
        got = self.perms.get(login, "read")
        if isinstance(got, Exception):
            raise got
        return got

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        if isinstance(self.comments, Exception):
            raise self.comments
        return self.comments


def _never(a: str, b: str) -> bool:
    return False


def test_a_marker_at_the_merged_head_verifies_the_pass() -> None:
    assert ops_pre_verified(Client(A), REPO, 9, LABELS, merged_head=A, follows=_never)


def test_a_marker_at_an_earlier_head_with_a_diff_changing_push_is_not_verified() -> None:
    """l-security-r2: marker at A, a push B that changes the diff, merged at B."""
    seen: list[tuple[str, str]] = []

    def follows(a: str, b: str) -> bool:
        seen.append((a, b))
        return False

    assert not ops_pre_verified(Client(A), REPO, 9, LABELS, merged_head=B, follows=follows)
    assert seen == [(A, B)]


def test_a_clean_succession_from_the_marker_head_verifies_the_pass() -> None:
    assert ops_pre_verified(Client(A), REPO, 9, LABELS, merged_head=B, follows=lambda a, b: True)


def test_no_pass_label_and_no_trusted_marker_are_not_verified() -> None:
    assert not ops_pre_verified(Client(), REPO, 9, ["gate:ops-pre"], merged_head=A, follows=_never)
    client = Client()
    client.comments = []
    assert not ops_pre_verified(client, REPO, 9, LABELS, merged_head=A, follows=_never)
    client = Client()
    client.perms = {"op": "read"}
    assert not ops_pre_verified(client, REPO, 9, LABELS, merged_head=A, follows=_never)


@pytest.mark.parametrize("broken", ["events", "permission", "comments", "head"])
def test_a_read_that_fails_is_unknown_with_its_reason(broken: str) -> None:
    """l-errors-r1: a failed read raises, carrying the error, never reads as no pass."""
    client = Client()
    head = A
    if broken == "events":
        client.events = RuntimeError("events: HTTP 502")
    elif broken == "permission":
        client.perms = {"op": RuntimeError("permission: HTTP 502")}
    elif broken == "comments":
        client.comments = RuntimeError("comments: HTTP 502")
    else:
        head = ""
    with pytest.raises(OpsPreUnreadError, match="502|merged head"):
        ops_pre_verified(client, REPO, 9, LABELS, merged_head=head, follows=_never)


def test_git_failing_on_the_succession_is_unknown() -> None:
    from fr.triage.gitseam import GitError

    def broken(a: str, b: str) -> bool:
        raise GitError("fatal: bad object")

    with pytest.raises(OpsPreUnreadError, match="bad object"):
        ops_pre_verified(Client(A), REPO, 9, LABELS, merged_head=B, follows=broken)
