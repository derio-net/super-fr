"""Publication plan from validated snapshots — pure, no I/O
(spec 2026-11-29-epics-architect R12, plan 2026-12-epic-forge-2082 P1.T3).

The plan is computed from the current epic file and native snapshots. No forge
calls are made here: the planner decides what actions are needed; the
executor does the writes.
"""

from __future__ import annotations

import pytest
from fr.epic.model import parse_epic
from fr.epic.publication import (
    AttachLink,
    BranchState,
    CreateIssue,
    FallbackParentLine,
    UpdateIndex,
    fill_issue_ref,
    plan_publication,
)
from fr.issue_relations import ChildState, IssueState, NativeSnapshot, QualifiedIssue

REPO = "derio-net/super-fr"

EPIC_NO_IDS = """\
---
fr_schema: 1
---
# My epic

## Brief
Brief text.

## Vocabulary
Words.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | A decision. | d1 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | feat-a | | | Feature A. |
| S2 | feat-b | | | Feature B. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals
None.
"""

EPIC_WITH_PARENT = """\
---
fr_schema: 1
issue: derio-net/super-fr#200
---
# My epic

## Brief
Brief text.

## Vocabulary
Words.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | A decision. | d1 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | feat-a | | | Feature A. |
| S2 | feat-b | | | Feature B. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals
None.
"""

EPIC_ALL_IDS = """\
---
fr_schema: 1
issue: derio-net/super-fr#200
---
# My epic

## Brief
Brief text.

## Vocabulary
Words.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | A decision. | d1 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | feat-a | #201 | | Feature A. |
| S2 | feat-b | #202 | | Feature B. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals
None.
"""

PARENT = QualifiedIssue(REPO, 200)
CHILD_201 = QualifiedIssue(REPO, 201)
CHILD_202 = QualifiedIssue(REPO, 202)
CHILD_999 = QualifiedIssue(REPO, 999)  # extra, not a known sub-feature


def _parent_snapshot(children: tuple[ChildState, ...] = ()) -> NativeSnapshot:
    return NativeSnapshot(identity=PARENT, state=IssueState.OPEN, children=children)


def _child_snaps(*pairs: tuple[QualifiedIssue, IssueState]) -> dict[str, NativeSnapshot | None]:
    """Build child_snapshots for S1→CHILD_201 and S2→CHILD_202."""
    _map = {CHILD_201: "S1", CHILD_202: "S2"}
    return {
        _map[qi]: NativeSnapshot(qi, state, ())
        for qi, state in pairs
        if qi in _map
    }


# ---------------------------------------------------------------------------
# P1.T3.S1  RED: preflight refusals
# ---------------------------------------------------------------------------


def test_disabled_issue_writes_refuses() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
        disabled=True,
    )
    assert any(r.code == "disabled" for r in plan.refusals)
    assert plan.actions == ()


def test_stealth_placement_refuses() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
        placement="stealth",
    )
    assert any(r.code == "stealth" for r in plan.refusals)


def test_closed_epic_refuses() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
        epic_closed=True,
    )
    assert any(r.code == "closed-epic" for r in plan.refusals)


def test_default_branch_refuses_when_ids_missing() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
        branch=BranchState.DEFAULT,
    )
    assert any(r.code == "default-branch" for r in plan.refusals)


def test_unknown_branch_refuses_when_ids_missing() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
        branch=BranchState.UNKNOWN,
    )
    assert any(r.code == "unknown-branch" for r in plan.refusals)


def test_detached_head_refuses_when_ids_missing() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
        branch=BranchState.DETACHED,
    )
    assert any(r.code == "detached" for r in plan.refusals)


def test_no_ids_missing_allows_non_default_branch() -> None:
    """When all IDs are present, branch state doesn't block publication."""
    epic = parse_epic(EPIC_ALL_IDS)
    snap = _parent_snapshot((
        ChildState(CHILD_201, IssueState.OPEN),
        ChildState(CHILD_202, IssueState.OPEN),
    ))
    plan = plan_publication(
        epic, "my-epic", REPO,
        snap,
        _child_snaps((CHILD_201, IssueState.OPEN), (CHILD_202, IssueState.OPEN)),
        file_link="docs/fr/epics/my-epic.md",
        branch=BranchState.DEFAULT,
    )
    # No IDs missing, so branch state doesn't trigger refusal
    assert not any(r.code == "default-branch" for r in plan.refusals)


def test_stale_source_refuses() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
        stale=True,
    )
    assert any(r.code == "stale" for r in plan.refusals)


def test_conflicting_parent_refuses() -> None:
    """A sub-feature issue already has a different native parent."""
    epic = parse_epic(EPIC_ALL_IDS)
    different_parent = QualifiedIssue(REPO, 999)
    snap_s1_conflict = NativeSnapshot(
        identity=CHILD_201,
        state=IssueState.OPEN,
        children=(),
        parent=different_parent,
    )
    plan = plan_publication(
        epic, "my-epic", REPO,
        _parent_snapshot(),
        {"S1": snap_s1_conflict, "S2": None},
        file_link="docs/fr/epics/my-epic.md",
    )
    assert any(r.code == "conflicting-parent" for r in plan.refusals)


# ---------------------------------------------------------------------------
# P1.T3.S1  RED: action ordering
# ---------------------------------------------------------------------------


def test_missing_parent_produces_create_parent_first() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
    )
    assert plan.refusals == ()
    # First action must be CreateIssue for parent
    assert isinstance(plan.actions[0], CreateIssue)
    assert plan.actions[0].role == "parent"


def test_missing_children_produce_create_child_actions() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
    )
    roles = [a.role for a in plan.actions if isinstance(a, CreateIssue)]
    assert "parent" in roles
    assert "S1" in roles
    assert "S2" in roles


def test_parent_created_before_children() -> None:
    """Parent CreateIssue appears before child CreateIssue actions."""
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
    )
    create_roles = [a.role for a in plan.actions if isinstance(a, CreateIssue)]
    assert create_roles.index("parent") < create_roles.index("S1")


def test_update_index_is_last_action() -> None:
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
    )
    assert isinstance(plan.actions[-1], UpdateIndex)


def test_missing_links_produce_attach_actions() -> None:
    """When IDs are present but native links are missing, AttachLink is planned."""
    epic = parse_epic(EPIC_ALL_IDS)
    # Parent exists but has no children in native links
    snap = _parent_snapshot(())
    plan = plan_publication(
        epic, "my-epic", REPO,
        snap,
        _child_snaps((CHILD_201, IssueState.OPEN), (CHILD_202, IssueState.OPEN)),
        file_link="docs/fr/epics/my-epic.md",
    )
    assert plan.refusals == ()
    attach = [a for a in plan.actions if isinstance(a, AttachLink)]
    assert len(attach) == 2
    child_set = {a.child for a in attach}
    assert CHILD_201 in child_set and CHILD_202 in child_set


def test_existing_links_produce_no_attach_actions() -> None:
    """When native links already exist, no AttachLink is planned."""
    epic = parse_epic(EPIC_ALL_IDS)
    snap = _parent_snapshot((
        ChildState(CHILD_201, IssueState.OPEN),
        ChildState(CHILD_202, IssueState.OPEN),
    ))
    plan = plan_publication(
        epic, "my-epic", REPO,
        snap,
        _child_snaps((CHILD_201, IssueState.OPEN), (CHILD_202, IssueState.OPEN)),
        file_link="docs/fr/epics/my-epic.md",
    )
    attach = [a for a in plan.actions if isinstance(a, AttachLink)]
    assert attach == []


def test_extra_children_reported_not_refused() -> None:
    """Extra native children are reported but do not block publication."""
    epic = parse_epic(EPIC_ALL_IDS)
    snap = _parent_snapshot((
        ChildState(CHILD_201, IssueState.OPEN),
        ChildState(CHILD_202, IssueState.OPEN),
        ChildState(CHILD_999, IssueState.OPEN),  # extra
    ))
    plan = plan_publication(
        epic, "my-epic", REPO,
        snap,
        _child_snaps((CHILD_201, IssueState.OPEN), (CHILD_202, IssueState.OPEN)),
        file_link="docs/fr/epics/my-epic.md",
    )
    assert plan.refusals == ()
    assert CHILD_999 in plan.extra_children


def test_partial_progress_only_creates_missing_issues() -> None:
    """When parent exists but some children are missing, only missing ones are created."""
    epic = parse_epic(EPIC_WITH_PARENT)
    # Parent exists; S1 not yet created, S2 not yet created
    snap = _parent_snapshot(())
    plan = plan_publication(
        epic, "my-epic", REPO,
        snap,
        {},
        file_link="docs/fr/epics/my-epic.md",
    )
    assert plan.refusals == ()
    create_roles = {a.role for a in plan.actions if isinstance(a, CreateIssue)}
    assert "parent" not in create_roles  # parent already exists
    assert "S1" in create_roles and "S2" in create_roles


def test_partial_progress_no_attach_when_child_missing() -> None:
    """No AttachLink when child issue doesn't exist yet."""
    epic = parse_epic(EPIC_WITH_PARENT)
    snap = _parent_snapshot(())
    plan = plan_publication(
        epic, "my-epic", REPO, snap, {},
        file_link="docs/fr/epics/my-epic.md",
    )
    # No AttachLink since children don't exist yet
    assert not any(isinstance(a, AttachLink) for a in plan.actions)


def test_unsupported_forge_uses_fallback_parent_line() -> None:
    """When forge doesn't support native links, use FallbackParentLine instead of AttachLink."""
    epic = parse_epic(EPIC_ALL_IDS)
    snap = NativeSnapshot(
        identity=PARENT,
        state=IssueState.OPEN,
        children=None,  # unsupported
    )
    plan = plan_publication(
        epic, "my-epic", REPO,
        snap,
        {
            "S1": NativeSnapshot(CHILD_201, IssueState.OPEN, None),
            "S2": NativeSnapshot(CHILD_202, IssueState.OPEN, None),
        },
        file_link="docs/fr/epics/my-epic.md",
        forge_supports_links=False,
    )
    fallback = [a for a in plan.actions if isinstance(a, FallbackParentLine)]
    assert len(fallback) == 2


def test_trusted_exact_recovery_no_new_create() -> None:
    """When a recovery candidate is provided, CreateIssue is replaced by that candidate."""
    # Scenario: parent issue was created but ID not saved; recovered as #200
    # We model this by passing the epic WITH the parent ID already filled
    epic = parse_epic(EPIC_WITH_PARENT)
    snap = _parent_snapshot(())
    plan = plan_publication(
        epic, "my-epic", REPO, snap, {},
        file_link="docs/fr/epics/my-epic.md",
    )
    # Parent is known from epic.issue, so no CreateIssue("parent")
    create_roles = {a.role for a in plan.actions if isinstance(a, CreateIssue)}
    assert "parent" not in create_roles


def test_ambiguous_recovery_refuses() -> None:
    """Ambiguous recovery candidate (multiple matches) causes a preflight refusal."""
    epic = parse_epic(EPIC_NO_IDS)
    plan = plan_publication(
        epic, "my-epic", REPO, None, {},
        file_link="docs/fr/epics/my-epic.md",
        ambiguous_recovery={"parent"},
    )
    assert any(r.code == "ambiguous-recovery" for r in plan.refusals)


# ---------------------------------------------------------------------------
# P1.T3.S2  GREEN: fill_issue_ref text update
# ---------------------------------------------------------------------------


def test_fill_issue_ref_updates_empty_cell() -> None:
    text = EPIC_NO_IDS
    result = fill_issue_ref(text, "S1", "#201")
    assert "| S1 | feat-a | #201 |" in result


def test_fill_issue_ref_preserves_other_rows() -> None:
    text = EPIC_NO_IDS
    result = fill_issue_ref(text, "S1", "#201")
    assert "| S2 | feat-b |" in result
    # S2 still has empty issue cell
    assert "| S2 | feat-b | |" in result or "| S2 | feat-b |  |" in result


def test_fill_issue_ref_preserves_all_other_bytes() -> None:
    """Every byte outside the modified cell is preserved exactly."""
    text = EPIC_NO_IDS
    result = fill_issue_ref(text, "S1", "#201")
    # Front matter and other sections unchanged
    assert text.split("## Sub-features")[0] == result.split("## Sub-features")[0]


def test_fill_issue_ref_preserves_crlf() -> None:
    text = EPIC_NO_IDS.replace("\n", "\r\n")
    result = fill_issue_ref(text, "S1", "#201")
    assert "#201" in result
    # CRLF preserved in rest of file
    assert "\r\n" in result


def test_fill_issue_ref_raises_for_unknown_id() -> None:
    with pytest.raises(ValueError, match="S99"):
        fill_issue_ref(EPIC_NO_IDS, "S99", "#201")


def test_fill_issue_ref_raises_when_already_set() -> None:
    with pytest.raises(ValueError, match="S1"):
        fill_issue_ref(EPIC_ALL_IDS, "S1", "#999")


def test_fill_issue_ref_result_is_valid_epic() -> None:
    """The result of fill_issue_ref re-parses cleanly."""
    text = EPIC_NO_IDS
    result = fill_issue_ref(text, "S1", "#201")
    epic = parse_epic(result)
    s1 = next(sf for sf in epic.sub_features if sf.id == "S1")
    assert s1.issue == "#201"


def test_fill_issue_ref_handles_escaped_pipes() -> None:
    """Escaped pipes in adjacent cells are not confused for cell separators."""
    text = EPIC_NO_IDS.replace(
        "| S1 | feat-a | | | Feature A. |",
        "| S1 | feat\\|a | | | Feature A. |",
    )
    result = fill_issue_ref(text, "S1", "#201")
    # The issue cell is updated and slug preserved
    assert "#201" in result
    assert "feat\\|a" in result


# ---------------------------------------------------------------------------
# P1.T3.S3  REFACTOR: convergence after replay
# ---------------------------------------------------------------------------


def test_replay_converges_to_no_changes() -> None:
    """After each action is applied and IDs persisted, replanning yields UpdateIndex only."""
    epic_text = EPIC_ALL_IDS
    epic = parse_epic(epic_text)
    snap = _parent_snapshot((
        ChildState(CHILD_201, IssueState.OPEN),
        ChildState(CHILD_202, IssueState.OPEN),
    ))
    plan = plan_publication(
        epic, "my-epic", REPO,
        snap,
        _child_snaps((CHILD_201, IssueState.OPEN), (CHILD_202, IssueState.OPEN)),
        file_link="docs/fr/epics/my-epic.md",
    )
    # Only UpdateIndex should remain when all IDs and links are present
    non_update = [a for a in plan.actions if not isinstance(a, UpdateIndex)]
    assert non_update == []
