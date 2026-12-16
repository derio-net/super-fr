"""The merge-ref witness (spec 2026-11-30-queue-followups-2 R8, R8a-R8d).

`merge_ref_proof` is pure: every input is read by its caller. One case proves a lone entry;
every other case breaks exactly one condition, and each alone leaves the slot unproven.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from fr.triage.model import QueueRecord
from fr.triage.queue_trust import Proof, merge_ref_proof, trust_since
from fr.triage.wave_queue import Combo

REPO = "example-org/demo"
PARENT = "a" * 40
HEAD = "b" * 40
COMBO_SHA = "c" * 40
SOURCE = "d" * 40
TREE = "e" * 40
SINCE = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
MERGED_AT = datetime(2026, 11, 30, 9, 30, tzinfo=UTC)  # the merge ref's committer date
NUMBER = 101


def _combo(**over: Any) -> Combo:
    fields: dict[str, Any] = {
        "slot": 1,
        "sha": COMBO_SHA,
        "parent": PARENT,
        "chain": ("a-batch",),
        "heads": (HEAD,),
        "base": PARENT,
    }
    fields.update(over)
    return Combo(**fields)


def _gate(name: str, **over: Any) -> dict[str, Any]:
    check = {
        "name": name,
        "workflow": "CI",
        "status": "completed",
        "conclusion": "success",
        "run_id": 7,
        "run_event": "pull_request",
        "run_created_at": "2026-11-30T10:05:00Z",
        "run_prs": [NUMBER],
        "run_pr_bases": {NUMBER: "main"},
    }
    check.update(over)
    return check


def _prove(**over: Any) -> Proof | None:
    args: dict[str, Any] = {
        "combo": _combo(),
        "number": NUMBER,
        "entry_head": HEAD,
        "default_now": PARENT,
        "since": SINCE,
        "merge_ref": (SOURCE, (PARENT, HEAD), TREE, MERGED_AT),
        "tree": TREE,
        "head_checks": [_gate("ci-ok"), _gate("lint")],
        "required": ["ci-ok"],
        "default_branch": "main",
        "peers": (NUMBER,),
    }
    args.update(over)
    return merge_ref_proof(**args)


def test_a_lone_entry_matching_its_green_merge_ref_is_proven() -> None:
    proof = _prove()
    assert proof == Proof(source=SOURCE, tree=TREE, since=SINCE, checks=("ci-ok",))


def test_with_no_required_names_every_check_is_a_gate_check() -> None:
    proof = _prove(required=[])
    assert proof is not None and proof.checks == ("ci-ok", "lint")


def test_not_proven_when_not_the_first_entry() -> None:
    """Built on the entry ahead (its parent is not the queue's base), every other condition
    met: `main` reads that parent, the merge ref is (parent, head) with the same tree."""
    ahead = "f" * 40
    assert _prove(
        combo=_combo(parent=ahead),
        default_now=ahead,
        merge_ref=(SOURCE, (ahead, HEAD), TREE, MERGED_AT),
    ) is None  # fmt: skip


def test_not_proven_when_the_combination_chains_two_entries() -> None:
    assert _prove(combo=_combo(chain=("x", "a-batch"))) is None
    assert _prove(combo=_combo(heads=(HEAD, "9" * 40))) is None


def test_not_proven_when_the_combination_tree_is_empty() -> None:
    assert _prove(tree="", merge_ref=(SOURCE, (PARENT, HEAD), "", MERGED_AT)) is None


def test_not_proven_when_the_merge_ref_source_is_empty() -> None:
    assert _prove(merge_ref=("", (PARENT, HEAD), TREE, MERGED_AT)) is None


def test_not_proven_when_main_moved() -> None:
    assert _prove(default_now="f" * 40) is None


def test_not_proven_when_no_queue_event_names_the_parent() -> None:
    assert _prove(since=None) is None


def test_not_proven_when_the_merge_ref_is_missing() -> None:
    assert _prove(merge_ref=None) is None


@pytest.mark.parametrize(
    "parents",
    [(HEAD, PARENT), (PARENT,), (PARENT, HEAD, "f" * 40), ("f" * 40, HEAD), (PARENT, "f" * 40)],
)
def test_not_proven_when_the_merge_ref_parents_differ(parents: tuple[str, ...]) -> None:
    assert _prove(merge_ref=(SOURCE, parents, TREE, MERGED_AT)) is None


def test_not_proven_when_the_tree_differs() -> None:
    assert _prove(merge_ref=(SOURCE, (PARENT, HEAD), "f" * 40, MERGED_AT)) is None


def test_not_proven_when_the_head_moved() -> None:
    assert _prove(entry_head="f" * 40) is None


@pytest.mark.parametrize(
    "gate",
    [
        _gate("ci-ok", conclusion="failure"),
        _gate("ci-ok", status="in_progress", conclusion=""),
        _gate("ci-ok", conclusion="cancelled"),
    ],
)
def test_not_proven_when_a_gate_check_is_not_green(gate: dict[str, Any]) -> None:
    assert _prove(head_checks=[gate]) is None


def test_not_proven_when_a_gate_check_is_missing() -> None:
    assert _prove(head_checks=[_gate("lint")]) is None
    assert _prove(head_checks=[], required=[]) is None


@pytest.mark.parametrize("missing", [{"workflow": ""}, {"run_id": 0}, {"run_id": None}])
def test_not_proven_when_a_gate_check_is_a_status_context(missing: dict[str, Any]) -> None:
    """No workflow or no run: not a check run of an Actions run, whatever its other fields
    say (each guard alone; event, PR and time all qualify)."""
    status = _gate("ci-ok", **missing)
    assert _prove(head_checks=[status]) is None
    # with no required names a status context beside a green run is a gate check too
    assert _prove(head_checks=[_gate("lint"), status], required=[]) is None


@pytest.mark.parametrize("event", ["push", "pull_request_target", "workflow_dispatch", ""])
def test_not_proven_when_a_run_is_not_pull_request(event: str) -> None:
    assert _prove(head_checks=[_gate("ci-ok", run_event=event)]) is None


def test_not_proven_when_a_run_was_created_before_since() -> None:
    early = _gate("ci-ok", run_created_at="2026-11-30T09:59:59Z")
    assert _prove(head_checks=[early]) is None


@pytest.mark.parametrize("stamp", ["", "not a time", "2026-11-30T10:05:00", None])
def test_not_proven_when_a_run_creation_time_is_unreadable(stamp: str | None) -> None:
    assert _prove(head_checks=[_gate("ci-ok", run_created_at=stamp)]) is None


def test_a_run_created_exactly_at_since_counts() -> None:
    assert _prove(head_checks=[_gate("ci-ok", run_created_at="2026-11-30T10:00:00Z")])


# ---------------- the run checked out the CURRENT merge ref (review p3-r1, p3-r2)


def test_not_proven_when_a_run_after_since_predates_the_merge_ref_commit() -> None:
    """GitHub recomputes `refs/pull/<n>/merge` asynchronously after a base push: a run
    created after T but before the current merge-ref commit was written may have checked
    out the stale merge (old base, head). Only a run created at or after max(T, the merge
    ref's committer date) checked out this merge (or a later identical one)."""
    late_merge = (SOURCE, (PARENT, HEAD), TREE, datetime(2026, 11, 30, 10, 10, tzinfo=UTC))
    assert _prove(merge_ref=late_merge) is None  # the run was created at 10:05
    on_time = _gate("ci-ok", run_created_at="2026-11-30T10:10:00Z")
    assert _prove(merge_ref=late_merge, head_checks=[on_time]) is not None


def test_not_proven_when_the_pr_was_retargeted_after_its_run() -> None:
    """`run_prs == [n]` binds the run to the PR number, not its base. Retargeting the PR
    onto the parent after its run recomputes the merge ref, so the merge-ref commit is
    newer than the run: the run tested the merge with the OLD base, and proves nothing."""
    retargeted = (SOURCE, (PARENT, HEAD), TREE, datetime(2026, 11, 30, 10, 20, tzinfo=UTC))
    run = _gate("ci-ok", run_created_at="2026-11-30T10:15:00Z")  # after T, before retarget
    assert _prove(merge_ref=retargeted, head_checks=[run]) is None


def test_not_proven_when_the_merge_ref_commit_date_is_unreadable() -> None:
    assert _prove(merge_ref=(SOURCE, (PARENT, HEAD), TREE, None)) is None


def test_every_check_of_a_gate_name_must_qualify() -> None:
    """Two workflows report one gate name: an older run of either breaks the witness."""
    other = _gate("ci-ok", workflow="Other", run_created_at="2026-11-29T10:00:00Z")
    assert _prove(head_checks=[_gate("ci-ok"), other]) is None


# --------------------------------------------- the run is THIS PR's (review p3-sec1)


def test_not_proven_when_the_run_is_another_prs() -> None:
    """A green `pull_request` run on the same head sha from another PR (the branch tip
    opened against another base) witnesses nothing for this PR's merge."""
    assert _prove(head_checks=[_gate("ci-ok", run_prs=[202])]) is None


def test_not_proven_when_the_run_lists_this_pr_and_another() -> None:
    """A run GitHub associates with two PRs cannot say which merge it tested."""
    assert _prove(head_checks=[_gate("ci-ok", run_prs=[NUMBER, 202])]) is None


@pytest.mark.parametrize("prs", [[], None, "101", [str(NUMBER)]])
def test_not_proven_when_the_run_lists_no_pr(prs: Any) -> None:
    """A fork PR's run (GitHub lists no fork PR), or a record without the field."""
    assert _prove(head_checks=[_gate("ci-ok", run_prs=prs)]) is None
    record = {k: v for k, v in _gate("ci-ok").items() if k != "run_prs"}
    assert _prove(head_checks=[record]) is None


def test_not_proven_when_a_newer_run_after_since_is_not_this_prs() -> None:
    """`commit_checks` keeps the latest run per (workflow, name): a newer run of the gate
    name created after T by another PR, or another event, is the one read, and it is not
    skipped for an older matching run."""
    other_pr = _gate("ci-ok", run_prs=[202], run_created_at="2026-11-30T10:30:00Z")
    assert _prove(head_checks=[other_pr]) is None
    other_event = _gate(
        "ci-ok", run_event="push", run_prs=[], run_created_at="2026-11-30T10:30:00Z"
    )
    assert _prove(head_checks=[other_event]) is None
    # a matching run beside a newer failing one of another workflow: unproven
    failing = _gate("ci-ok", workflow="Other", conclusion="failure", run_prs=[202],
                    run_created_at="2026-11-30T10:30:00Z")  # fmt: skip
    assert _prove(head_checks=[_gate("ci-ok"), failing]) is None


# ------------------------------- no other PR shares the head branch (l-security-r1)


@pytest.mark.parametrize("peers", [(NUMBER, 202), (202,), (), None])
def test_not_proven_unless_this_pr_alone_has_the_head_branch(peers: Any) -> None:
    """GitHub fills a run's `pull_requests` by matching the head branch, so a run triggered
    by PR 202 (same head, another base, closed since) can list only this PR. Any other PR,
    open or closed, with this head branch, or an unreadable list (None), proves nothing."""
    assert _prove(peers=peers) is None


@pytest.mark.parametrize(
    "bases",
    [{}, {NUMBER: "develop"}, {202: "main"}, None, {NUMBER: ""}],
    ids=["empty", "another-base", "another-pr", "missing", "blank"],
)
def test_not_proven_unless_the_run_names_the_default_branch_as_the_pr_base(bases: Any) -> None:
    assert _prove(head_checks=[_gate("ci-ok", run_pr_bases=bases)]) is None
    record = {k: v for k, v in _gate("ci-ok").items() if k != "run_pr_bases"}
    assert _prove(head_checks=[record]) is None


# ------------------------------------------------------------------ trust_since (R8b)


def _record(base: str, *events: dict[str, Any]) -> QueueRecord:
    return QueueRecord.model_validate(
        {"repo": REPO, "wave": 1, "scope": "s", "base": base, "events": list(events)}
    )


def _land(at: str, main: str) -> dict[str, Any]:
    return {"kind": "queue_land", "at": at, "main": main, "entries": [{"batch": "x"}]}


OPEN = {"kind": "queue_open", "at": "2026-11-30T08:00:00Z"}


def test_since_is_the_latest_land_onto_the_parent_else_its_open() -> None:
    at = datetime.fromisoformat
    # the queue opened on the parent and landed nothing: its open
    assert trust_since(_record(PARENT, OPEN), PARENT) == at("2026-11-30T08:00:00+00:00")
    # a land moved main to the parent: that land, not the open
    record = _record(
        "f" * 40,
        OPEN,
        _land("2026-11-30T09:00:00Z", "9" * 40),
        _land("2026-11-30T09:30:00Z", PARENT),
    )
    assert trust_since(record, PARENT) == at("2026-11-30T09:30:00+00:00")
    # the latest land onto the parent wins over an earlier one
    record = _record(
        PARENT,
        OPEN,
        _land("2026-11-30T09:00:00Z", PARENT),
        _land("2026-11-30T09:30:00Z", PARENT),
    )
    assert trust_since(record, PARENT) == at("2026-11-30T09:30:00+00:00")


def test_since_is_none_when_no_event_names_the_parent() -> None:
    assert trust_since(_record("f" * 40, OPEN), PARENT) is None
    assert trust_since(_record(PARENT), PARENT) is None  # no queue_open recorded
    record = _record("f" * 40, OPEN, _land("2026-11-30T09:00:00Z", "9" * 40))
    assert trust_since(record, PARENT) is None


def test_a_record_with_no_open_trusts_from_its_first_event_on_its_base() -> None:
    """p4-r8 (gates-and-queue R28): nothing writes `queue_open` now; a record starts with its
    first event at `base`, so that event is when the queue read main at the base, and a new
    record's first landing can be merge-ref trusted (R8b)."""
    at = datetime.fromisoformat
    halt = {"kind": "queue_halt", "at": "2026-11-30T08:05:00Z", "state": "held",
            "detail": "x", "land": "push", "main": PARENT}  # fmt: skip
    retry = {"kind": "queue_retry", "at": "2026-11-30T08:10:00Z", "detail": "operator"}
    assert trust_since(_record(PARENT, halt, retry), PARENT) == at("2026-11-30T08:05:00+00:00")
    assert trust_since(_record("f" * 40, halt), PARENT) is None  # started on another base
