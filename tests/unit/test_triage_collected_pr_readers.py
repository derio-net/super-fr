"""Readers that take every collected PR through `Facts.collected_prs` / `find_pr`
(spec 2026-12-01-restart-fresh-sessions R10, R12): each sees a PR filed only under an issue's
`prs`, in `judged_prs` or in `gated_prs`, and keys a PR by (repo, number)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from fr.triage import kanban
from fr.triage.batch import _branch_prs
from fr.triage.batch_drive_types import LivePr
from fr.triage.check import classify
from fr.triage.components import Linker
from fr.triage.model import Batch, Facts, Judgements
from fr.triage.probe import _live_heads
from fr.triage.snapshot import _all_prs
from fr.triage.views import archive_conflict_needs
from fr.triage.wave_driver_reads import ReadsMixin
from fr.triage.wave_driver_snapshot import SnapshotMixin

REPO = "o/r"
OTHER = "o/s"
DISPATCH = {
    "kind": "dispatch", "at": "2026-11-01T00:00:00Z", "runner": "hand", "handle": "h",
    "branch": "batch/a",
}  # fmt: skip


def _pr(number: int, *, repo: str = REPO, state: str = "OPEN", **kw: Any) -> dict[str, Any]:
    return {
        "repo": repo, "number": number, "title": "t", "state": state, "is_draft": False,
        "url": f"https://example.com/{repo}/pull/{number}", **kw,
    }  # fmt: skip


def _issue(number: int, *, repo: str = REPO, prs: list[dict[str, Any]] | None = None) -> dict:
    return {
        "repo": repo, "number": number, "title": "i", "state": "open",
        "url": f"https://example.com/{repo}/issues/{number}", "author_association": "OWNER",
        "prs": prs or [],
    }  # fmt: skip


def _facts(*, issues: list[dict[str, Any]] | None = None, **lists: list[dict[str, Any]]) -> Facts:
    return Facts.model_validate({
        "schema": 3, "scope": "o--r", "kind": "repo", "repos": [REPO],
        "collected_at": "2026-12-01T00:00:00+00:00",
        "issues": issues if issues is not None else [_issue(1)], **lists,
    })  # fmt: skip


def _judgements(*keys: str, batches: list[dict[str, Any]] | None = None) -> Judgements:
    return Judgements.model_validate({
        "schema": 11, "tiers": [{"n": 1, "title": "x"}],
        "issues": {k: {"tier": 1} for k in keys}, "batches": batches or [],
    })  # fmt: skip


def _batch(events: list[dict[str, Any]]) -> dict[str, Any]:
    return {"id": "a", "title": "a", "ids": ["r#1"], "events": events}


# ------------------------------------------------------------------ check, snapshot


def test_a_judged_key_naming_a_pr_only_in_gated_prs_is_found_not_orphaned() -> None:
    facts = _facts(gated_prs=[_pr(9, state="MERGED")])

    result = classify(facts, _judgements("r#1", "r#9"))

    assert result.orphaned == [] and result.unreachable == []


def test_a_judged_key_naming_a_pr_only_in_an_issues_prs_is_found_not_orphaned() -> None:
    facts = _facts(issues=[_issue(1, prs=[_pr(9, state="MERGED")])])

    result = classify(facts, _judgements("r#1", "r#9"))

    assert result.orphaned == [] and result.unreachable == []


def test_the_snapshot_covers_a_pr_only_in_judged_prs_or_gated_prs() -> None:
    facts = _facts(judged_prs=[_pr(4, state="MERGED")], gated_prs=[_pr(5, state="MERGED")])

    assert {(p.repo, p.number) for p in _all_prs(facts)} == {(REPO, 4), (REPO, 5)}


# ------------------------------------------------------------------ the switched readers


def test_live_heads_include_an_open_archive_pr_filed_only_under_an_issue() -> None:
    archive = _pr(7, head_ref="chore/archive-2026-12-01", head_oid="abc123")
    facts = _facts(issues=[_issue(1, prs=[archive])])

    assert _live_heads(facts, _judgements("r#1")) == {REPO: ["abc123"]}


def test_branch_prs_find_a_dispatch_branch_pr_filed_only_under_a_non_member_issue() -> None:
    mine = _pr(8, head_ref="batch/a", created_at="2026-11-02T00:00:00Z")
    facts = _facts(issues=[_issue(1), _issue(2, prs=[mine])])
    batch = Batch.model_validate(_batch([DISPATCH]))

    assert [p.number for p in _branch_prs(batch, facts)] == [8]


def test_branch_prs_find_a_dispatch_branch_pr_filed_only_in_judged_prs() -> None:
    mine = _pr(8, head_ref="batch/a", created_at="2026-11-02T00:00:00Z", state="MERGED")
    facts = _facts(judged_prs=[mine])
    batch = Batch.model_validate(_batch([DISPATCH]))

    assert [p.number for p in _branch_prs(batch, facts)] == [8]


def test_the_linker_links_a_pr_filed_only_under_an_issue() -> None:
    facts = _facts(issues=[_issue(1, prs=[_pr(12, state="MERGED")])])

    assert Linker.from_facts(facts).keys["r#12"] == f"https://example.com/{REPO}/pull/12"


def test_kanban_archive_prs_see_an_archive_pr_filed_under_an_issue() -> None:
    archive = _pr(7, head_ref="chore/archive-2026-12-01", head_oid="abc123")
    facts = _facts(issues=[_issue(1, prs=[archive])])

    assert [p.number for p in kanban._archive_prs(REPO, facts)] == [7]
    assert kanban._archive_prs(OTHER, facts) == []


def test_archive_conflict_needs_see_an_archive_pr_filed_under_an_issue() -> None:
    archive = _pr(7, head_ref="chore/archive-2026-12-01", head_oid="abc123")
    facts = _facts(issues=[_issue(1, prs=[archive])])
    held = {"kind": "archive_conflict", "at": "2026-11-05T00:00:00Z", "head": "abc123", "pr": 7,
            "delivered": "held"}  # fmt: skip
    judgements = _judgements("r#1", batches=[_batch([DISPATCH, held])])

    (need,) = archive_conflict_needs(facts, judgements, {"a": REPO}, {})

    assert need.kind == "archive-conflict" and need.href == f"https://example.com/{REPO}/pull/7"


# ------------------------------------------------------------------ the driver's reads


class _Client:
    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return {"state": "OPEN", "head_oid": "h1", "body": ""}

    def pr_required_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        return []


def _driver() -> Any:
    live = LivePr(number=5, state="OPEN", draft=False, head="h1", trusted=True)
    return SimpleNamespace(
        yes=False, scope=SimpleNamespace(name="o--r", kind="repo"),
        client=lambda facts, repo: _Client(),
        ports=SimpleNamespace(live_head_prs=lambda client, repo, branch, allowed: [live]),
        _ci_none=lambda repo: False, _export_files=lambda repo, head: (),
        _orphan=ReadsMixin._orphan, _fetched_reader=lambda repo: SimpleNamespace(
            remote_branch_exists=lambda branch: False, reach_commit=lambda *a: False),
        _cancelled_only=lambda client, repo, pr, handed: pr,
        _closeout_approval=lambda *a: None,
    )  # fmt: skip


def test_the_closeout_check_lookup_finds_a_pr_filed_under_an_issue() -> None:
    green = _pr(5, state="OPEN", head_oid="h1", checks={"pass": 2})
    facts = _facts(issues=[_issue(1, prs=[green])])
    judgements = Judgements.model_validate({
        "schema": 10, "tiers": [{"n": 1, "title": "x"}], "issues": {"r#1": {"tier": 1}},
        "closeouts": [{"repo": REPO, "item": "i1", "branch": "chore/closeout-x",
                       "at": "2026-11-05T00:00:00Z"}],
    })  # fmt: skip
    from datetime import UTC, datetime

    reads = SnapshotMixin._collected_reads(
        _driver(), facts, judgements, {}, [], set(), datetime.now(UTC)
    )

    assert reads["collected_prs"]["i1"].checks == "green"


def _export_judgements() -> Judgements:
    return Judgements.model_validate({
        "schema": 11, "tiers": [{"n": 1, "title": "x"}], "issues": {"r#1": {"tier": 1}},
        "batches": [_batch([DISPATCH]) | {"wave": 1}],
        "exports": [{"wave": "1", "repo": REPO, "at": "2026-11-05T00:00:00Z", "pr": 5,
                     "head": "h1"}],
    })  # fmt: skip


def test_export_checks_are_keyed_by_repo_and_number_not_by_number_alone() -> None:
    # PR 5 of the other repo is failing and listed first; this repo's PR 5 is green.
    other = _pr(5, repo=OTHER, head_oid="h1", checks={"fail": 1})
    mine = _pr(5, head_oid="h1", checks={"pass": 2})
    facts = _facts(prs=[other], gated_prs=[mine])

    prs, _ = ReadsMixin._export_reads(
        _driver(), facts, _export_judgements(), {"a": REPO}, frozenset({"1"}), {REPO: "d/s"}
    )

    assert [p.checks for p in prs.values()] == ["green"]


def test_export_orphans_of_one_repo_ignore_the_same_number_in_another() -> None:
    recorded_elsewhere = _pr(5, repo=OTHER, head_ref="chore/triage-state-wave-1")
    facts = _facts(prs=[recorded_elsewhere])
    judgements = _judgements("r#1")

    _, orphans = ReadsMixin._export_reads(
        _driver(), facts, judgements, {"a": REPO}, frozenset(), {REPO: "d/s"}
    )

    assert orphans == {}
