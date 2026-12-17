"""A delivery may refer to a parent, but must not accidentally close it (R16–17)."""

from __future__ import annotations

import pytest
from fr.issue_relations import (
    ChildState,
    IssueState,
    NativeSnapshot,
    QualifiedIssue,
    admission_verdict,
    close_verdict,
)

REPO = "derio-net/super-fr"
PARENT = QualifiedIssue(REPO, 1189)
OPEN, CLOSED, UNKNOWN = IssueState.OPEN, IssueState.CLOSED, IssueState.UNKNOWN


def test_1195_must_reference_1189_not_close_it_or_substitute_the_children() -> None:
    children = tuple(ChildState(QualifiedIssue(REPO, n), OPEN) for n in (1191, 1192, 1193))
    snapshot = NativeSnapshot(
        PARENT, OPEN, (*children, ChildState(QualifiedIssue(REPO, 1194), CLOSED))
    )
    verdict = close_verdict(snapshot)
    assert not verdict.allowed and verdict.reference == "Refs derio-net/super-fr#1189"
    assert verdict.open_children == {child.identity for child in children}
    assert all(str(child.identity) in verdict.reason for child in children)
    assert "1194" not in verdict.reason
    admission = admission_verdict(snapshot)
    assert (
        not admission.allowed
        and "1194" in admission.reason
        and "select a child" in admission.reason
    )


def test_last_child_changes_explicit_close_eligibility_not_membership() -> None:
    kid = QualifiedIssue(REPO, 1193)
    for state in (OPEN, UNKNOWN, CLOSED):
        snap = NativeSnapshot(PARENT, OPEN, (ChildState(kid, state),))
        assert close_verdict(snap).allowed == (state is CLOSED)
        assert not admission_verdict(snap).allowed


def test_unsupported_is_not_failed_or_childless() -> None:
    failed = NativeSnapshot(PARENT, UNKNOWN, ())
    assert not close_verdict(failed).allowed and not admission_verdict(failed).allowed
    unsupported = NativeSnapshot(PARENT, OPEN, None)
    assert close_verdict(unsupported).allowed and "unchecked" in close_verdict(unsupported).reason
    for snap in (unsupported, NativeSnapshot(PARENT, OPEN, ())):
        assert admission_verdict(snap, trusted_index=False).allowed
        blocked = admission_verdict(snap, trusted_index=True)
        assert not blocked.allowed and "trusted epic index" in blocked.reason
        assert close_verdict(snap).allowed


def test_native_children_preserve_repository_identity() -> None:
    a = QualifiedIssue.parse("#1191", repo=REPO)
    b = QualifiedIssue.parse("elsewhere/project#1191")
    snap = NativeSnapshot(PARENT, OPEN, (ChildState(a, CLOSED), ChildState(b, OPEN)))
    assert close_verdict(snap).open_children == {b}
    assert admission_verdict(snap).children == {a, b}
    assert QualifiedIssue.parse("DERIO-NET/Super-fr#1191", repo=REPO) == a


@pytest.mark.parametrize(
    "ref", ["#0", "#01", "#-1", "# 3", "#1_2", "bad#3", "a/b#1\n", "other/repo#1"]
)
def test_invalid_or_foreign_epic_member(ref: str) -> None:
    with pytest.raises(ValueError):
        QualifiedIssue.parse(ref, repo=REPO)
