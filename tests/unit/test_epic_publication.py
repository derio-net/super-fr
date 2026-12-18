"""Pure preflight and replay of each acknowledged publication action (R12–15)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.epic.index import render_index
from fr.epic.model import parse_epic
from fr.epic.publication import (
    AttachLink,
    BranchState,
    CreateIssue,
    FallbackParentLine,
    IssueEvidence,
    PublicationPlan,
    SaveIssue,
    UpdateIndex,
    creation_marker,
    fill_issue_ref,
    plan_publication,
)
from fr.issue_relations import ChildState, IssueState, NativeSnapshot, QualifiedIssue

from tests.unit.epic_helpers import EPIC

REPO = "derio-net/super-fr"
LINK = f"https://github.com/{REPO}/blob/main/{ARTIFACT_ROOT}/epics/demo.md"
P, A, B, EXTRA = (QualifiedIssue(REPO, n) for n in (200, 201, 202, 999))
WITH_PARENT = EPIC.replace("fr_schema: 1", f"issue: {P}\nfr_schema: 1")
ALL = WITH_PARENT.replace("first | |", "first | #201 |").replace("second | |", "second | #202 |")


def issue(
    identity: QualifiedIssue,
    body: str = "",
    *,
    children: tuple[QualifiedIssue, ...] | None = (),
    parent: QualifiedIssue | None = None,
) -> IssueEvidence:
    kids = None if children is None else tuple(ChildState(c, IssueState.OPEN) for c in children)
    return IssueEvidence(NativeSnapshot(identity, IssueState.OPEN, kids, parent), body, False, True)


def plan(text: str, *issues: IssueEvidence, **options: Any) -> PublicationPlan:
    defaults: dict[str, Any] = dict(
        file_link=LINK,
        branch=BranchState.SAFE,
        placement="repo",
        writes_enabled=True,
        source_ready=True,
        epic_closed=False,
        native_links=True,
        authoritative=None,
        recovery={"parent": (), "S1": (), "S2": ()},
    )
    return plan_publication(
        parse_epic(text),
        "demo",
        REPO,
        existing={i.native.identity: i for i in issues},
        **(defaults | options),
    )


@pytest.mark.parametrize(
    ("options", "reason"),
    [
        ({"writes_enabled": False}, "disabled"),
        ({"placement": "stealth"}, "disabled"),
        ({"epic_closed": True}, "closed epic"),
        ({"source_ready": False}, "dirty or stale"),
        ({"recovery": {}}, "incomplete"),
    ],
)
def test_refuse_before_creation(options: dict[str, Any], reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        plan(EPIC, **options)


@pytest.mark.parametrize("placement", ["repo", "quiet"])
@pytest.mark.parametrize("branch", [BranchState.DEFAULT, BranchState.UNKNOWN, BranchState.DETACHED])
def test_unsafe_branch_blocks_id_writes_not_refresh(branch: BranchState, placement: str) -> None:
    with pytest.raises(ValueError, match="cannot save"):
        plan(WITH_PARENT, issue(P), branch=branch, placement=placement)
    refresh = plan(
        ALL,
        issue(P, children=(A, B)),
        issue(A, parent=P),
        issue(B, parent=P),
        branch=branch,
        placement=placement,
    )
    assert refresh.actions == (UpdateIndex(True, None),)


def test_recover_each_interrupted_create_then_replan_until_no_writes() -> None:
    text = EPIC
    saved: list[IssueEvidence] = []
    for role, identity in [("parent", P), ("S1", A), ("S2", B)]:
        preview = plan(text, *saved)
        create = preview.actions[0]
        assert isinstance(create, CreateIssue) and create.role == role
        assert preview.actions[-1] == UpdateIndex(True, None)
        created = issue(identity, "authored\n" + create.marker)
        scan = {"parent": (), "S1": (), "S2": (), role: (created,)}
        retry = plan(text, *saved, recovery=scan)
        assert retry.actions[0] == SaveIssue(role, identity)
        assert create not in retry.actions
        text = fill_issue_ref(text, role, str(identity))
        saved.append(created)
    assert plan(text, *saved).actions == (
        AttachLink("S1"),
        AttachLink("S2"),
        UpdateIndex(True, None),
    )
    linked = plan(text, issue(P, children=(A, EXTRA)), issue(A, parent=P), issue(B))
    assert linked.extra_children == (EXTRA,) and linked.missing_links == (B,)
    assert linked.actions == (AttachLink("S2"), UpdateIndex(True, None))
    index = render_index(parse_epic(text), "demo", LINK, repo=REPO)
    done = plan(
        text,
        issue(P, "authored\n" + index, children=(B, A)),
        issue(A, parent=P),
        issue(B, parent=P),
    )
    assert done.actions == () and not done.missing_links and not done.unchecked


def test_recovery_identity_cannot_come_from_index_content() -> None:
    marker = creation_marker(REPO, "other", "S1")
    with pytest.raises(ValueError, match="reserved marker"):
        render_index(parse_epic(WITH_PARENT.replace("The brief.", marker)), "demo", LINK, repo=REPO)
    index = render_index(parse_epic(EPIC), "demo", LINK, repo=REPO)
    injected = index.replace("The brief.", creation_marker(REPO, "demo", "S1"))
    with pytest.raises(ValueError, match="adopt"):
        plan(WITH_PARENT, issue(P), recovery={"S1": (issue(A, injected),), "S2": ()})


def test_contradictory_native_reads_and_reverse_edges_refuse_before_writes() -> None:
    for root, child in [(issue(P, children=(A,)), issue(A)), (issue(P), issue(A, parent=P))]:
        with pytest.raises(ValueError, match="inconsistent"):
            plan(ALL, root, child, issue(B))
    with pytest.raises(ValueError, match="cycle"):
        plan(ALL, issue(P, parent=A), issue(A, children=(P,)), issue(B))


def test_duplicate_canonical_issue_is_not_renderable() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        render_index(
            parse_epic(ALL.replace("#202", "Derio-Net/super-fr#201")), "demo", LINK, repo=REPO
        )


def test_ambiguous_untrusted_wrong_role_and_pr_recovery_refuse() -> None:
    match = issue(P, creation_marker(REPO, "demo", "parent"))
    for candidates in [
        (match, match),
        (replace(match, is_pr=True),),
        (replace(match, trusted_author=False),),
        (issue(P, creation_marker(REPO, "demo", "S1")),),
        (issue(P, "same title"),),
        (issue(QualifiedIssue("foreign/repo", 200), match.body),),
    ]:
        with pytest.raises(ValueError, match="ambiguous|adopt|identity"):
            plan(EPIC, recovery={"parent": candidates, "S1": (), "S2": ()})


@pytest.mark.parametrize(
    "bad", ["#200", "#201", "Derio-Net/super-fr#201", "foreign/repo#202", "#0", "garbage"]
)
def test_reject_invalid_self_and_duplicate_members(bad: str) -> None:
    with pytest.raises(ValueError):
        plan(ALL.replace("#202", bad), issue(P), issue(A), issue(B))


def test_no_parent_creation_when_existing_child_cannot_be_reparented() -> None:
    for text in [ALL, ALL.replace(f"issue: {P}\n", "")]:
        with pytest.raises(ValueError, match="different native parent"):
            plan(text, issue(P), issue(A, parent=EXTRA), issue(B))


def test_missing_or_unreadable_is_not_unsupported() -> None:
    for evidence in [
        (issue(A), issue(B)),
        (issue(P), issue(A)),
        (issue(P), issue(A, children=None), issue(B)),
        (issue(P, children=(A, A)), issue(A), issue(B)),
        (issue(P, children=(P,)), issue(A), issue(B)),
        (issue(P), replace(issue(A), native=NativeSnapshot(A, IssueState.UNKNOWN, ())), issue(B)),
    ]:
        with pytest.raises(ValueError, match="snapshot|invalid native"):
            plan(ALL, *evidence)
    with pytest.raises(ValueError, match="identity"):
        plan_publication(
            parse_epic(ALL),
            "demo",
            REPO,
            existing={P: issue(P), A: issue(B), B: issue(B)},
            recovery={},
            file_link=LINK,
            authoritative=None,
            branch=BranchState.SAFE,
            placement="repo",
            writes_enabled=True,
            epic_closed=False,
            source_ready=True,
            native_links=True,
        )


def test_drift_precedes_child_creation_and_link_writes() -> None:
    old = render_index(parse_epic(EPIC), "demo", LINK, repo=REPO)
    divergent = old.replace("The brief.", "Manual edit.")
    with pytest.raises(ValueError, match="reconcile"):
        plan(WITH_PARENT, issue(P, divergent), authoritative=old)
    with pytest.raises(ValueError, match="malformed"):
        plan(WITH_PARENT, issue(P, "<!-- fr-epic:demo -->"))
    preview = plan(ALL, issue(P, old), issue(A), issue(B), authoritative=old)
    assert preview.actions[-1] == UpdateIndex(False, old)


def test_unsupported_uses_one_parent_line_and_rejects_conflicts() -> None:
    index = render_index(parse_epic(ALL), "demo", LINK, repo=REPO)
    parent = issue(P, index, children=None)
    first = issue(A, "author\nPart of #200", children=None)
    missing = plan(
        ALL,
        parent,
        first,
        issue(B, "Part of the migration is complete.", children=None),
        native_links=False,
    )
    assert missing.unchecked and missing.actions == (FallbackParentLine("S2"),)
    complete = plan(ALL, parent, first, issue(B, f"Part of {P}", children=None), native_links=False)
    assert complete.actions == ()
    with pytest.raises(ValueError, match="conflicting"):
        plan(ALL, parent, first, issue(B, "Part of #300", children=None), native_links=False)
    with pytest.raises(ValueError, match="conflicting"):
        plan(
            ALL,
            parent,
            first,
            issue(B, "Part of org/subgroup/project#200", children=None),
            native_links=False,
        )
    with pytest.raises(ValueError, match="conflicting"):
        plan(
            ALL,
            parent,
            first,
            issue(B, "Part of #200\nPart of #200", children=None),
            native_links=False,
        )


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_preserve_indented_front_matter(newline: str) -> None:
    text = EPIC.replace("fr_schema", "  fr_schema").replace("\n", newline)
    assert fill_issue_ref(text, "parent", str(P)) == text.replace(
        "  fr_schema", f"  issue: {P}{newline}  fr_schema"
    )


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize(
    "field", ["", "issue:  # no parent yet\n", "issue: null # no parent yet\n"]
)
def test_parent_write_preserves_yaml_comments_and_reparses(newline: str, field: str) -> None:
    source = EPIC.replace("fr_schema: 1", field + "fr_schema: 1 # keep").replace("\n", newline)
    result = fill_issue_ref(source, "parent", str(P))
    assert parse_epic(result).issue == str(P)
    assert result.replace(str(P), "", 1) == (
        source.replace("issue: null", "issue: ")
        if "null" in field
        else source.replace("issue:", "issue: ")
        if field
        else source.replace("fr_schema", "issue: " + newline + "fr_schema")
    )
    with pytest.raises(ValueError, match="already"):
        fill_issue_ref(result, "parent", str(A))


def test_use_parser_line_not_fenced_example_and_preserve_padding() -> None:
    text = EPIC.replace("The brief.", "```\n## Sub-features\n| S1 | fake | | | example |\n```")
    text = text.replace(
        "| S1 | first | | | The first. |", "  | S1 | a\\|b | | | A\\|B |   "
    ).replace("\n", "\r\n")
    result = fill_issue_ref(text, "S1", "#201")
    assert result == text.replace("a\\|b | |", "a\\|b | #201 |")
    assert parse_epic(result).sub_features[0].issue == "#201"
    for role in ["S1", "S99"]:
        with pytest.raises(ValueError, match=role):
            fill_issue_ref(result, role, "#299")
