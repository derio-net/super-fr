"""Issue relationship model: qualified identity, state, admission and close decisions
(spec 2026-11-29-epics-architect R16, R17, plan 2026-12-epic-forge-2082 P1.T2).

Scenario rooted in the history mentioned in the spec: #1189 is an epic parent whose
children #1191–#1194 were open when #1195 incorrectly closed it.
"""

from __future__ import annotations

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
CHILD_1191 = QualifiedIssue(REPO, 1191)
CHILD_1192 = QualifiedIssue(REPO, 1192)
CHILD_1193 = QualifiedIssue(REPO, 1193)
CHILD_1194 = QualifiedIssue(REPO, 1194)


# ---------------------------------------------------------------------------
# P1.T2.S1  RED: qualified identity modelling
# ---------------------------------------------------------------------------


def test_qualified_issue_str() -> None:
    assert str(PARENT) == "derio-net/super-fr#1189"
    assert str(CHILD_1191) == "derio-net/super-fr#1191"


def test_qualified_issue_equality_requires_same_repo() -> None:
    other_repo_1189 = QualifiedIssue("other-org/other-repo", 1189)
    assert PARENT != other_repo_1189
    assert PARENT == QualifiedIssue(REPO, 1189)


def test_qualified_issue_is_hashable() -> None:
    s = {PARENT, CHILD_1191, CHILD_1192}
    assert len(s) == 3
    assert PARENT in s


def test_qualified_issue_ordering_is_total() -> None:
    # sortable, same number different repos do not alias
    issues = sorted([CHILD_1193, CHILD_1191, PARENT, CHILD_1192])
    assert len(issues) == 4


def test_qualified_issue_parse_same_repo() -> None:
    q = QualifiedIssue.parse("#1191", repo=REPO)
    assert q == CHILD_1191


def test_qualified_issue_parse_qualified() -> None:
    q = QualifiedIssue.parse("derio-net/super-fr#1189", repo=REPO)
    assert q == PARENT


def test_issue_state_enum_values() -> None:
    assert IssueState.OPEN != IssueState.CLOSED
    assert IssueState.UNKNOWN != IssueState.OPEN


def test_child_state_carries_identity_and_state() -> None:
    cs = ChildState(identity=CHILD_1191, state=IssueState.OPEN)
    assert cs.identity == CHILD_1191
    assert cs.state == IssueState.OPEN


# ---------------------------------------------------------------------------
# P1.T2.S1  RED: unsafe close decision (reproduce #1195 closing #1189)
# ---------------------------------------------------------------------------


def _snapshot_with_children(*children: tuple[QualifiedIssue, IssueState]) -> NativeSnapshot:
    return NativeSnapshot(
        identity=PARENT,
        state=IssueState.OPEN,
        children=tuple(ChildState(identity=c, state=s) for c, s in children),
    )


def test_close_refused_when_open_children_present() -> None:
    snap = _snapshot_with_children(
        (CHILD_1191, IssueState.OPEN),
        (CHILD_1192, IssueState.OPEN),
        (CHILD_1193, IssueState.OPEN),
        (CHILD_1194, IssueState.OPEN),
    )
    verdict = close_verdict(snap)
    assert verdict.allowed is False
    assert CHILD_1191 in verdict.open_children
    assert len(verdict.open_children) == 4


def test_close_refused_when_some_children_open() -> None:
    snap = _snapshot_with_children(
        (CHILD_1191, IssueState.CLOSED),
        (CHILD_1192, IssueState.OPEN),
    )
    verdict = close_verdict(snap)
    assert verdict.allowed is False
    assert CHILD_1192 in verdict.open_children
    assert CHILD_1191 not in verdict.open_children


def test_close_refused_when_child_state_unknown() -> None:
    """Unknown native state cannot authorize closure."""
    snap = _snapshot_with_children(
        (CHILD_1191, IssueState.CLOSED),
        (CHILD_1192, IssueState.UNKNOWN),
    )
    verdict = close_verdict(snap)
    assert verdict.allowed is False
    assert CHILD_1192 in verdict.open_children


def test_close_allowed_when_all_children_closed() -> None:
    """Closing the final child makes explicit close allowed (not automatic)."""
    snap = _snapshot_with_children(
        (CHILD_1191, IssueState.CLOSED),
        (CHILD_1192, IssueState.CLOSED),
        (CHILD_1193, IssueState.CLOSED),
        (CHILD_1194, IssueState.CLOSED),
    )
    verdict = close_verdict(snap)
    assert verdict.allowed is True
    assert verdict.open_children == frozenset()


def test_close_allowed_when_no_children() -> None:
    snap = NativeSnapshot(
        identity=QualifiedIssue(REPO, 9999),
        state=IssueState.OPEN,
        children=(),
    )
    verdict = close_verdict(snap)
    assert verdict.allowed is True


def test_close_verdict_provides_refs_for_open_children() -> None:
    snap = _snapshot_with_children(
        (CHILD_1191, IssueState.OPEN),
        (CHILD_1192, IssueState.OPEN),
    )
    verdict = close_verdict(snap)
    assert verdict.allowed is False
    # refs are present and formatted
    assert len(verdict.refs) > 0
    for ref in verdict.refs:
        assert isinstance(ref, str) and len(ref) > 0


def test_close_allowed_when_forge_unsupported() -> None:
    """Unsupported forge: children is None → native check unchecked, ordinary close allowed."""
    snap = NativeSnapshot(
        identity=PARENT,
        state=IssueState.OPEN,
        children=None,  # forge doesn't support native sub-issues
    )
    verdict = close_verdict(snap)
    assert verdict.allowed is True
    assert verdict.open_children == frozenset()


# ---------------------------------------------------------------------------
# P1.T2.S1  RED: admission decision
# ---------------------------------------------------------------------------


def test_admission_blocked_by_any_children() -> None:
    """R17: reject an issue with any children, even all closed."""
    snap = _snapshot_with_children(
        (CHILD_1191, IssueState.CLOSED),
    )
    verdict = admission_verdict(snap)
    assert verdict.allowed is False
    assert CHILD_1191 in verdict.children


def test_admission_blocked_when_trusted_index() -> None:
    snap = NativeSnapshot(
        identity=PARENT,
        state=IssueState.OPEN,
        children=(),
    )
    verdict = admission_verdict(snap, trusted_index=True)
    assert verdict.allowed is False
    assert "index" in verdict.reason.lower()


def test_admission_allowed_when_no_children_and_no_index() -> None:
    snap = NativeSnapshot(
        identity=QualifiedIssue(REPO, 9999),
        state=IssueState.OPEN,
        children=(),
    )
    verdict = admission_verdict(snap)
    assert verdict.allowed is True
    assert verdict.children == frozenset()


def test_admission_untrusted_marker_alone_does_not_block() -> None:
    """R17: an untrusted marker alone cannot block admission."""
    snap = NativeSnapshot(
        identity=PARENT,
        state=IssueState.OPEN,
        children=(),
    )
    # untrusted_index = False (not trusted) → allowed
    verdict = admission_verdict(snap, trusted_index=False)
    assert verdict.allowed is True


def test_admission_blocked_by_all_closed_children() -> None:
    """R17: even all-closed children block admission."""
    snap = _snapshot_with_children(
        (CHILD_1191, IssueState.CLOSED),
        (CHILD_1192, IssueState.CLOSED),
    )
    verdict = admission_verdict(snap)
    assert verdict.allowed is False
    assert len(verdict.children) == 2


def test_admission_allowed_when_unsupported_and_no_trusted_index() -> None:
    """When forge is unsupported (children=None), admission only blocked by trusted index."""
    snap = NativeSnapshot(
        identity=PARENT,
        state=IssueState.OPEN,
        children=None,
    )
    verdict = admission_verdict(snap, trusted_index=False)
    assert verdict.allowed is True


def test_admission_blocked_by_trusted_index_even_when_unsupported() -> None:
    snap = NativeSnapshot(
        identity=PARENT,
        state=IssueState.OPEN,
        children=None,
    )
    verdict = admission_verdict(snap, trusted_index=True)
    assert verdict.allowed is False


# ---------------------------------------------------------------------------
# P1.T2.S3  REFACTOR: unknown distinct from unsupported, last-child, no alias
# ---------------------------------------------------------------------------


def test_unknown_state_is_distinct_from_unsupported() -> None:
    """UNKNOWN child state (supported forge, state unreadable) differs from unsupported forge."""
    snap_unknown_child = _snapshot_with_children(
        (CHILD_1191, IssueState.UNKNOWN),
    )
    snap_unsupported = NativeSnapshot(
        identity=PARENT,
        state=IssueState.OPEN,
        children=None,
    )
    # Unknown child → refuse close; unsupported forge → allow close
    assert close_verdict(snap_unknown_child).allowed is False
    assert close_verdict(snap_unsupported).allowed is True


def test_last_child_change_only_affects_eligibility() -> None:
    """When the last open child closes, the parent becomes eligible for explicit close."""
    snap_one_open = _snapshot_with_children(
        (CHILD_1191, IssueState.CLOSED),
        (CHILD_1192, IssueState.OPEN),  # last open child
    )
    snap_all_closed = _snapshot_with_children(
        (CHILD_1191, IssueState.CLOSED),
        (CHILD_1192, IssueState.CLOSED),
    )
    assert close_verdict(snap_one_open).allowed is False
    assert close_verdict(snap_all_closed).allowed is True


def test_same_numbers_across_repos_never_alias() -> None:
    """Issues with the same number in different repos are distinct."""
    a = QualifiedIssue("org-a/repo-x", 100)
    b = QualifiedIssue("org-b/repo-y", 100)
    assert a != b
    assert a is not b
    # In a set they coexist
    s = {a, b}
    assert len(s) == 2
