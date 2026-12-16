"""The wave driver's pure pass (wave-driver spec §B, §C; Test Plan 2, 3, 4, 11).

`fr.triage.batch_drive.drive_pass` is a function of a `Snapshot` alone: no
forge, no runner, no git, no clock. Every test here builds a snapshot by hand
and reads the ordered actions it returns.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.triage.approval import First, Unlabelled
from fr.triage.batch import ForeignPr, QueueEntry, batch_item_id
from fr.triage.batch_drive import (
    CLOSEOUT_FALLBACK,
    Action,
    IdleSession,
    LivePr,
    Snapshot,
    action_line,
    attributed,
    checks_verdict,
    closeout_brief,
    closeout_item_id,
    default_selection,
    drive_pass,
    find_run,
    housekeeping_branch,
    idle_session,
    is_archived,
    is_finished,
    summary_line,
    unfinished_waves,
    wave_group,
)
from fr.triage.model import Batch, CursorPosition, PullRequest
from fr.triage.wave_queue import QueueConfig

pytestmark = pytest.mark.own_artifacts

REPO = "derio-net/super-fr"
SID = "s-11111111"  # this scope's id: the export head names it (gh#1101)
NOW = datetime(2026, 10, 2, 12, 0, tzinfo=UTC)
DISPATCHED = "2026-10-01T10:00:00Z"
RUNS = f"{ARTIFACT_ROOT}/runs"


def _batch(bid: str, n: int, *, wave: int | None = 1, **kw: Any) -> Batch:
    doc: dict[str, Any] = {"id": bid, "title": bid, "ids": [f"super-fr#{n}"], "wave": wave, **kw}
    return Batch.model_validate(doc)


def _dispatched(bid: str, n: int, **kw: Any) -> Batch:
    skill = kw.get("skill", "goal")
    branch = f"{'fix' if skill == 'debug' else 'feat'}/batch-{bid}"
    events = [
        {"kind": "dispatch", "at": DISPATCHED, "runner": "fake", "handle": "h", "branch": branch},
        *kw.pop("events", []),
    ]
    return _batch(bid, n, events=events, **kw)


def _pr(bid: str, n: int, head: str = "", **kw: Any) -> PullRequest:
    return PullRequest(
        repo=REPO,
        number=n,
        title=bid,
        state=kw.pop("state", "OPEN"),
        is_draft=False,
        url=f"https://github.com/{REPO}/pull/{n}",
        head_ref=kw.pop("head_ref", f"feat/batch-{bid}"),
        head_oid=head or f"head-{bid}",
        **kw,
    )


DELIVERED = CursorPosition(run="r", step="deliver", kind="deliver-done")


def _live(n: int, head: str, **kw: Any) -> LivePr:
    return LivePr(number=n, state=kw.pop("state", "OPEN"), draft=kw.pop("draft", False),
                  head=head, checks=kw.pop("checks", "green"), **kw)  # fmt: skip


MAIN_SHA = "m" * 40


def _snap(
    batches: Sequence[Batch],
    stages: dict[str, str],
    *,
    live: dict[str, LivePr] | None = None,
    repos: dict[str, str] | None = None,
    **kw: Any,
) -> Snapshot:
    queue = tuple(
        QueueEntry(batch=b, pr=_pr(b.id, 1000 + i)) for i, b in enumerate(batches)
        if stages.get(b.id) == "pr-open"
    )  # fmt: skip
    live = live if live is not None else {
        e.batch.id: _live(e.pr.number, e.pr.head_oid) for e in queue
    }  # fmt: skip
    kw.setdefault("default_branch", {REPO: "main"})
    kw.setdefault("scope_id", SID)
    kw.setdefault("wave_queues", {REPO: QueueConfig()})  # every repo's merges are the queue's
    # Every queued PR carries the operator's label unless a test says otherwise
    # (merge-train-safety §A): the walk's approval gate has its own tests.
    kw.setdefault("approvals", {e.batch.id: First(e.pr.head_oid) for e in queue})
    kw.setdefault("cursors", {bid: (p.head, DELIVERED, "read") for bid, p in live.items()})
    return Snapshot(
        batches=tuple(batches),
        stages=stages,  # type: ignore[arg-type]
        queue=queue,
        live=live,
        repos=repos if repos is not None else {b.id: REPO for b in batches},
        now=kw.pop("now", NOW),
        **kw,
    )


def _kinds(actions: Sequence[Action]) -> list[tuple[str, str]]:
    return [(a.kind, a.batch) for a in actions]


# ------------------------------------------------------------ dispatch (R3)


def test_the_in_flight_cap_holds_and_waves_go_in_order() -> None:
    batches = [
        _batch("w2-a", 1, wave=2),
        _batch("w1-c", 2, wave=1),
        _batch("w1-a", 3, wave=1),
        _batch("w1-b", 4, wave=1, order=1),
        _batch("w2-b", 5, wave=2),
        _batch("w1-d", 6, wave=1),
    ]
    stages = {b.id: "proposed" for b in batches}
    got = drive_pass(_snap(batches, stages, max_inflight=4))
    # wave first, then merge order (explicit `order` first), then id
    assert _kinds(got.actions) == [
        ("dispatch", "w1-b"),
        ("dispatch", "w1-a"),
        ("dispatch", "w1-c"),
        ("dispatch", "w1-d"),
        ("held", "w2-a"),
        ("held", "w2-b"),
    ]
    assert got.summary.in_flight == 4 and got.summary.pending == 2


def test_in_flight_batches_count_against_the_cap() -> None:
    batches = [_dispatched("old", 1), _batch("new", 2), _batch("newer", 3)]
    stages = {"old": "dispatched", "new": "proposed", "newer": "proposed"}
    got = drive_pass(_snap(batches, stages, max_inflight=2))
    assert _kinds(got.actions) == [("dispatch", "new"), ("held", "newer")]
    # a slot this pass's own dispatch took is named with the rest
    assert got.actions[-1].detail == "the in-flight cap (2) is full: new, old"


def test_a_batch_the_cap_holds_says_so_and_names_the_occupants() -> None:
    """gh#913: with the cap full of unselected batches, the selection's summary reads
    idle (in flight 0, pending 2); the plan must say what holds it."""
    others = [_dispatched(f"o{n}", n) for n in range(1, 5)]
    batches = [*others, _batch("new-a", 5), _batch("new-b", 6)]
    stages = {**{b.id: "dispatched" for b in others}, "new-a": "proposed", "new-b": "proposed"}
    got = drive_pass(_snap(batches, stages, selected=frozenset({"new-a", "new-b"})))
    assert [action_line(a) for a in got.actions] == [
        "held new-a: the in-flight cap (4) is full: o1, o2, o3, o4",
        "held new-b: the in-flight cap (4) is full: o1, o2, o3, o4",
    ]
    assert got.summary.in_flight == 0 and got.summary.pending == 2


def test_a_rejected_batch_is_blocked_before_the_dependency_and_cap_checks() -> None:
    """Triage-intake R6: counted, never merely waiting, and the drive is not done."""
    others = [_dispatched(f"o{n}", n) for n in range(1, 5)]
    batches = [*others, _batch("waits", 5, after=["o1"]), _batch("free", 6)]
    stages = {**{b.id: "dispatched" for b in others}, "waits": "proposed", "free": "proposed"}
    why = "members intake does not admit: x#5: author eve is NONE"
    got = drive_pass(_snap(batches, stages, rejected={"waits": why, "free": why}))
    assert sorted(_kinds(got.actions)) == [("blocked", "free"), ("blocked", "waits")]
    assert all(a.detail == why for a in got.actions)
    assert got.summary.blocked == 2 and got.summary.pending == 0
    assert not got.summary.done


def test_a_batch_with_no_rejected_member_dispatches() -> None:
    batches = [_batch("free", 6)]
    got = drive_pass(_snap(batches, {"free": "proposed"}, rejected={}))
    assert _kinds(got.actions) == [("dispatch", "free")]


def test_a_batch_waiting_on_an_unmerged_dependency_is_skipped() -> None:
    batches = [_dispatched("base", 1), _batch("child", 2, after=["base"]), _batch("free", 3)]
    stages = {"base": "dispatched", "child": "proposed", "free": "proposed"}
    got = drive_pass(_snap(batches, stages))
    assert _kinds(got.actions) == [("dispatch", "free")]
    assert got.summary.pending == 1


def test_a_merged_dependency_lets_the_dependent_start() -> None:
    batches = [_dispatched("base", 1), _batch("child", 2, after=["base"])]
    stages = {"base": "merged", "child": "proposed"}
    got = drive_pass(_snap(batches, stages, released=frozenset({"base"}), existing=frozenset()))
    assert ("dispatch", "child") in _kinds(got.actions)


@pytest.mark.parametrize("dep_stage", ["cancelled", "abandoned", "partial"])
def test_an_unsatisfiable_dependency_blocks_and_never_dispatches(dep_stage: str) -> None:
    batches = [_dispatched("base", 1), _batch("child", 2, after=["base"])]
    stages = {"base": dep_stage, "child": "proposed"}
    got = drive_pass(_snap(batches, stages, released=frozenset({"base"})))
    assert ("blocked", "child") in _kinds(got.actions)
    assert ("dispatch", "child") not in _kinds(got.actions)
    blocked = next(a for a in got.actions if a.kind == "blocked")
    assert "base" in blocked.detail and dep_stage in blocked.detail


def test_only_proposed_batches_are_dispatched() -> None:
    batches = [_dispatched("gone", 1, events=[{"kind": "cancel", "at": "2026-10-01T11:00:00Z"}])]
    got = drive_pass(_snap(batches, {"gone": "cancelled"}))
    assert got.actions == ()
    assert got.summary.done


# ------------------------------------------------------------- merge (R4)


@pytest.mark.parametrize(
    ("live", "why"),
    [
        (dict(draft=True), "draft"),
        (dict(checks="pending"), "pending"),
        (dict(checks="failing", failing=("lint",)), "failing"),
    ],
)
def test_a_pr_that_is_not_ready_and_green_is_never_merged(live: dict[str, Any], why: str) -> None:
    b = _dispatched("x", 1)
    # a draft is a member only with a valid approval (merge-train-safety §A)
    unapproved = {"approvals": {"x": Unlabelled()}} if why == "draft" else {}
    got = drive_pass(
        _snap([b], {"x": "pr-open"}, live={"x": _live(1000, "head-x", **live)},
              bases={REPO: MAIN_SHA}, **unapproved)
    )  # fmt: skip
    assert not [a for q in got.queues for a in q.actions if a.kind == "queue-build"]
    assert got.summary.in_flight == 1


def test_a_moved_head_is_never_merged() -> None:
    b = _dispatched("x", 1)
    got = drive_pass(_snap([b], {"x": "pr-open"}, live={"x": _live(1000, "elsewhere")}))
    assert got.actions == ()


def test_a_ready_green_pr_is_built_at_once_and_plans_no_merge() -> None:
    b = _dispatched("x", 1)
    got = drive_pass(_snap([b], {"x": "pr-open"}, bases={REPO: MAIN_SHA}))
    assert got.actions == ()  # R22: no merge action exists; the queue lands it by push
    (plan,) = got.queues
    assert [a.kind for a in plan.actions] == ["queue-build"]  # R28: no `queue-open` first
    unread = drive_pass(_snap([b], {"x": "pr-open"}))  # `main` unread: nothing is built
    assert unread.queues[0].actions == () and unread.queues[0].entries == ("x",)


def test_a_failing_check_warns_every_pass_and_the_command_decides_what_is_new() -> None:
    """merge-train-safety §C: the dedup is the recorded events, read by `_recover`."""
    b = _dispatched("x", 1)
    live = {"x": _live(1000, "head-x", checks="failing", failing=("lint",))}
    first = drive_pass(_snap([b], {"x": "pr-open"}, live=live))
    assert _kinds(first.actions) == [("warn", "x")]
    assert first.actions[0].head == "head-x" and "lint" in first.actions[0].detail
    assert first.actions[0].red is True
    again = drive_pass(_snap([b], {"x": "pr-open"}, live=live, warned=frozenset({"head-x"})))
    assert _kinds(again.actions) == [("warn", "x")]


def _foreign(n: int, reason: str = "opened from a fork") -> ForeignPr:
    return ForeignPr(pr=_pr("x", n, head_ref="feat/batch-x"), reason=reason)


def test_a_foreign_pr_on_a_batch_branch_is_reported_once_and_never_merged() -> None:
    """gh#936: the PR is reported (the key is what the driver remembers), never merged."""
    b = _dispatched("x", 1)
    foreign = {"x": (_foreign(80), _foreign(81, "by mallory, not an allowed author"))}
    first = drive_pass(_snap([b], {"x": "dispatched"}, foreign=foreign))
    assert _kinds(first.actions) == [("foreign", "x"), ("foreign", "x")]
    assert [(a.pr, a.head) for a in first.actions] == [
        (80, f"foreign:{REPO}#80"),
        (81, f"foreign:{REPO}#81"),
    ]
    assert first.actions[0].detail == (
        "PR #80 on feat/batch-x is not this batch's: opened from a fork; it is never merged"
    )
    again = drive_pass(
        _snap([b], {"x": "dispatched"}, foreign=foreign, warned=frozenset({f"foreign:{REPO}#80"}))
    )
    assert [a.pr for a in again.actions] == [81]
    assert "merge" not in [a.kind for a in [*first.actions, *again.actions]]


def test_a_foreign_pr_is_reported_only_for_a_selected_batch() -> None:
    b = _dispatched("x", 1)
    got = drive_pass(
        _snap([b], {"x": "dispatched"}, foreign={"x": (_foreign(80),)}, selected=frozenset())
    )
    assert got.actions == ()


def test_checks_verdict_uses_required_checks_when_the_branch_has_any() -> None:
    required = [{"name": "test", "bucket": "pass"}, {"name": "x", "bucket": "skipping"}]
    assert checks_verdict(required, {"pass": 1, "fail": 3, "pending": 0}, ci_none=False) == (
        "green",
        (),
    )
    failing = [{"name": "lint", "bucket": "fail"}]
    assert checks_verdict(failing, {}, ci_none=False) == ("failing", ("lint",))
    pending = [{"name": "test", "bucket": "pending"}]
    assert checks_verdict(pending, {}, ci_none=False)[0] == "pending"


def test_checks_verdict_falls_back_to_all_checks_without_required_ones() -> None:
    assert checks_verdict([], {"pass": 2, "fail": 1, "pending": 0}, ci_none=False)[0] == "failing"
    assert checks_verdict([], {"pass": 2, "fail": 0, "pending": 1}, ci_none=False)[0] == "pending"
    assert checks_verdict([], {"pass": 2, "fail": 0, "pending": 0}, ci_none=False)[0] == "green"


def test_a_ci_none_repo_is_green_on_non_draft_alone() -> None:
    assert checks_verdict([{"name": "t", "bucket": "pending"}], {"pending": 4}, ci_none=True) == (
        "green",
        (),
    )


# -------------------------------------------------------- close-out (R5, R14)


def _merged(bid: str, n: int, **kw: Any) -> Batch:
    return _dispatched(bid, n, **kw)


def test_one_closeout_per_merged_batch_once_released() -> None:
    b = _merged("x", 1)
    got = drive_pass(_snap([b], {"x": "merged"}, released=frozenset({"x"}), merged_at={"x": NOW}))
    (action,) = got.actions
    assert (action.kind, action.batch, action.recorded) == ("closeout", "x", False)
    assert got.summary.closing == 1


def test_no_closeout_before_the_release_commit_or_the_fallback() -> None:
    b = _merged("x", 1)
    snap = _snap([b], {"x": "merged"}, merged_at={"x": NOW - timedelta(minutes=9)})
    got = drive_pass(snap)
    assert got.actions == ()
    assert got.summary.closing == 1 and not got.summary.done


def test_the_ten_minute_fallback_starts_the_closeout_without_a_release() -> None:
    b = _merged("x", 1)
    snap = _snap([b], {"x": "merged"}, merged_at={"x": NOW - CLOSEOUT_FALLBACK})
    assert _kinds(drive_pass(snap).actions) == [("closeout", "x")]


def test_a_partial_batch_still_gets_its_closeout() -> None:
    b = _merged("x", 1)
    snap = _snap([b], {"x": "partial"}, released=frozenset({"x"}))
    assert _kinds(drive_pass(snap).actions) == [("closeout", "x")]


def test_a_closed_out_batch_is_not_closed_out_again() -> None:
    event = {"kind": "closeout", "at": "2026-10-02T11:00:00Z", "runner": "fake", "handle": "h"}
    b = _merged("x", 1, events=[event])
    got = drive_pass(_snap([b], {"x": "merged"}, released=frozenset({"x"})))
    assert got.actions == ()


def test_an_existing_closeout_tab_is_recorded_not_redispatched() -> None:
    b = _merged("x", 1)
    snap = _snap(
        [b],
        {"x": "merged"},
        released=frozenset({"x"}),
        existing=frozenset({closeout_item_id(REPO, "x")}),
    )
    (action,) = drive_pass(snap).actions
    assert (action.kind, action.recorded) == ("closeout", True)


def test_post_merge_is_owed_only_until_its_event_exists() -> None:
    event = {"kind": "post_merge", "at": "2026-10-02T11:00:00Z"}
    owed = drive_pass(_snap([_merged("x", 1)], {"x": "merged"}, released=frozenset({"x"}),
                            post_merge_repos=frozenset({REPO})))  # fmt: skip
    assert _kinds(owed.actions) == [("post-merge", "x"), ("closeout", "x")]
    b = _merged("x", 1, events=[event])
    done = drive_pass(_snap([b], {"x": "merged"}, released=frozenset({"x"}),
                            post_merge_repos=frozenset({REPO})))  # fmt: skip
    assert _kinds(done.actions) == [("closeout", "x")]


def test_an_archived_batch_is_not_closed_out() -> None:
    """Closed out by hand before the driver existed: no close-out event, but its
    run's artifacts are archived on the default branch (debug 2026-10-03: 50 such
    batches on this repo were each planned a close-out)."""
    b = _merged("old", 1, wave=None)
    snap = _snap([b], {"old": "merged"}, released=frozenset({"old"}),
                 archived=frozenset({"old"}))  # fmt: skip
    got = drive_pass(snap)
    # recorded once, so no later pass re-probes it and the board sees it (gh#899, gh#900)
    assert [(a.kind, a.batch, a.pr, a.archived) for a in got.actions] == [("adopt", "old", None, 0)]
    assert got.summary.closing == 0 and got.summary.done


def test_an_open_hand_opened_closeout_pr_is_adopted_not_doubled() -> None:
    """gh#912: a close-out started by hand left its PR open on
    `chore/closeout-<batch branch>`; the driver records it instead of starting a
    second session, due or not, and the batch is still closing."""
    b = _merged("x", 1)
    hand = _live(895, "h895", head_ref="chore/closeout-feat-batch-x")
    for released in (frozenset(), frozenset({"x"})):
        got = drive_pass(_snap([b], {"x": "merged"}, released=released, adopted={"x": hand}))
        assert [(a.kind, a.pr, a.archived) for a in got.actions] == [("adopt", 895, None)]
        assert got.summary.closing == 1


def test_a_merged_hand_opened_closeout_pr_finishes_the_batch() -> None:
    b = _merged("x", 1)
    hand = _live(895, "", state="MERGED", head_ref="chore/closeout-feat-batch-x")
    got = drive_pass(_snap([b], {"x": "merged"}, adopted={"x": hand}))
    assert [(a.kind, a.pr, a.archived) for a in got.actions] == [("adopt", 895, 895)]
    assert got.summary.closing == 0 and got.summary.done


def test_a_recorded_closeout_is_never_adopted() -> None:
    event = {"kind": "closeout", "at": "2026-10-02T11:00:00Z", "runner": "fake", "handle": "h"}
    b = _merged("x", 1, events=[event])
    hand = _live(895, "h895", head_ref="chore/closeout-feat-batch-x")
    snap = _snap([b], {"x": "merged"}, adopted={"x": hand}, archived=frozenset({"x"}))
    assert all(a.kind != "adopt" for a in drive_pass(snap).actions)


def test_a_merged_batch_without_a_wave_is_still_closed_out() -> None:
    """Having no wave is no reason to skip a close-out: an unnamed drive on a repo
    with no waves dispatches wave-less batches, and each must close out (and run
    its post_merge) once it merges."""
    loose = _merged("loose", 1, wave=None)
    snap = _snap([loose], {"loose": "merged"}, released=frozenset({"loose"}))
    assert _kinds(drive_pass(snap).actions) == [("closeout", "loose")]


@pytest.mark.parametrize(
    ("added", "live", "archived"),
    [
        ([f"{ARTIFACT_ROOT}/journals/debug/d.md"], set(), True),
        ([f"{ARTIFACT_ROOT}/journals/debug/d.md"], {f"{ARTIFACT_ROOT}/journals/debug/d.md"}, False),
        ([f"{ARTIFACT_ROOT}/plans/p/_meta.yaml", f"{ARTIFACT_ROOT}/runs/r.yaml"],
         {f"{ARTIFACT_ROOT}/runs/r.yaml"}, False),
        ([f"{ARTIFACT_ROOT}/plans/p/_meta.yaml", f"{ARTIFACT_ROOT}/specs/s.md",
          f"{ARTIFACT_ROOT}/usage/r.yaml", "packages/x.py"], {"packages/x.py"}, True),
        # no evidence: the PR added no run artifact (or the merge is unknown)
        ([], set(), False),
        (["packages/x.py", f"{ARTIFACT_ROOT}/implemented/specs/s.md"], set(), False),
    ],
)  # fmt: skip
def test_is_archived_needs_an_added_run_artifact_and_none_still_live(
    added: list[str], live: set[str], archived: bool
) -> None:
    assert is_archived(added, live.__contains__) is archived


def test_closeout_comes_before_dispatch_in_a_pass() -> None:
    batches = [_merged("x", 1), _batch("y", 2, wave=2)]  # wave 1 is over: its close-out starts
    snap = _snap(batches, {"x": "merged", "y": "proposed"}, released=frozenset({"x"}))
    assert _kinds(drive_pass(snap).actions) == [("closeout", "x"), ("dispatch", "y")]


def test_the_closeout_item_id_is_a_run_item_per_batch() -> None:
    assert closeout_item_id(REPO, "x") == f"{REPO}/run/closeout-x"


def test_find_run_picks_the_cursor_naming_the_batch_branch() -> None:
    cursors = [
        {"run": "r-other", "branch": "feat/other"},
        {
            "run": "r-x",
            "branch": "feat/batch-x",
            "steps": {"plan": {"emitted": {"plan": f"{ARTIFACT_ROOT}/plans/2026-10-01-x"}}},
        },
        "not a mapping",
    ]
    assert find_run(cursors, "feat/batch-x") == ("r-x", "2026-10-01-x")
    assert find_run(cursors, "fix/batch-y") is None


def test_the_brief_uses_run_for_a_cursor_else_branch() -> None:
    goal = closeout_brief(_merged("x", 1), run="r-x", checkout=Path("/w/x"))
    assert "fr pickup --run r-x" in goal and "/w/x" in goal
    debug = closeout_brief(_merged("y", 2, skill="debug"), run=None, checkout=Path("/w/y"))
    assert "fr pickup --branch fix/batch-y" in debug


def test_housekeeping_branch_mirrors_closeout_naming() -> None:
    assert (
        housekeeping_branch("feat/batch-x", "r-x", "2026-10-01-x") == "chore/archive-2026-10-01-x"
    )
    assert housekeeping_branch("feat/batch-x", "r-x", None) == "chore/closeout-r-x"
    assert housekeeping_branch("fix/batch-y", None, None) == "chore/closeout-fix-batch-y"


# ------------------------------------------------------------- archive (R5)


def _closed(bid: str, n: int, *, archive: str | None = None, run: str | None = None) -> Batch:
    event: dict[str, Any] = {
        "kind": "closeout", "at": "2026-10-02T11:00:00Z", "runner": "fake", "handle": "h",
        "run": run, "archive": archive,
    }  # fmt: skip
    return _merged(bid, n, events=[event])


def _archive(n: int, head_ref: str, **kw: Any) -> LivePr:
    """An archive PR candidate based on the default branch, as `_snap` names it."""
    return _live(n, f"h{n}", head_ref=head_ref, trusted=kw.pop("trusted", True),
                 base=kw.pop("base", "main"), **kw)  # fmt: skip


def test_an_attributed_ready_green_archive_pr_is_merged() -> None:
    b = _closed("x", 1, archive="chore/archive-2026-10-01-x", run="r-x")
    pr = _archive(7, "chore/archive-2026-10-01-x", files=(f"{ARTIFACT_ROOT}/runs/r-x.yaml",))
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (pr,)}))
    assert got.actions == ()  # R32: no merge action; the PR is a queue entry between waves
    (entry,) = got.admitted.values()
    assert (entry.kind, entry.pr.number, entry.pr.head, entry.batch) == ("archive", 7, "h7", "x")
    assert entry.wave is None


@pytest.mark.parametrize("kw", [dict(checks="pending"), dict(checks="failing")])
def test_an_archive_pr_not_ready_and_green_waits(kw: dict[str, Any]) -> None:
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    pr = _archive(7, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",), **kw)
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (pr,)}))
    assert got.admitted == {}
    assert got.summary.closing == 1


def _archive_lines(got: Any) -> list[tuple[str, str, str]]:
    return [(a.kind, a.batch, a.detail) for a in got.actions]


def test_attributed_archive_pr_with_pending_checks_gets_one_waiting_warn() -> None:
    """merge-truth R9: an attributed open archive PR the drive does not merge is named,
    with why, every pass (no head: never deduplicated)."""
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    pr = _archive(7, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",), checks="pending")
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (pr,)}))
    assert _archive_lines(got) == [("warn", "x", "archive PR #7: checks pending")]
    assert got.actions[0].head == "" and got.summary.closing == 1
    assert action_line(got.actions[0]) == "warn x: archive PR #7: checks pending"


def test_failing_checks_waiting_warn() -> None:
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    pr = _archive(7, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",), checks="failing")
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (pr,)}))
    assert _archive_lines(got) == [("warn", "x", "archive PR #7: checks failing")]


def test_wrong_base_gets_only_the_blocked_line_no_warn() -> None:
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    pr = _archive(7, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",), base="release")
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (pr,)}))
    assert [a.kind for a in got.actions] == ["blocked"]


def test_green_draft_archive_pr_is_admitted_to_the_queue_as_a_draft() -> None:
    """merge-truth R11, R32: a close-out session that left its archive PR a draft no longer
    strands it: it is a queue entry, readied when the queue builds it."""
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    pr = _archive(7, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",), draft=True)
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (pr,)}))
    (entry,) = got.admitted.values()
    assert (entry.kind, entry.pr.number, entry.pr.draft) == ("archive", 7, True)
    plain = _archive(7, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",))
    (entry,) = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (plain,)})).admitted.values()
    assert (entry.kind, entry.pr.draft) == ("archive", False)


def test_conflicting_archive_pr_gets_archive_conflict_never_archive() -> None:
    """merge-truth R12: the forge reports it conflicting, so it is handed back, never
    merged, and gets no waiting line."""
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    pr = _archive(7, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",), mergeable="CONFLICTING")
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (pr,)}))
    (action,) = got.actions
    assert (action.kind, action.pr, action.head, action.branch) == (
        "archive-conflict", 7, "h7", "chore/archive-p")  # fmt: skip
    assert got.summary.closing == 1 and got.summary.blocked == 0


def test_a_held_archive_conflict_counts_as_blocked() -> None:
    from fr.triage.model import ArchiveConflictEvent

    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    held = ArchiveConflictEvent(kind="archive_conflict", at=NOW, head="h7", pr=7,
                                delivered="held")  # fmt: skip
    b = b.model_copy(update={"events": [*b.events, held]})
    pr = _archive(7, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",), mergeable="CONFLICTING")
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (pr,)}))
    (action,) = got.actions
    assert action.kind == "blocked" and "PR #7" in action.detail and "spent" in action.detail
    assert got.summary.closing == 0 and got.summary.blocked == 1


def test_an_unattributed_archive_pr_is_never_merged() -> None:
    b = _closed("x", 1, archive="chore/archive-p")
    other = _archive(8, "chore/archive-someone-else", files=("docs/a.md",))
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (other,)}))
    assert got.actions == ()


# ---------------------------- gh#1025 (3): a close-out recorded, never started


def _stale(**kw: Any) -> Snapshot:
    """`x` was recorded closing at 11:00 (an hour before NOW) and has no archive PR."""
    kw.setdefault("closeout_probed", frozenset({"x"}))
    return _snap([_closed("x", 1)], {"x": "merged"}, **kw)


def test_a_closeout_recorded_but_not_live_and_with_no_archive_pr_is_warned() -> None:
    (action,) = drive_pass(_stale()).actions
    assert action.kind == "warn" and action.batch == "x"
    assert "recorded at 2026-10-02T11:00" in action.detail
    assert closeout_item_id(REPO, "x") in action.detail
    assert drive_pass(_stale()).summary.closing == 1  # still owed: only said


@pytest.mark.parametrize(
    "kw",
    [
        dict(existing=frozenset({closeout_item_id(REPO, "x")})),  # its tab is live
        dict(now=NOW.replace(hour=11, minute=5)),  # recorded 5 minutes ago
        dict(closeout_probed=frozenset()),  # liveness unread (plan mode): unknown
        dict(archives={REPO: (_archive(7, "chore/closeout-feat-batch-x"),)}),
    ],
    ids=["live", "recent", "unprobed", "archive-pr"],
)
def test_a_closeout_that_may_still_be_under_way_is_not_warned(kw: dict[str, Any]) -> None:
    assert [a for a in drive_pass(_stale(**kw)).actions if a.kind == "warn"] == []


def test_a_stale_closeout_is_warned_once() -> None:
    (action,) = drive_pass(_stale()).actions
    assert action.head  # its dedupe key
    assert drive_pass(_stale(warned=frozenset({action.head}))).actions == ()


def test_attribution_by_head_or_by_the_run_file() -> None:
    b = _closed("x", 1, run="r-x")
    event = b.events[-1]
    by_branch = _archive(1, "chore/closeout-feat-batch-x")
    by_file = _archive(2, "chore/archive-other", files=(f"{ARTIFACT_ROOT}/runs/r-x.yaml",))
    stray = _archive(3, "feat/thing", files=(f"{ARTIFACT_ROOT}/runs/r-x.yaml",))
    assert attributed(by_branch, b, event)  # type: ignore[arg-type]
    assert attributed(by_file, b, event)  # type: ignore[arg-type]
    assert not attributed(stray, b, event)  # type: ignore[arg-type]


def test_an_untrusted_archive_pr_is_never_attributed_or_merged() -> None:
    """gh#936: a fork or a foreign author can name a head `chore/closeout-<branch>`
    and touch the run file; neither attributes a PR whose identity is not trusted."""
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    event = b.events[-1]
    by_head = _archive(1, "chore/closeout-feat-batch-x", trusted=False)
    by_file = _archive(2, "chore/archive-p", files=(f"{RUNS}/r-x.yaml",), trusted=False)
    assert not attributed(by_head, b, event)  # type: ignore[arg-type]
    assert not attributed(by_file, b, event)  # type: ignore[arg-type]
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (by_head, by_file)}))
    assert "archive" not in [a.kind for a in got.actions]


def test_a_live_pr_is_untrusted_unless_said_otherwise() -> None:
    assert LivePr(number=1, state="OPEN", draft=False, head="h").trusted is False


def test_a_merged_archive_pr_finishes_the_batch() -> None:
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    merged = _archive(7, "chore/archive-p", state="MERGED", files=(f"{RUNS}/r-x.yaml",))
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (merged,)}))
    # Merged by someone else: recorded once, so `batch list` reads it (gh#882).
    assert [(a.kind, a.batch, a.pr, a.archived) for a in got.actions] == [("adopt", "x", 7, 7)]
    assert got.summary.closing == 0 and got.summary.done


def test_a_recorded_archive_is_not_recorded_again() -> None:
    b = _closed("x", 1, archive="chore/archive-p", run="r-x")
    recorded = b.events[-1].model_copy(update={"at": NOW, "archived": 7})
    b = b.model_copy(update={"events": [*b.events, recorded]})
    merged = _archive(7, "chore/archive-p", state="MERGED", files=(f"{RUNS}/r-x.yaml",))
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: (merged,)}))
    assert got.actions == ()


# --------------------------------------------------------------- lines (R13)


def test_one_line_per_action_and_a_summary() -> None:
    a = Action(kind="dispatch", batch="x", detail="wave 1")
    assert action_line(a) == "dispatch x: wave 1"
    assert action_line(a, "dispatched to fake") == "dispatch x: dispatched to fake"
    batches = [_dispatched("x", 1)]
    got = drive_pass(_snap(batches, {"x": "pr-open"}))
    # a PR waiting in the queue is still in flight: the queue lands it on a later pass
    assert summary_line(got.summary) == "in flight 1, merged 0, pending 0, closing 0"


# ------------------------------------------------------------- purity (R8)


def test_the_pass_module_reaches_no_runner_git_process_or_clock() -> None:
    import ast

    from tests.unit.triage_fixtures import forbidden_imports

    triage = Path(__file__).resolve().parents[2] / "packages/fr/src/fr/triage"
    paths = sorted(triage.glob("batch_drive*.py")) + [triage / "handback_rules.py"]
    assert len(paths) >= 3  # the pass and its leaves (triage-leaves-split R8)
    banned = ("fr_dispatch", "subprocess", "fr.triage.gitseam", "os", "time", "shutil")
    for path in paths:
        assert forbidden_imports(path, "fr.triage", banned) == [], path.name
        calls = {
            n.func.attr
            for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
        }
        assert not calls & {"now", "utcnow", "today"}, path.name


# ------------------------------------------- review fixes (phase 2 review rg-*)


def test_the_cap_counts_in_flight_batches_outside_the_selection() -> None:
    """rg-3: `drive b5` with four other batches in flight dispatches nothing."""
    others = [_dispatched(f"o{i}", i) for i in range(1, 5)]
    b5 = _batch("b5", 5)
    stages = {**{b.id: "dispatched" for b in others}, "b5": "proposed"}
    got = drive_pass(_snap([*others, b5], stages, selected=frozenset({"b5"}), max_inflight=4))
    assert _kinds(got.actions) == [("held", "b5")]  # held, and says so (gh#913)
    assert got.summary.pending == 1 and not got.summary.done


def test_a_dependency_outside_the_selection_resolves_by_its_stage() -> None:
    """rg-3: `drive b2` where b1 (unselected) is merged does not report b2 blocked."""
    batches = [_dispatched("b1", 1), _batch("b2", 2, after=["b1"])]
    stages = {"b1": "merged", "b2": "proposed"}
    got = drive_pass(_snap(batches, stages, selected=frozenset({"b2"})))
    assert _kinds(got.actions) == [("dispatch", "b2")]


def test_only_selected_batches_are_acted_on() -> None:
    batches = [_dispatched("in", 1), _dispatched("out", 2), _batch("p", 3)]
    stages = {"in": "pr-open", "out": "pr-open", "p": "proposed"}
    got = drive_pass(_snap(batches, stages, selected=frozenset({"in", "p"}),
                           bases={REPO: MAIN_SHA}))  # fmt: skip
    assert _kinds(got.actions) == [("dispatch", "p")]
    (plan,) = got.queues
    assert [a.entries for a in plan.actions] == [("in",)] and plan.waiting == ()


def test_unknown_merge_time_is_not_yet_due() -> None:
    """rg-9: no merge time and no release is not a reason to close out now."""
    snap = _snap([_merged("x", 1)], {"x": "merged"})
    got = drive_pass(snap)
    assert got.actions == () and got.summary.closing == 1


@pytest.mark.parametrize("all_checks", [{}, {"pass": 0, "fail": 0, "pending": 0}])
def test_zero_reported_checks_are_pending_not_green(all_checks: dict[str, int]) -> None:
    """rg-4: no check registered yet (a fresh push, a just-readied PR) is not green."""
    assert checks_verdict([], all_checks, ci_none=False)[0] == "pending"
    assert checks_verdict([], all_checks, ci_none=True)[0] == "green"


def test_head_only_attribution_is_the_branch_named_closeout_alone() -> None:
    """rg-12: `chore/archive-<plan>` and `chore/closeout-<run>` need the run file or
    the journal in their files; only `chore/closeout-<batch branch>` is head-only."""
    b = _closed("x", 1, archive="chore/archive-2026-10-01-x", run="r-x")
    event = b.events[-1]
    bare = _archive(1, "chore/archive-2026-10-01-x")
    by_run = _archive(2, "chore/archive-2026-10-01-x", files=(f"{ARTIFACT_ROOT}/runs/r-x.yaml",))
    journal = f"{ARTIFACT_ROOT}/journals/plans/2026-10-01-x.md"
    by_journal = _archive(3, "chore/archive-2026-10-01-x", files=(journal,))
    run_head = _archive(4, "chore/closeout-r-x")
    branch_head = _archive(5, "chore/closeout-feat-batch-x")
    assert not attributed(bare, b, event)  # type: ignore[arg-type]
    assert attributed(by_run, b, event)  # type: ignore[arg-type]
    assert attributed(by_journal, b, event)  # type: ignore[arg-type]
    assert not attributed(run_head, b, event)  # type: ignore[arg-type]
    assert attributed(branch_head, b, event)  # type: ignore[arg-type]


def test_a_recorded_archive_finishes_the_batch_without_the_pr_in_view() -> None:
    """rg-6: an archive the driver merged is recorded on the close-out event; the
    batch is finished even when no candidate lists that PR any more."""
    event: dict[str, Any] = {
        "kind": "closeout", "at": "2026-10-02T11:00:00Z", "runner": "fake", "handle": "h",
        "run": "r-x", "archive": "chore/archive-p", "archived": 77,
    }  # fmt: skip
    b = _merged("x", 1, events=[event])
    got = drive_pass(_snap([b], {"x": "merged"}, archives={REPO: ()}))
    assert got.actions == () and got.summary.closing == 0 and got.summary.done


def test_only_blocked_work_left_is_not_done() -> None:
    """rg-11: blocked work needs the operator; the pass does not call it done."""
    batches = [_dispatched("base", 1), _batch("child", 2, after=["base"])]
    got = drive_pass(_snap(batches, {"base": "cancelled", "child": "proposed"}))
    assert got.summary.blocked == 1
    assert not got.summary.done and got.summary.waiting_on_operator


def test_settle_moves_a_dispatch_that_did_not_start_back_to_pending() -> None:
    """rg-1: the summary must not claim a dispatch that did not happen."""
    from fr.triage.batch_drive import settle

    batches = [_batch("b1", 1)]
    got = drive_pass(_snap(batches, {"b1": "proposed"}))
    assert got.summary.in_flight == 1
    settled = settle(got.summary, held=1)
    assert (settled.in_flight, settled.pending) == (0, 1)


def test_archived_evidence_wins_over_a_hand_pr_and_an_unselected_batch_is_adopted_too() -> None:
    """Adopting a finished close-out is bookkeeping, so it ignores the selection
    (gh#990, reversing #922's selection-only adoption)."""
    hand = _live(895, "h895", head_ref="chore/closeout-feat-batch-x")
    x, y = _merged("x", 1), _merged("y", 2)
    snap = _snap([x, y], {"x": "merged", "y": "merged"}, archived=frozenset({"x", "y"}),
                 adopted={"x": hand}, selected=frozenset({"x"}))  # fmt: skip
    assert [(a.kind, a.batch, a.archived) for a in drive_pass(snap).actions] == [
        ("adopt", "x", 0), ("adopt", "y", 0),
    ]  # fmt: skip


def test_a_wave_less_finished_batch_is_adopted_but_only_the_selection_is_closed_out() -> None:
    """gh#990: once any batch has a wave, the default selection drops every wave-less
    one, and 49 merged batches stayed "close-out not recorded" forever. Recording a
    close-out that already finished dispatches nothing, so it runs on every landed
    batch; starting a close-out session (a real action) still follows the selection."""
    waved = _batch("w", 1)
    done, owed = _merged("done", 2, wave=None), _merged("owed", 3, wave=None)
    by_hand, open_hand = _merged("by-hand", 4, wave=None), _merged("open-hand", 5, wave=None)
    merged_pr = _live(895, "", state="MERGED", head_ref="chore/closeout-feat-batch-by-hand")
    open_pr = _live(896, "h896", head_ref="chore/closeout-feat-batch-open-hand")
    landed = {"done": "merged", "owed": "merged", "by-hand": "merged", "open-hand": "merged"}
    snap = _snap([waved, done, owed, by_hand, open_hand], {"w": "proposed", **landed},
                 released=frozenset({"owed"}), archived=frozenset({"done"}),
                 adopted={"by-hand": merged_pr, "open-hand": open_pr},
                 selected=frozenset({"w"}))  # fmt: skip
    got = drive_pass(snap)
    assert [(a.kind, a.batch, a.archived) for a in got.actions] == [
        ("adopt", "done", 0), ("adopt", "by-hand", 895), ("dispatch", "w", None),
    ]  # fmt: skip
    assert got.summary.closing == 0


def test_a_batch_whose_closeout_evidence_was_unreadable_is_neither_closed_out_nor_adopted() -> None:
    """gh#991: a clone the plan could not read is no evidence that the batch is not
    archived, so no close-out is planned for it; it stays closing."""
    b = _merged("x", 1)
    snap = _snap([b], {"x": "merged"}, released=frozenset({"x"}), unverified=frozenset({"x"}))
    got = drive_pass(snap)
    assert got.actions == ()
    assert got.summary.closing == 1 and not got.summary.idle


# ------------------------------------------------------------- wave groups


def test_wave_group_names_the_workspace_a_wave_runs_in() -> None:
    assert wave_group("drive", 2) == "drive-wave-2"
    assert wave_group("bugfix", None) == "bugfix-no-wave"


@pytest.mark.parametrize("prefix", ["", "   "])
def test_wave_group_refuses_a_blank_prefix(prefix: str) -> None:
    with pytest.raises(ValueError):
        wave_group(prefix, 1)


# ------------------------------------------------------- finished sessions (R7, R10)

_CLOSEOUT = {"kind": "closeout", "at": "2026-10-02T11:00:00Z", "runner": "fake", "handle": "h"}


def _finished(bid: str = "x", n: int = 1) -> Batch:
    return _merged(bid, n, events=[{**_CLOSEOUT, "archived": 7}])


def _sessions(bid: str = "x") -> frozenset[str]:
    return frozenset({batch_item_id(REPO, bid), closeout_item_id(REPO, bid)})


def test_is_finished_when_the_closeout_event_records_its_archive() -> None:
    assert is_finished(_finished(), "merged", ())


def test_is_finished_on_an_attributed_merged_archive_pr_with_no_archived() -> None:
    b = _merged("x", 1, events=[_CLOSEOUT])
    pr = _live(5, "h", state="MERGED", head_ref="chore/closeout-feat-batch-x", trusted=True)
    assert is_finished(b, "merged", (pr,))


@pytest.mark.parametrize("why", ["no event", "not landed", "open archive", "unattributed"])
def test_is_finished_is_false_otherwise(why: str) -> None:
    b = _merged("x", 1, events=[_CLOSEOUT])
    stage = "merged"
    prs: tuple[LivePr, ...] = ()
    if why == "no event":
        b = _merged("x", 1)
    elif why == "not landed":
        stage = "pr-open"
    elif why == "open archive":
        prs = (_live(5, "h", head_ref="chore/closeout-feat-batch-x", trusted=True),)
    else:
        prs = (_live(5, "h", state="MERGED", head_ref="chore/closeout-feat-batch-x"),)
    assert not is_finished(b, stage, prs)  # type: ignore[arg-type]


def _closing_snap(**kw: Any) -> Snapshot:
    fin = _finished()
    prop = _batch("p", 2)
    return _snap([fin, prop], {"x": "merged", "p": "proposed"}, **kw)


def test_a_finished_batchs_live_sessions_are_closed_after_the_dispatches() -> None:
    got = drive_pass(_closing_snap(close_sessions=True, sessions=_sessions()))
    assert _kinds(got.actions) == [("dispatch", "p"), ("close", "x")]


def test_closing_adds_nothing_to_the_summary() -> None:
    plain = drive_pass(_closing_snap())
    closing = drive_pass(_closing_snap(close_sessions=True, sessions=_sessions()))
    assert closing.summary == plain.summary


def test_no_close_without_close_sessions_or_a_live_session() -> None:
    assert not any(
        a.kind == "close" for a in drive_pass(_closing_snap(sessions=_sessions())).actions
    )
    got = drive_pass(_closing_snap(close_sessions=True))
    assert not any(a.kind == "close" for a in got.actions)


def test_an_unselected_finished_batch_is_not_closed() -> None:
    snap = _closing_snap(close_sessions=True, sessions=_sessions(), selected=frozenset({"p"}))
    assert not any(a.kind == "close" for a in drive_pass(snap).actions)


def test_an_unfinished_batch_is_not_closed() -> None:
    b = _merged("x", 1, events=[_CLOSEOUT])
    snap = _snap([b], {"x": "merged"}, close_sessions=True, sessions=_sessions())
    assert not any(a.kind == "close" for a in drive_pass(snap).actions)


# ------------------------------------------------------- the merge train (§A, §C)


def _ids(*names: str) -> tuple[list[Batch], dict[str, str]]:
    return [_dispatched(n, i + 1) for i, n in enumerate(names)], {n: "pr-open" for n in names}


# ------------------------------------------------------------- lines (C)


def test_summary_line_adds_queued_between_closing_and_blocked() -> None:
    from fr.triage.batch_drive import Summary

    s = Summary(in_flight=1, merged=0, pending=0, closing=2, blocked=3, queued=4)
    assert summary_line(s) == ("in flight 1, merged 0, pending 0, closing 2, queued 4, blocked 3")
    assert "queued" not in summary_line(Summary(1, 0, 0, 0))


# ------------------------------- no per-wave state export (spec 2026-12-03 R16)


def test_a_finished_wave_plans_no_export_action_and_no_export_entry() -> None:
    """The pass used to plan a state-export PR per finished wave. A scope's state is its
    branch alone now: nothing is exported, and no PR of any head is an export entry."""
    batches = [_finished("a", 1), _merged("b", 2, wave=2)]
    stages = {"a": "merged", "b": "merged"}
    got = drive_pass(
        _snap(batches, stages, default_branch={REPO: "main"}, finished=frozenset({"1"}))
    )
    assert all(not a.kind.startswith("export") for a in got.actions)
    assert all(adm.kind != "export" for adm in got.admitted.values())


def test_default_selection_is_the_waved_batches() -> None:
    waved, unwaved = _batch("a", 1, wave=1), _batch("b", 2, wave=None)
    assert default_selection([waved, unwaved]) == frozenset({"a"})


def test_default_selection_is_every_batch_when_none_has_a_wave() -> None:
    a, b = _batch("a", 1, wave=None), _batch("b", 2, wave=None)
    assert default_selection([a, b]) == frozenset({"a", "b"})


def test_a_batch_whose_members_all_await_a_live_walk_is_held_not_dispatched() -> None:
    """p4-r2 (spec 2026-10-06-verification-strategies §F, R18): a planned batch whose
    open members all await their live walk is no work. It is `held`, saying why, and
    it does not count as pending, so it never keeps a drive alive."""
    a, b = _batch("a", 1), _batch("b", 2)

    got = drive_pass(_snap([a, b], {"a": "proposed", "b": "proposed"}, awaiting=frozenset({"b"})))

    assert _kinds(got.actions) == [("dispatch", "a"), ("held", "b")]
    held = got.actions[1]
    assert "await" in held.detail and "live walk" in held.detail
    assert got.summary.pending == 0


# ------------------------------------------- dedupe: a wave finishing (triage-dedupe R10)

_CLOSEOUT_DONE = {
    "kind": "closeout", "at": "2026-10-02T11:00:00Z", "runner": "fake", "handle": "h",
    "archived": 5,
}  # fmt: skip
CHECK = "fr triage check --repo o/r"


def _wave(bid: str, n: int, wave: int, *, done: bool) -> Batch:
    return _merged(bid, n, wave=wave, events=[_CLOSEOUT_DONE] if done else [])


def test_unfinished_waves_are_the_wave_keys_finished_does_not_hold() -> None:
    """The dedupe step reads `snap.finished` (main's one `finished_waves` predicate);
    `unfinished_waves` is only its complement over the state file's wave keys."""
    done, open_, loose = (
        _wave("a", 1, 2, done=True),
        _wave("b", 2, 3, done=False),
        _batch("c", 3, wave=None),
    )
    stages = {"a": "merged", "b": "merged", "c": "proposed"}
    snap = _snap([done, open_, loose], stages, finished=frozenset({"2"}))

    assert unfinished_waves(snap) == {"3"}  # a batch with no wave makes no wave


def _dedupe_snap(**kw: Any) -> Snapshot:
    done = _wave("a", 1, 2, done=True)
    kw.setdefault("finished", frozenset({"2"}))
    return _snap([done], {"a": "merged"}, dedupe_command=CHECK, **kw)


def test_a_wave_going_from_unfinished_to_finished_reports_the_candidates_last() -> None:
    got = drive_pass(_dedupe_snap(unfinished_waves=frozenset({"2"}), duplicate_groups=3))

    assert got.actions[-1] == Action(
        "dedupe", "",
        "3 duplicate candidate groups after wave 2 finished; run `fr triage check --repo o/r` "
        "to judge them",
    )  # fmt: skip
    assert [a.kind for a in got.actions].count("dedupe") == 1
    assert action_line(got.actions[-1]).startswith("dedupe: 3 duplicate candidate groups")


def test_one_group_reads_singular() -> None:
    got = drive_pass(_dedupe_snap(unfinished_waves=frozenset({"2"}), duplicate_groups=1))
    assert "1 duplicate candidate group after" in got.actions[-1].detail


@pytest.mark.parametrize(
    "kw",
    [
        dict(unfinished_waves=None, duplicate_groups=3),  # the first pass
        dict(unfinished_waves=frozenset(), duplicate_groups=3),  # finished last pass too
        dict(unfinished_waves=frozenset({"2"}), duplicate_groups=0),  # nothing to report
    ],
)
def test_no_dedupe_line_unless_a_wave_just_finished_with_candidates(kw: dict[str, Any]) -> None:
    assert all(a.kind != "dedupe" for a in drive_pass(_dedupe_snap(**kw)).actions)


def test_two_waves_finishing_together_report_in_numeric_order() -> None:
    batches = [_wave("b", 2, 10, done=True), _wave("a", 1, 9, done=True)]
    snap = _snap(batches, {"a": "merged", "b": "merged"}, dedupe_command=CHECK,
                 finished=frozenset({"9", "10"}), unfinished_waves=frozenset({"9", "10"}),
                 duplicate_groups=2)  # fmt: skip
    lines = [a.detail for a in drive_pass(snap).actions if a.kind == "dedupe"]

    assert [("wave 9 " in d, "wave 10 " in d) for d in lines] == [(True, False), (False, True)]


def test_an_archive_pr_retargeted_off_the_default_branch_is_never_merged() -> None:
    """gh#1004: the archive merge reads the PR's base as the export does (p4-r15). A
    PR based anywhere but the default branch is never merged; only the operator can
    retarget it, so the batch is blocked (named every pass), not closing."""
    from dataclasses import replace

    b = _merged("x", 1, events=[_CLOSEOUT])
    pr = _live(5, "h5", head_ref="chore/closeout-feat-batch-x", trusted=True, base="release")
    snap = _snap([b], {"x": "merged"}, archives={REPO: (pr,)}, default_branch={REPO: "main"})
    got = drive_pass(snap)
    assert [(a.kind, a.batch, a.pr) for a in got.actions] == [("blocked", "x", 5)]
    assert "is based on release, not main" in got.actions[0].detail
    assert (got.summary.closing, got.summary.blocked) == (0, 1)
    assert got.summary.waiting_on_operator
    # a default the clone could not give proves nothing: no merge, no blame, it waits
    unknown = drive_pass(replace(snap, default_branch={}))
    assert unknown.actions == () and (unknown.summary.closing, unknown.summary.blocked) == (1, 0)
    on_main = drive_pass(replace(snap, archives={REPO: (replace(pr, base="main"),)}))
    assert on_main.actions == ()  # the right base: admitted to the queue, never merged here
    assert [(a.kind, a.pr.number) for a in on_main.admitted.values()] == [("archive", 5)]


# ------------------------------------------------- claims (triage-claims R3, R6, R8, R10, R11)


def _claim(signer: str = "s-other", batch: str = "theirs") -> Any:
    from fr.triage.claims import Claim

    return Claim(
        signer=signer,
        batch=batch,
        claimed=NOW,
        heartbeat=NOW,
        expires=NOW + timedelta(hours=24),
        comment_id=7,
        created_at=NOW,
    )


def test_claim_refresh_and_release_actions_come_before_every_other_action() -> None:
    batches = [_batch("a", 1), _batch("b", 2)]
    got = drive_pass(
        _snap(
            batches,
            {"a": "proposed", "b": "proposed"},
            me="s-me",
            claims_owed=(("super-fr#1", "a"),),
            refresh_owed=(("super-fr#2", "b"),),
            releases_owed=(("super-fr#9", "old"),),
        )
    )
    assert [(a.kind, a.batch, a.key) for a in got.actions[:3]] == [
        ("claim", "a", "super-fr#1"),
        ("refresh", "b", "super-fr#2"),
        ("release", "old", "super-fr#9"),
    ]
    assert [a.kind for a in got.actions[3:]] == ["dispatch", "dispatch"]


def test_a_held_batch_gets_one_held_action_and_nothing_else() -> None:
    batches = [_batch("a", 1, ids=["super-fr#1", "super-fr#2"]), _batch("b", 3)]
    held = {"super-fr#1": _claim(), "super-fr#2": _claim()}
    got = drive_pass(_snap(batches, {"a": "proposed", "b": "proposed"}, me="s-me", held=held))
    assert _kinds(got.actions) == [("held", "a"), ("dispatch", "b")]
    assert "super-fr#1" in got.actions[0].detail and "s-other" in got.actions[0].detail
    assert "super-fr#2" in got.actions[0].detail


def test_a_held_batch_takes_no_merge_closeout_or_archive() -> None:
    batches = [
        _dispatched("pr", 1, ids=["super-fr#1"]),
        _dispatched("done", 2, events=[{"kind": "post_merge", "at": DISPATCHED}]),
    ]
    stages = {"pr": "pr-open", "done": "merged"}
    held = {"super-fr#1": _claim(), "super-fr#2": _claim()}
    got = drive_pass(_snap(batches, stages, me="s-me", held=held, released=frozenset({"done"})))
    assert sorted(a.kind for a in got.actions) == ["held", "held"]


def test_a_live_held_batch_counts_against_the_cap_and_a_proposed_one_does_not() -> None:
    batches = [_dispatched("live", 1), _batch("prop", 2), _batch("free", 3)]
    stages = {"live": "dispatched", "prop": "proposed", "free": "proposed"}
    held = {"super-fr#1": _claim(), "super-fr#2": _claim()}
    got = drive_pass(_snap(batches, stages, me="s-me", held=held, max_inflight=2))
    assert ("dispatch", "free") in _kinds(got.actions)  # the proposed held one took no slot
    capped = drive_pass(_snap(batches, stages, me="s-me", held=held, max_inflight=1))
    assert ("dispatch", "free") not in _kinds(capped.actions)  # the live held one holds the slot
    assert capped.summary.in_flight == 1


def test_a_merged_batch_keeps_refreshing_and_is_released_only_once_archived() -> None:
    batches = [_dispatched("m", 1, events=[{"kind": "post_merge", "at": DISPATCHED}])]
    got = drive_pass(
        _snap(
            batches,
            {"m": "merged"},
            me="s-me",
            refresh_owed=(("super-fr#1", "m"),),
            released=frozenset({"m"}),
        )
    )
    assert _kinds(got.actions)[0] == ("refresh", "m")
    assert not [a for a in got.actions if a.kind == "release"]
    archived = drive_pass(
        _snap(
            batches,
            {"m": "merged"},
            me="s-me",
            releases_owed=(("super-fr#1", "m"),),
            archived=frozenset({"m"}),
        )  # fmt: skip
    )
    assert _kinds(archived.actions)[0] == ("release", "m")


def test_a_held_batch_is_counted_held_not_blocked_and_the_drive_stalls_on_it() -> None:
    """Review p2-r5: waiting on another scope is not waiting on the operator."""
    batches = [_batch("a", 1, ids=["super-fr#1"])]
    held = {"super-fr#1": _claim()}
    got = drive_pass(_snap(batches, {"a": "proposed"}, me="s-me", held=held))
    assert (got.summary.held, got.summary.blocked) == (1, 0)
    assert got.held_by == (("a", ("s-other",)),)
    assert got.summary.stalled and not got.summary.done
    assert not got.summary.waiting_on_operator
    assert summary_line(got.summary).endswith(", held 1")


def test_held_batches_do_not_stall_a_drive_that_has_other_work() -> None:
    batches = [_batch("a", 1, ids=["super-fr#1"]), _batch("b", 3)]
    held = {"super-fr#1": _claim()}
    got = drive_pass(_snap(batches, {"a": "proposed", "b": "proposed"}, me="s-me", held=held))
    assert got.summary.held == 1 and not got.summary.stalled


# --------------------------------- driver-sessions §D (R7): idle sessions, one pure rule


def _idle(batch: Batch, **kw: Any) -> IdleSession | None:
    kw.setdefault("status", "idle")
    kw.setdefault("stage", "merged" if kw.get("closeout") else "dispatched")
    kw.setdefault("archives", ())
    kw.setdefault("closeout", False)
    kw.setdefault("threshold", 60)
    return idle_session(batch, repo=REPO, now=NOW, **kw)


def test_a_batch_session_idle_past_the_threshold_with_no_pr_is_reported() -> None:
    got = _idle(_dispatched("x", 1))
    assert got is not None
    assert (got.item, got.batch, got.closeout) == (batch_item_id(REPO, "x"), "x", False)
    assert got.since == datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
    assert got.minutes_since == 26 * 60
    assert _idle(_dispatched("x", 1), status="done") is not None


@pytest.mark.parametrize("status", ["working", "blocked", "absent", "unknown", None])
def test_a_session_that_is_not_idle_or_done_is_never_reported(status: str | None) -> None:
    assert _idle(_dispatched("x", 1), status=status) is None


def test_the_threshold_is_at_least_not_older_than() -> None:
    # dispatched 2026-10-01 10:00; NOW is 26 h later, so 1560 min is exactly "at least".
    assert _idle(_dispatched("x", 1), threshold=26 * 60) is not None
    assert _idle(_dispatched("x", 1), threshold=26 * 60 + 1) is None


def test_a_young_dispatch_or_one_with_a_pr_is_not_reported() -> None:
    young = idle_session(
        _dispatched("x", 1), repo=REPO, closeout=False, status="idle", stage="dispatched",
        archives=(), now=datetime(2026, 10, 1, 10, 59, tzinfo=UTC), threshold=60,
    )  # fmt: skip
    assert young is None
    for stage in ("pr-open", "merged", "partial", "abandoned"):
        assert _idle(_dispatched("x", 1), stage=stage) is None


@pytest.mark.parametrize("stage", ["proposed", "cancelled"])
def test_a_batch_that_is_not_dispatched_is_owed_no_work(stage: str) -> None:
    assert _idle(_dispatched("x", 1), stage=stage) is None
    assert _idle(_closed("x", 1), closeout=True, stage=stage) is None


@pytest.mark.parametrize("stage", ["dispatched", "pr-open", "abandoned"])
def test_a_closeout_is_owed_only_once_the_batch_has_landed(stage: str) -> None:
    assert _idle(_closed("x", 1), closeout=True, stage=stage) is None
    assert _idle(_closed("x", 1), closeout=True, stage="partial") is not None


def test_a_closeout_idle_past_the_threshold_with_no_archive_pr_is_reported() -> None:
    got = _idle(_closed("x", 1), closeout=True)
    assert got is not None and got.closeout
    assert got.item == closeout_item_id(REPO, "x")
    assert got.since == datetime(2026, 10, 2, 11, 0, tzinfo=UTC) and got.minutes_since == 60
    open_pr = _archive(7, "chore/closeout-feat-batch-x", state="OPEN")
    assert _idle(_closed("x", 1), closeout=True, archives=(open_pr,)) is None


def test_a_finished_closeout_is_never_reported() -> None:
    merged = _archive(7, "chore/closeout-feat-batch-x", state="MERGED")
    assert _idle(_closed("x", 1), closeout=True, archives=(merged,)) is None


def test_a_closeout_with_no_event_or_a_recorded_archive_is_not_reported() -> None:
    assert _idle(_dispatched("x", 1), closeout=True) is None
    done = _closed("x", 1)
    done = done.model_copy(update={"events": [done.events[-1].model_copy(update={"archived": 5})]})
    assert _idle(done, closeout=True) is None


def _with_idle(*idle: IdleSession, **kw: Any) -> Snapshot:
    return _snap([_dispatched("x", 1)], {"x": "dispatched"}, idle=idle, **kw)


def _one_idle(closeout: bool = False) -> IdleSession:
    batch = _closed("x", 1) if closeout else _dispatched("x", 1)
    got = _idle(batch, closeout=closeout)
    assert got is not None
    return got


def test_the_driver_warns_once_per_idle_session_with_a_paste_ready_focus_command() -> None:
    idle = _one_idle()
    snap = _with_idle(idle, scope_args=("--repo", REPO, "--dir", "/some dir"))
    (action,) = drive_pass(snap).actions
    assert action.kind == "warn" and action.batch == "x"
    assert action.head == f"idle-session\0{batch_item_id(REPO, 'x')}\0{idle.since.isoformat()}"
    assert (
        f"{batch_item_id(REPO, 'x')} is idle, dispatched {idle.minutes_since} min ago, "
        "with no PR; focus it: "
    ) in action.detail
    assert action.detail.endswith(
        f"focus it: fr triage batch focus x --repo {REPO} --dir '/some dir'"
    )
    # Reported already: not repeated. The summary never moves.
    again = _with_idle(idle, warned=frozenset({action.head}))
    assert drive_pass(again).actions == ()
    assert drive_pass(snap).summary == drive_pass(again).summary


def test_a_closeout_warn_says_archive_pr_and_focuses_the_closeout() -> None:
    idle = _one_idle(closeout=True)
    (action,) = drive_pass(_with_idle(idle, scope_args=("--repo", REPO))).actions
    assert "close-out started" in action.detail and "with no archive PR" in action.detail
    assert f"fr triage batch focus x --closeout --repo {REPO}" in action.detail


def test_an_idle_session_outside_the_selection_is_not_reported() -> None:
    snap = _with_idle(_one_idle(), selected=frozenset())
    assert drive_pass(snap).actions == ()


def test_the_default_snapshot_has_no_idle_sessions() -> None:
    from fr.triage.model import Facts, Judgements
    from fr.triage.views import drive_snapshot

    assert _snap([], {}).idle == ()
    facts = Facts.model_validate(
        {
            "schema": 6,
            "scope": "o/r",
            "kind": "repo",
            "collected_at": "2026-10-02T12:00:00Z",
            "repos": [REPO],
            "issues": [],
        }
    )
    assert drive_snapshot(facts, Judgements.model_validate({"schema": 3})).idle == ()


# ------------------------------- an adopted batch (spec 2026-10-06-triage-batch-adopt §F)

ADOPTED_AT = "2026-10-01T10:00:00Z"


def _adopted(bid: str, n: int, *, branch: str, **kw: Any) -> Batch:
    """A batch whose last dispatch is an adoption: runner herdr, a tab id as handle,
    and a recorded *branch* that may differ from `batch_branch`."""
    event = {"kind": "dispatch", "at": ADOPTED_AT, "runner": "herdr", "handle": "w7:t5",
             "branch": branch}  # fmt: skip
    return _batch(bid, n, events=[event, *kw.pop("events", [])], **kw)


def test_recorded_branch_is_the_last_dispatch_branch_else_the_batch_branch() -> None:
    from fr.triage.batch import recorded_branch

    assert recorded_branch(_batch("x", 1)) == "feat/batch-x"
    assert recorded_branch(_batch("y", 2, skill="debug")) == "fix/batch-y"
    assert recorded_branch(_adopted("z", 3, branch="feat/hand-started")) == "feat/hand-started"


def test_the_closeout_brief_names_the_recorded_branch() -> None:
    b = _adopted("x", 1, branch="feat/hand-started")
    assert "fr pickup --branch feat/hand-started" in closeout_brief(
        b, run=None, checkout=Path("/w/x")
    )
    assert "on feat/hand-started has merged" in closeout_brief(b, run="r", checkout=Path("/w"))


def test_archive_attribution_by_head_uses_the_recorded_branch() -> None:
    b = _adopted("x", 1, branch="feat/hand-started",
                 events=[{"kind": "closeout", "at": "2026-10-02T11:00:00Z", "runner": "fake",
                          "handle": "h", "run": None, "archive": None}])  # fmt: skip
    event = b.events[-1]
    assert attributed(_archive(1, "chore/closeout-feat-hand-started"), b, event)  # type: ignore[arg-type]
    assert not attributed(_archive(2, "chore/closeout-feat-batch-x"), b, event)  # type: ignore[arg-type]


def test_the_dispatch_comment_names_the_recorded_branch() -> None:
    from fr.triage.batch_dispatch import dispatch_comment

    b = _adopted("x", 1, branch="feat/hand-started")
    assert "Branch `feat/hand-started`." in dispatch_comment(
        b, batch_item_id(REPO, "x"), "super-fr#1"
    )


def _adopt_facts(pr: PullRequest) -> Any:
    from fr.triage.model import Facts, Issue

    return Facts(
        viewer="operator", schema=3, scope="derio-net--super-fr", kind="repo",
        collected_at="2026-10-02T12:00:00+00:00", repos=[REPO],
        issues=[Issue(repo=REPO, number=1, title="i", state="open",
                      url=f"https://github.com/{REPO}/issues/1")],
        prs=[pr], config={},
    )  # fmt: skip


def test_an_adopted_batch_matches_its_new_pr_and_is_driven_like_a_dispatched_one() -> None:
    """R13: in flight, its PR found, and its tab closed once it is finished."""
    from fr.triage.batch import batch_pr, derive_batch_stage

    b = _adopted("x", 1, branch="feat/batch-x")
    new = _pr("x", 101, author="operator", cross_repo=False, created_at="2026-10-01T10:00:05Z")
    old = _pr("x", 90, head_ref="feat/hand-started", author="operator", cross_repo=False,
              created_at="2026-09-30T00:00:00Z", state="CLOSED")  # fmt: skip
    facts = _adopt_facts(new)
    facts.prs.append(old)
    assert batch_pr(b, facts) == new
    assert derive_batch_stage(b, facts) == "pr-open"

    held = drive_pass(_snap([b, _batch("y", 2)], {"x": "dispatched", "y": "proposed"},
                            max_inflight=1))  # fmt: skip
    assert _kinds(held.actions) == [("held", "y")]

    item = batch_item_id(REPO, "x")
    done = drive_pass(
        _snap([_adopted("x", 1, branch="feat/batch-x", events=[
            {"kind": "closeout", "at": "2026-10-02T11:00:00Z", "runner": "fake", "handle": "h",
             "run": None, "archive": None, "archived": True}])],
            {"x": "merged"}, close_sessions=True, sessions=frozenset({item}))
    )  # fmt: skip
    assert [(a.kind, a.items) for a in done.actions if a.kind == "close"] == [("close", (item,))]


def test_a_batch_the_driver_refuses_is_a_hold_that_takes_no_in_flight_slot() -> None:
    """p4-r1 (spec 2026-10-07-cloud-triage §E): a batch the driver adapter refuses
    (another runner named explicitly) is a hold the PURE planner sees, so it takes no
    in-flight slot: with a cap of one, a refused batch first in order does not block the
    next one. It still counts as pending: another driver may yet dispatch it."""
    a, b = _batch("a", 1), _batch("b", 2)

    got = drive_pass(
        _snap(
            [a, b],
            {"a": "proposed", "b": "proposed"},
            max_inflight=1,
            refused={"a": "its launch.runner is herdr"},
        )
    )

    assert _kinds(got.actions) == [("held", "a"), ("dispatch", "b")]
    assert "herdr" in got.actions[0].detail
    assert got.summary.pending == 1 and got.summary.in_flight == 1


def test_a_dispatch_hold_turns_every_dispatch_into_a_pending_hold() -> None:
    """Spec 2026-10-12-quota-pacing §C: below the floor nothing is dispatched; each batch is
    held and counted pending, never `held`, so the drive is not stalled."""
    batches = [_batch("a", 1), _batch("b", 2)]
    got = drive_pass(
        _snap(batches, {"a": "proposed", "b": "proposed"}, dispatch_held="quota below floor")
    )
    assert [(a.kind, a.batch, a.detail) for a in got.actions] == [
        ("held", "a", "quota below floor"),
        ("held", "b", "quota below floor"),
    ]
    assert got.summary.pending == 2 and got.summary.held == 0
    assert not got.summary.stalled and not got.summary.idle


def test_drive_pass_emits_settle_actions_after_releases() -> None:
    batches = [_batch("a", 1)]
    got = drive_pass(
        _snap(
            batches,
            {"a": "proposed"},
            me="s-me",
            releases_owed=(("super-fr#9", "old"),),
            settles_owed=(("super-fr#3", "a"), ("super-fr#4", "")),
        )
    )
    assert [(a.kind, a.batch, a.key) for a in got.actions[:3]] == [
        ("release", "old", "super-fr#9"),
        ("settle", "a", "super-fr#3"),
        ("settle", "", "super-fr#4"),
    ]
    from fr.triage.batch_drive import action_line

    assert action_line(got.actions[1]) == "settle super-fr#3 (a): closed"
    assert action_line(got.actions[2]) == "settle super-fr#4: closed"


# ------------------------------------------- fr-ops R14 (p3-r9): the devops pre-merge hold


def test_p3_r9_the_queue_never_takes_a_pr_held_by_gate_devops() -> None:
    b = _dispatched("x", 1)
    snap0 = _snap([b], {"x": "pr-open"})
    entry = snap0.queue[0]
    # spec 2026-12-09-gates-and-queue R29a: the pre-merge hold is `ops-pre` now
    live = {"x": _live(entry.pr.number, entry.pr.head_oid, labels=("gate:ops-pre",))}
    plan = drive_pass(_snap([b], {"x": "pr-open"}, live=live))
    assert not [a for q in plan.queues for a in q.actions if a.kind == "queue-open"]
    (held,) = [a for a in plan.actions if a.kind == "held"]
    assert "awaiting DevOps" in held.detail and "gate:ops-pre-passed" in held.detail


def test_checks_verdict_reads_a_cancelled_required_check_as_pending() -> None:
    """Spec 2026-11-24-ci-economy R3: a cancelled check was superseded, never failing."""
    from fr.triage.batch_drive import checks_verdict

    required = [{"name": "test", "bucket": "cancel"}, {"name": "lint", "bucket": "pass"}]
    assert checks_verdict(required, {}, ci_none=False) == ("pending", ("test",))
    failing = [{"name": "test", "bucket": "cancel"}, {"name": "lint", "bucket": "fail"}]
    assert checks_verdict(failing, {}, ci_none=False) == ("failing", ("lint",))


# ------------------------------------- queue follow-ups (spec 2026-11-27-queue-followups)

_POST_MERGE = {"kind": "post_merge", "at": "2026-10-02T11:50:00Z"}


def _landed_by_queue(*bids: str) -> Any:
    from fr.triage.model import QueueRecord

    return QueueRecord.model_validate({
        "repo": REPO, "wave": 1, "scope": SID, "base": "base-sha",
        "events": [{"kind": "queue_land", "at": "2026-10-02T11:59:00Z", "main": "main-sha",
                    "entries": [{"batch": b} for b in bids]}],
    })  # fmt: skip


def test_closeout_due_queued_is_due_at_once() -> None:
    """R5: a queue landing waits for no release and no fallback."""
    from fr.triage.batch_drive import closeout_due

    assert closeout_due(released=False, merged_at=NOW, now=NOW, queued=True)
    assert not closeout_due(released=False, merged_at=NOW, now=NOW, queued=False)


def test_drive_pass_queue_landed_batch_closes_out_without_fallback() -> None:
    """R5: a batch a `queue_land` record of its repo names closes out a minute after."""
    b = _merged("x", 1, events=[_POST_MERGE])
    minute = {"x": NOW - timedelta(minutes=1)}
    snap = _snap([b], {"x": "merged"}, merged_at=minute, queue_records=(_landed_by_queue("x"),),
                 post_merge_repos=frozenset({REPO}))  # fmt: skip
    assert ("closeout", "x") in _kinds(drive_pass(snap).actions)
    plain = _snap([b], {"x": "merged"}, merged_at=minute, post_merge_repos=frozenset({REPO}))
    assert ("closeout", "x") not in _kinds(drive_pass(plain).actions)


def _two_landed(**kw: Any) -> Snapshot:
    """R6: a wave of two landed, ungated batches with post_merge recorded, neither landed
    by the queue: x merged 11 minutes ago, y 2 minutes ago."""
    x = _merged("x", 1, events=[_POST_MERGE])
    y = _merged("y", 2, events=[_POST_MERGE])
    merged_at = {"x": NOW - timedelta(minutes=11), "y": NOW - timedelta(minutes=2)}
    return _snap([x, y], {"x": "merged", "y": "merged"}, merged_at=merged_at,
                 post_merge_repos=frozenset({REPO}), **kw)  # fmt: skip


def test_wave_closeout_waits_for_every_member_due() -> None:
    """R6: no collected close-out while a member is not due; one `held` names it."""
    got = drive_pass(_two_landed())
    assert not any(a.kind == "closeout" for a in got.actions)
    (held,) = [a for a in got.actions if a.kind == "held"]
    assert held.batch == "y" and "y (not due)" in held.detail
    later = drive_pass(_two_landed(now=NOW + timedelta(minutes=9)))
    (start,) = [a for a in later.actions if a.kind == "closeout"]
    assert start.items == ("x", "y")
    assert not any(a.kind == "held" for a in later.actions)


def test_wave_closeout_held_for_unverified_member() -> None:
    """R6: an unverified member holds its wave's close-out; one not selected does not."""
    snap = _two_landed(now=NOW + timedelta(minutes=9), unverified=frozenset({"y"}))
    got = drive_pass(snap)
    assert not any(a.kind == "closeout" for a in got.actions)
    (held,) = [a for a in got.actions if a.kind == "held"]
    assert held.batch == "y" and "y (unverified)" in held.detail
    unselected = drive_pass(_two_landed(selected=frozenset({"x"})))
    (start,) = [a for a in unselected.actions if a.kind == "closeout"]
    assert start.items == ("x",)


def _y_snap(reason: str, exempt: str | None) -> Snapshot:
    """R6 (review p1-r5): x due; y blocks for *reason* unless *exempt* says it cannot hold
    the wave: held by the verb, gated, a hand-opened close-out PR, or a live per-batch tab."""
    from fr.triage.batch_drive import GateLedger

    hold = {"kind": "closeout_hold", "at": "2026-10-02T11:55:00Z", "item": "c", "reason": "r"}
    events: list[dict[str, Any]] = [_POST_MERGE, *([hold] if exempt == "hold" else [])]
    x = _merged("x", 1, events=[_POST_MERGE])
    y = _merged("y", 2, events=events)
    kw: dict[str, Any] = {"now": NOW if reason == "not due" else NOW + timedelta(minutes=9)}
    if reason == "unverified":
        kw["unverified"] = frozenset({"y"})
    if reason == "ledger unread":
        kw["ledger_unknown"] = frozenset({"y"})
    if exempt == "gated":
        kw["ledgers"] = {"y": GateLedger(pr=7, labels=frozenset({"gate:tester"}))}
    if exempt == "hand":
        kw["adopted"] = {"y": _live(895, "h895", head_ref="chore/closeout-feat-batch-y")}
    if exempt == "live":
        kw["existing"] = frozenset({closeout_item_id(REPO, "y")})
    merged_at = {"x": NOW - timedelta(minutes=11), "y": NOW - timedelta(minutes=2)}
    return _snap([x, y], {"x": "merged", "y": "merged"}, merged_at=merged_at,
                 post_merge_repos=frozenset({REPO}), **kw)  # fmt: skip


def _wave_start(snap: Snapshot) -> tuple[str, ...] | None:
    got = [a.items for a in drive_pass(snap).actions if a.kind == "closeout" and a.items]
    return got[0] if got else None


@pytest.mark.parametrize("reason", ["not due", "unverified", "ledger unread"])
def test_a_blocking_member_holds_its_wave(reason: str) -> None:
    """R6: a not-due, unverified or ledger-unread member holds the wave's close-out."""
    snap = _y_snap(reason, None)
    assert _wave_start(snap) is None
    (held,) = [a for a in drive_pass(snap).actions if a.kind == "held"]
    assert held.batch == "y" and f"y ({reason})" in held.detail


@pytest.mark.parametrize(
    ("reason", "exempt"),
    [
        (r, e)
        for r in ("not due", "unverified", "ledger unread")
        for e in ("hold", "gated", "hand", "live")
        if not (r == "ledger unread" and e == "gated")  # unread labels: gated is unknown
    ],
)
def test_a_member_that_cannot_hold_the_wave_does_not(reason: str, exempt: str) -> None:
    """R6 (review p1-r5): a member held by the verb, gated, or with a close-out of its own
    (hand-opened PR, live per-batch tab) does not hold its wave, whatever else it is."""
    snap = _y_snap(reason, exempt)
    assert _wave_start(snap) == ("x",)
    assert not any(a.kind == "held" and "waits for" in a.detail for a in drive_pass(snap).actions)


def test_a_waveless_batch_not_due_holds_no_other_waveless_batch() -> None:
    """R6 (review p1-r2): a batch with no wave stands alone (`wave_landings_done`)."""
    x = _merged("x", 1, events=[_POST_MERGE], wave=None)
    y = _merged("y", 2, events=[_POST_MERGE], wave=None)
    merged_at = {"x": NOW - timedelta(minutes=11), "y": NOW - timedelta(minutes=2)}
    snap = _snap([x, y], {"x": "merged", "y": "merged"}, merged_at=merged_at,
                 post_merge_repos=frozenset({REPO}))  # fmt: skip
    assert _wave_start(snap) == ("x",)
    assert not any(a.kind == "held" for a in drive_pass(snap).actions)


def test_queue_landed_by_repo_scopes_each_landing_to_its_repo() -> None:
    """R5: the batches a `queue_land` of a repo names are that repo's alone."""
    from fr.triage.batch_drive import queue_landed_by_repo
    from fr.triage.model import QueueRecord

    other = QueueRecord.model_validate({
        "repo": "derio-net/other", "wave": 1, "scope": SID, "base": "b",
        "events": [{"kind": "queue_land", "at": "2026-10-02T11:59:00Z", "main": "m",
                    "entries": [{"batch": "z"}]}],
    })  # fmt: skip
    got = queue_landed_by_repo([_landed_by_queue("x", "y"), other])
    assert got == {REPO: frozenset({"x", "y"}), "derio-net/other": frozenset({"z"})}
    assert queue_landed_by_repo([]) == {}


# ------------------------------------- quiet: the close-out runs in process (R8, R9)


def _quiet_landed(*bids: str, **kw: Any) -> Snapshot:
    batches = [_dispatched(b, i, events=kw.pop(f"{b}_events", [])) for i, b in enumerate(bids, 1)]
    kw.setdefault("merged_at", {b: NOW - timedelta(hours=1) for b in bids})
    kw.setdefault("placements", {REPO: "quiet"})
    return _snap(batches, dict.fromkeys(bids, "merged"), **kw)


def _quiet_hold(reason: str) -> dict[str, Any]:
    return {"kind": "closeout_hold", "at": "2026-10-02T11:30:00Z", "item": "feat__batch-a",
            "reason": reason}  # fmt: skip


def test_quiet_a_landed_batch_is_closed_out_in_process() -> None:
    plan = drive_pass(_quiet_landed("a", "b"))
    inline = [a for a in plan.actions if a.kind == "closeout-fr"]
    assert [(a.batch, a.key) for a in inline] == [("a", "feat/batch-a"), ("b", "feat/batch-b")]
    # no session, no collected close-out and no one-per-repo wait: each feature at once
    assert not [a for a in plan.actions if a.kind == "closeout"]
    assert plan.summary.closing == 2


def test_quiet_a_gated_batch_is_not_closed_out_by_the_driver() -> None:
    from fr.triage.batch_drive import GateLedger

    snap = _quiet_landed("a", ledgers={"a": GateLedger(pr=7, labels=frozenset({"gate:tester"}))})
    assert not [a for a in drive_pass(snap).actions if a.kind in ("closeout-fr", "closeout")]


def test_quiet_a_close_out_not_yet_due_waits() -> None:
    snap = _quiet_landed("a", merged_at={"a": NOW - timedelta(minutes=1)})
    assert not [a for a in drive_pass(snap).actions if a.kind == "closeout-fr"]


def test_quiet_a_held_close_out_is_one_need_and_not_tried_again_while_its_inputs_stand() -> None:
    reason = "a.md: Test Plan step 2 has no recorded outcome: Read the log."
    snap = _quiet_landed("a", a_events=[_quiet_hold(reason)])
    plan = drive_pass(snap)
    assert not [a for a in plan.actions if a.kind == "closeout-fr"]
    (held,) = [a for a in plan.actions if a.kind == "closeout-held"]
    assert reason in held.detail and "fr triage batch closeout" not in held.detail
    assert "fr closeout feature --feature feat/batch-a" in held.detail  # the explicit retry
    assert plan.summary.closing == 0


def test_quiet_a_held_close_out_whose_inputs_changed_is_tried_again() -> None:
    old = "a.md: Test Plan step 1 has no recorded outcome: Run it."
    snap = _quiet_landed("a", a_events=[_quiet_hold(old)], closeout_retry=frozenset({"a"}))
    plan = drive_pass(snap)
    assert [a.batch for a in plan.actions if a.kind == "closeout-fr"] == ["a"]
    assert not [a for a in plan.actions if a.kind == "closeout-held"]


def test_quiet_a_hold_no_read_can_see_stays_a_need() -> None:
    """Review p8-r5: a filing that failed inside the lock is no reason a read-only probe
    finds; the hold stands (a Need) until the feature's inputs change, never retried each
    pass."""
    snap = _quiet_landed("a", a_events=[_quiet_hold("could not file q#f1: forge refused")])
    for _ in range(2):
        plan = drive_pass(snap)
        assert not [a for a in plan.actions if a.kind == "closeout-fr"]
        (held,) = [a for a in plan.actions if a.kind == "closeout-held"]
        assert "could not file q#f1" in held.detail


def test_quiet_an_unreadable_placement_holds_the_close_out_with_a_need() -> None:
    """Review p8-r4: a repo whose placement cannot be read is no `repo`: no collected
    close-out, session, branch or PR is started; a Need names the read failure."""
    snap = _quiet_landed("a", placements={REPO: "unread: settings.yaml does not parse"})
    plan = drive_pass(snap)
    assert not [a for a in plan.actions if a.kind in ("closeout", "closeout-fr")]
    (held,) = [a for a in plan.actions if a.kind == "closeout-held"]
    assert "settings.yaml does not parse" in held.detail and "placement" in held.detail
    assert plan.summary.closing == 0


def test_repo_placement_keeps_the_verbs_hold_until_it_is_named() -> None:
    # under repo the reader `closeout_hold` keeps its meaning: never again until
    # `fr triage batch closeout <id>`, whatever the reasons now are
    snap = _quiet_landed("a", a_events=[_quiet_hold("old")], placements={REPO: "repo"},
                         closeout_retry=frozenset({"a"}))  # fmt: skip
    plan = drive_pass(snap)
    (held,) = [a for a in plan.actions if a.kind == "closeout-held"]
    assert "fr triage batch closeout a --yes" in held.detail
    assert not [a for a in plan.actions if a.kind in ("closeout-fr", "closeout")]
