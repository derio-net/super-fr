"""The merge queue's pure planner (spec 2026-11-19-wave-merge-queue §A, §C, §M; R3, R8, R9,
R13, R14), as spec 2026-12-09-gates-and-queue R28 leaves it: one continuous queue per repo,
with no waves, no open or drained phase and no hold.

`fr.triage.wave_queue.plan_queue` is a function of a `QueueSnapshot` alone: no git, no
forge, no clock. Every test builds a snapshot by hand and reads the plan it returns.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fr.triage.approval import First, Void
from fr.triage.batch_drive import LivePr
from fr.triage.model import Batch, CursorPosition, QueueRecord
from fr.triage.wave_queue import (
    QueueAction,
    QueueConfig,
    QueuePlan,
    QueueSnapshot,
    SlotCheck,
    plan_queue,
)

pytestmark = pytest.mark.own_artifacts

REPO = "derio-net/super-fr"
ME = "s-11111111"
OTHER = "s-22222222"
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
AT = "2026-11-20T10:00:00Z"
MAIN = "m0" * 20
DELIVERED = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)


def _batch(bid: str, n: int, *, wave: int | None = 1, events: Sequence[dict[str, Any]] = (),
           **kw: Any) -> Batch:  # fmt: skip
    doc: dict[str, Any] = {
        "id": bid, "title": bid, "ids": [f"super-fr#{n}"], "wave": wave,
        "events": [
            {"kind": "dispatch", "at": "2026-11-20T09:00:00Z", "runner": "fake", "handle": "h",
             "branch": f"feat/batch-{bid}"},
            *events,
        ],
        **kw,
    }  # fmt: skip
    return Batch.model_validate(doc)


def _live(n: int, head: str = "", **kw: Any) -> LivePr:
    # labels read and none held unless told: an unread one waits (gates-and-queue R36a)
    return LivePr(number=n, state=kw.pop("state", "OPEN"), draft=kw.pop("draft", False),
                  head=head or f"head-{n}", checks=kw.pop("checks", "green"),
                  labels=kw.pop("labels", ()), **kw)  # fmt: skip


def _record(*events: dict[str, Any], wave: int | None = 1, base: str = MAIN,
            scope: str = ME) -> QueueRecord:  # fmt: skip
    return QueueRecord.model_validate(
        {"repo": REPO, "scope": scope, "base": base, "events": list(events)}
    )


def _open(at: str = AT) -> dict[str, Any]:
    return {"kind": "queue_open", "at": at}


def _built(slot: int, sha: str, bid: str, *, head: str = "", parent: str = MAIN,
           base: str = MAIN, at: str = AT) -> dict[str, Any]:  # fmt: skip
    return {"kind": "queue_built", "at": at, "slot": slot, "sha": sha, "entry": {"batch": bid},
            "head": head or f"head-{bid}", "patch_id": f"pid-{bid}", "base": base,
            "parent": parent}  # fmt: skip


def _land(main: str, *bids: str, at: str = AT) -> dict[str, Any]:
    return {"kind": "queue_land", "at": at, "main": main,
            "entries": [{"batch": b} for b in bids]}  # fmt: skip


def _eject(bid: str, reason: str = "red", at: str = AT, head: str | None = None) -> dict[str, Any]:
    doc = {"kind": "queue_eject", "at": at, "entry": {"batch": bid}, "reason": reason}
    return doc if head is None else {**doc, "head": head}


def _qs(
    batches: Sequence[Batch],
    stages: dict[str, str],
    *,
    live: dict[str, LivePr] | None = None,
    numbers: dict[str, int] | None = None,
    **kw: Any,
) -> QueueSnapshot:
    """A snapshot of REPO: every `pr-open` batch is approved and green unless told."""
    numbers = numbers or {b.id: 100 + i for i, b in enumerate(batches)}
    if live is None:
        live = {
            b.id: _live(numbers[b.id], f"head-{b.id}")
            for b in batches if stages.get(b.id) == "pr-open"
        }  # fmt: skip
    kw.setdefault("approvals", {bid: First(pr.head) for bid, pr in live.items()})
    kw.setdefault("base", MAIN)
    # Every open PR's run delivered unless a test says otherwise (batch-merge-readiness R1).
    kw.setdefault("cursors", {bid: (pr.head, DELIVERED, "read") for bid, pr in live.items()})
    return QueueSnapshot(
        repo=REPO,
        scope=ME,
        config=kw.pop("config", QueueConfig()),
        now=kw.pop("now", NOW),
        batches=tuple(batches),
        stages=stages,  # type: ignore[arg-type]
        live=live,
        **kw,
    )


def _kinds(plan: QueuePlan) -> list[str]:
    return [a.kind for a in plan.actions]


def _one(plan: QueuePlan, kind: str) -> QueueAction:
    (got,) = [a for a in plan.actions if a.kind == kind]
    return got


GREEN, PENDING = SlotCheck("green"), SlotCheck("pending")


def _green(*shas: str) -> dict[str, SlotCheck]:
    return {s: SlotCheck("green") for s in shas}


# ------------------------------------------------ one continuous queue (gates-and-queue R28)


def _spent(n: int) -> list[dict[str, Any]]:
    return [{"kind": "red_handback", "at": f"2026-11-20T09:4{i}:00Z", "pr": n, "head": f"r{i}",
             "checks": ["t"], "delivered": "session"} for i in range(2)]  # fmt: skip


def test_ready_entries_of_any_wave_are_built_with_no_open_action() -> None:
    """R28: one queue per repo runs whenever the driver runs; an entry is admitted when it is
    ready. No `queue_open`, no hold: the first pass builds."""
    batches = [_batch("w3", 1, wave=3), _batch("w4", 2, wave=4), _batch("loose", 3, wave=None),
               _batch("w2", 4, wave=2)]  # fmt: skip
    stages = {"w3": "dispatched", "w4": "pr-open", "loose": "pr-open", "w2": "merged"}
    plan = plan_queue(_qs(batches, stages))
    assert _kinds(plan) == ["queue-train", "queue-build"]  # R35b: a train of what is ready
    assert set(plan.entries) == {"w4", "loose"} and plan.waiting == ()
    assert _one(plan, "queue-build").base == MAIN


def test_the_plan_has_no_phase_and_no_action_opens_drains_or_holds() -> None:
    import dataclasses
    from typing import get_args

    from fr.triage import wave_queue

    assert {"phase", "wave"}.isdisjoint(f.name for f in dataclasses.fields(QueuePlan))
    kinds = set(get_args(wave_queue.QueueActionKind))
    assert kinds.isdisjoint({"queue-open", "queue-drain", "queue-hold", "queue-cleared"})
    for gone in ("QueuePhase", "HoldState", "HOLD_REF", "Hold", "hold_message", "parse_hold",
                 "queue_phase", "wave_queue_opened", "next_queue_wave", "effective_wave",
                 "is_deferred", "waits_on_queue", "hold_halt", "hold_halt_live",
                 "is_hold_halt", "CLEAR_COMMAND", "HOLD_HALT"):  # fmt: skip
        assert not hasattr(wave_queue, gone), gone


def test_an_entry_needs_an_open_pr_a_valid_approval_and_green_checks() -> None:
    batches = [_batch(b, i, wave=None) for i, b in enumerate(("red", "void", "closed", "ok"))]
    stages = dict.fromkeys(("red", "void", "closed", "ok"), "pr-open")
    live = {
        "red": _live(1, checks="failing"),
        "void": _live(2),
        "closed": _live(3, state="CLOSED"),
        "ok": _live(4),
    }
    approvals = {"red": First("head-1"), "void": Void("h"), "closed": First("head-3"),
                 "ok": First("head-4")}  # fmt: skip
    plan = plan_queue(_qs(batches, stages, live=live, approvals=approvals))
    assert plan.entries == ("ok",) and plan.waiting == ()


def test_nothing_is_built_while_main_is_unread_and_no_record_names_a_base() -> None:
    batches = [_batch("a", 1)]
    plan = plan_queue(_qs(batches, {"a": "pr-open"}, base=""))
    assert "queue-build" not in _kinds(plan) and plan.entries == ("a",)


def test_a_pass_with_no_scope_builds_nothing_and_never_raises() -> None:
    """No scope can own a new record, so the entries are listed and nothing is built."""
    plan = plan_queue(replace(_qs([_batch("a", 1)], {"a": "pr-open"}), scope=""))
    assert plan.actions == () and plan.entries == ("a",)


def test_an_old_open_record_is_the_queue_and_its_events_are_still_read() -> None:
    """Old `queue_open` events, and a hold-write halt an older fr recorded, are read: the
    record is the queue, and the halt stops nothing now that no hold exists."""
    halt = {"kind": "queue_halt", "at": AT, "state": "held", "land": "push", "main": MAIN,
            "detail": "hold write refused: the open hold: denied"}  # fmt: skip
    batches = [_batch("a", 1, events=[_approved(100, 10)])]
    rec = _record(_open(), _built(1, "s1", "a"), halt, wave=3)
    plan = plan_queue(_qs(batches, {"a": "pr-open"}, numbers={"a": 100}, records=(rec,),
                          slots=_green("s1")))  # fmt: skip
    assert _kinds(plan) == ["queue-land", "queue-train-end"]
    assert _one(plan, "queue-land").entries == ("a",)
    assert not any("hold" in a.detail for a in plan.actions)


def test_an_old_drained_record_is_done_and_the_queue_starts_afresh() -> None:
    drained = _record(_open(), _built(1, "s1", "x"), _land("s1", "x"),
                      {"kind": "queue_drain", "at": AT, "main": "s1"},
                      {"kind": "queue_cleared", "at": AT, "detail": "the release cleared it"},
                      wave=2)  # fmt: skip
    batches = [_batch("x", 1, wave=2), _batch("y", 2, wave=5)]
    plan = plan_queue(_qs(batches, {"x": "merged", "y": "pr-open"}, records=(drained,),
                          base="s1", live={"y": _live(101, "head-y")}))  # fmt: skip
    build = _one(plan, "queue-build")
    assert build.entries == ("y",) and build.base == "s1"
    assert "queue-warn" not in _kinds(plan)  # a new record's base is main: no foreign move


def test_a_deferred_or_requeued_batch_is_an_entry_once_ready() -> None:
    """The old `deferred` and `requeued` events load and hold nothing: no wave to leave."""
    moved = [{"kind": "deferred", "at": AT, "wave": 3},
             {"kind": "requeued", "at": "2026-11-20T10:05:00Z", "wave": 6}]  # fmt: skip
    batches = [_batch("a", 1, wave=3, events=moved[:1]), _batch("b", 2, wave=3, events=moved)]
    plan = plan_queue(_qs(batches, {"a": "pr-open", "b": "pr-open"}))
    assert set(plan.entries) == {"a", "b"}


def test_a_stalled_last_batch_is_no_need_with_no_wave_to_drain() -> None:
    batches = [_batch("a", 1), _batch("c", 3, events=_spent(102))]
    live = {"c": _live(102, checks="failing")}
    plan = plan_queue(_qs(batches, {"a": "merged", "c": "pr-open"}, live=live))
    assert plan.actions == ()
    assert not any("defer" in a.detail or "requeue" in a.detail for a in plan.actions)


# --------------------------------------------- building, depth and landing (R8, R9)


def _approved(n: int, minute: int) -> dict[str, Any]:
    return {"kind": "approval", "at": f"2026-11-20T09:{minute:02d}:00Z", "pr": n,
            "head": f"head-{n}"}  # fmt: skip


def _abc(*events: dict[str, Any], **kw: Any) -> QueueSnapshot:
    """The queue of a, b, c (approved in that order) at depth 2: its record holds no
    `queue_open`, as one the continuous queue starts (R28)."""
    batches = [
        _batch("c", 3, events=[_approved(102, 30)]),
        _batch("a", 1, events=[_approved(100, 10)]),
        _batch("b", 2, events=[_approved(101, 20)]),
    ]
    numbers = {"a": 100, "b": 101, "c": 102}
    stages = kw.pop("stages", dict.fromkeys("abc", "pr-open"))
    return _qs(batches, stages, numbers=numbers, records=(_record(*events, wave=None),),
               **kw)  # fmt: skip


def test_an_open_queue_builds_its_first_depth_entries_into_slots_on_the_base() -> None:
    plan = plan_queue(_abc())
    assert plan.entries == ("a", "b", "c")
    build = _one(plan, "queue-build")
    assert (build.entries, build.slots, build.base, build.fresh_entry) == (
        ("a", "b"), (1, 2), MAIN, "")  # fmt: skip
    assert "queue-land" not in _kinds(plan)


def test_both_slots_green_lands_the_prefix_at_the_second_slots_sha_and_ends_the_train() -> None:
    plan = plan_queue(_abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
                           slots=_green("s1", "s2")))  # fmt: skip
    land = _one(plan, "queue-land")
    assert (land.entries, land.sha) == (("a", "b"), "s2")
    # R35b: c joins the next train, which the next pass closes on the landed main
    assert _kinds(plan) == ["queue-land", "queue-train-end"]
    assert plan.entries == ("c",)


def test_a_green_first_slot_waits_for_the_second_of_its_train() -> None:
    plan = plan_queue(_abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
                           slots={"s1": GREEN, "s2": PENDING}))  # fmt: skip
    assert plan.actions == ()  # R35b: the green prefix lands in one push, once decided


def test_a_pending_first_slot_lands_nothing() -> None:
    plan = plan_queue(_abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
                           slots={"s1": PENDING, "s2": GREEN}))  # fmt: skip
    assert plan.actions == ()


def test_after_a_recorded_landing_the_queue_goes_on_from_the_landed_main() -> None:
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"), _land("s1", "a"),
              _built(1, "s3", "c", parent="s2", base="s1"))  # fmt: skip
    live = {"b": _live(101, "head-b"), "c": _live(102, "head-c")}
    plan = plan_queue(_abc(*events, base="s1", live=live, slots=_green("s2", "s3"),
                           stages={"a": "merged", "b": "pr-open", "c": "pr-open"}))  # fmt: skip
    land = _one(plan, "queue-land")
    assert (land.entries, land.sha) == (("b", "c"), "s3")
    assert _kinds(plan) == ["queue-land", "queue-train-end"]


def test_a_head_that_moved_since_its_build_is_built_again() -> None:
    live = {"a": _live(100, "head-a"), "b": _live(101, "head-b2"), "c": _live(102, "head-c")}
    plan = plan_queue(_abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"), live=live,
                           slots=_green("s1", "s2")))  # fmt: skip
    # R35b: the record's standing combination (a) is the train; it lands and the train ends
    assert _kinds(plan) == ["queue-land", "queue-train-end"]
    assert _one(plan, "queue-land").entries == ("a",)


def test_a_ci_none_repo_lands_each_built_combination_without_a_wait() -> None:
    plan = plan_queue(_abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
                           config=QueueConfig(ci="none")))  # fmt: skip
    assert _one(plan, "queue-land").entries == ("a", "b")


def test_a_later_waves_ready_entry_joins_the_queue_in_readiness_order() -> None:
    """R28: an entry is admitted when it is ready, whatever its batch's wave."""
    snap = _abc()
    later = _batch("w2", 9, wave=2, events=[_approved(109, 5)])
    live = {**snap.live, "w2": _live(109)}
    approvals = {**snap.approvals, "w2": First("head-109")}
    stages = {**snap.stages, "w2": "pr-open"}
    from dataclasses import replace

    cursors = {**snap.cursors, "w2": ("head-109", DELIVERED, "read")}
    plan = plan_queue(replace(snap, batches=(*snap.batches, later), live=live,
                              approvals=approvals, stages=stages, cursors=cursors))  # fmt: skip
    assert plan.entries == ("w2", "a", "b", "c") and plan.waiting == ()


# ---------------------------------------------------- a foreign move of main (R14)


def test_a_foreign_base_move_rebuilds_every_slot_on_the_new_base_and_says_so_once() -> None:
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    plan = plan_queue(_abc(*events, base="f1", slots=_green("s1", "s2")))
    assert "queue-land" not in _kinds(plan)
    rebuild = _one(plan, "queue-rebuild")
    assert (rebuild.entries, rebuild.slots, rebuild.base) == (("a", "b"), (1, 2), "f1")
    warn = _one(plan, "queue-warn")
    assert "f1" in warn.detail and warn.key
    again = plan_queue(_abc(*events, base="f1", warned=frozenset({warn.key})))
    assert _kinds(again) == ["queue-train", "queue-rebuild"]  # R35d: the same train again
    for action in (*plan.actions, *again.actions):
        assert "feat/batch-" not in action.detail  # no action names a PR head ref


def test_a_foreign_move_with_no_entry_left_adopts_the_new_main_and_waits() -> None:
    # p2-r2, R28: nothing queued and main moved under the queue: it says so and has nothing
    # to rebuild; no drain, the queue simply goes on from the moved main.
    snap = _abc(_built(1, "s1", "a"), _land("s1", "a"),
                stages={"a": "merged", "b": "cancelled", "c": "abandoned"}, base="f1")  # fmt: skip
    plan = plan_queue(snap)
    assert _kinds(plan) == ["queue-warn"] and plan.entries == ()


def test_once_rebuilt_on_the_new_base_the_queue_lands_again() -> None:
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
              _built(1, "r1", "a", parent="f1", base="f1"),
              _built(2, "r2", "b", parent="r1", base="f1"))  # fmt: skip
    plan = plan_queue(_abc(*events, base="f1", slots=_green("r1", "r2")))
    assert _one(plan, "queue-land").sha == "r2" and "queue-warn" not in _kinds(plan)


def test_an_unread_base_is_no_foreign_move() -> None:
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    plan = plan_queue(_abc(*events, base="", slots=_green("s1", "s2")))
    assert _one(plan, "queue-land").entries == ("a", "b")


# ------------------------------------------- ejection: red and conflicts (R6, R13)

FAIL = SlotCheck("failing", ("test",))


def _red_slot2(*extra: dict[str, Any], **kw: Any) -> QueuePlan:
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"), *extra)
    slots = {"s1": GREEN, "s2": FAIL, **{e["sha"]: FAIL for e in extra}}
    return plan_queue(_abc(*events, slots=slots, **kw))


def test_a_first_red_behind_a_green_slot_is_rebuilt_once_fresh_in_its_own_slot() -> None:
    plan = _red_slot2()
    assert "queue-land" not in _kinds(plan)  # R35b: the train lands once its slots decide
    build = _one(plan, "queue-build")
    assert build.fresh_entry == "b" and build.entries[0] == "b" and build.slots[0] == 2
    assert build.base == "s1"
    assert "queue-eject" not in _kinds(plan)


def test_a_second_red_at_the_same_tree_ejects_it_and_rebuilds_what_was_behind() -> None:
    plan = _red_slot2(_built(2, "s2b", "b", parent="s1", at="2026-11-20T10:30:00Z"),
                      sessions={"b": "idle"})  # fmt: skip
    eject = _one(plan, "queue-eject")
    assert (eject.entries, eject.reason, eject.sha, eject.checks) == (("b",), "red", "s2b",
                                                                      ("test",))  # fmt: skip
    assert eject.decision == "handback" and eject.batch == "b"
    assert _one(plan, "queue-land").entries == ("a",)
    assert _kinds(plan) == ["queue-land", "queue-eject", "queue-train-end"]  # c: next train
    assert plan.entries == ("c",)


def test_only_the_retried_entry_is_named_fresh_not_the_ones_built_behind_it() -> None:
    # p2-r3: a train of a, b, c at depth 3: b's combination is red once, so b is retried
    # fresh and c is built behind it again; only b is the R13 same-tree retry.
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
              _built(3, "s3", "c", parent="s2"))  # fmt: skip
    plan = plan_queue(_abc(*events, slots={"s1": GREEN, "s2": FAIL, "s3": PENDING},
                           config=QueueConfig(depth=3)))  # fmt: skip
    build = _one(plan, "queue-build")
    assert build.entries == ("b", "c") and build.fresh_entry == "b"


def test_a_red_ejection_names_the_head_it_left_at() -> None:
    plan = _red_slot2(_built(2, "s2b", "b", parent="s1", at="2026-11-20T10:30:00Z"),
                      sessions={"b": "idle"})  # fmt: skip
    assert _one(plan, "queue-eject").head == "head-b"


def test_the_red_decision_reads_the_session_and_the_budget() -> None:
    again = _built(2, "s2b", "b", parent="s1", at="2026-11-20T10:30:00Z")
    assert _one(_red_slot2(again, sessions={"b": "working"}), "queue-eject").decision == "wait"
    assert _one(_red_slot2(again, sessions={"b": "absent"}), "queue-eject").decision == (
        "needs_you"
    )
    spent = _spent(101)
    snap = _abc()
    batches = tuple(
        b.model_copy(update={"events": [*b.events, *(Batch.model_validate(
            {"id": "z", "title": "z", "ids": ["super-fr#9"], "events": spent}).events)]})
        if b.id == "b" else b
        for b in snap.batches
    )  # fmt: skip
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"), again)
    from dataclasses import replace

    plan = plan_queue(replace(_abc(*events, slots={"s1": GREEN, "s2": FAIL, "s2b": FAIL},
                                   sessions={"b": "idle"}), batches=batches))  # fmt: skip
    assert _one(plan, "queue-eject").decision == "needs_you"


def test_a_pending_rebuild_ejects_nothing_and_a_green_one_lands() -> None:
    again = _built(2, "s2b", "b", parent="s1", at="2026-11-20T10:30:00Z")
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"), again)
    plan = plan_queue(_abc(*events, slots={"s1": GREEN, "s2": FAIL, "s2b": GREEN}))
    assert _one(plan, "queue-land").entries == ("a", "b")
    assert "queue-eject" not in _kinds(plan)


def test_a_conflict_met_at_build_ejects_the_entry_through_the_conflict_decision() -> None:
    from fr.triage.wave_queue import BuildConflict

    events = ({"kind": "train_open", "at": AT, "base": MAIN,
               "members": [{"batch": "a"}, {"batch": "b"}]}, _built(1, "s1", "a"))  # fmt: skip
    plan = plan_queue(_abc(*events, conflicts={"b": BuildConflict("head-b", ("x.py",))}))
    eject = _one(plan, "queue-eject")
    assert (eject.entries, eject.reason, eject.paths, eject.decision) == (
        ("b",), "conflict", ("x.py",), "handback")  # fmt: skip
    # R35b: the train goes on with a alone; c joins the next train
    assert _kinds(plan) == ["queue-eject"] and plan.entries[0] == "a"


def test_conflicts_sharing_a_path_wait_behind_the_first_and_a_stale_one_is_ignored() -> None:
    from fr.triage.wave_queue import BuildConflict

    conflicts = {"b": BuildConflict("head-b", ("x.py",)), "c": BuildConflict("head-c", ("x.py",))}
    plan = plan_queue(_abc(conflicts=conflicts))
    got = [(a.entries, a.decision) for a in plan.actions if a.kind == "queue-eject"]
    assert got == [(("b",), "handback"), (("c",), "wait-behind")]
    stale = plan_queue(_abc(conflicts={"b": BuildConflict("head-old", ("x.py",))}))
    assert "queue-eject" not in _kinds(stale)


def test_a_conflict_ejection_names_its_head_and_keeps_the_entry_out_at_that_head() -> None:
    # p2-r1: a conflict at build has no `queue_built` for that head; the eject event's own
    # head keeps it out, and it re-enters once the head moves.
    from fr.triage.wave_queue import BuildConflict

    met = {"b": BuildConflict("head-b", ("x.py",))}
    plan = plan_queue(_abc(_built(1, "s1", "a"), conflicts=met))
    assert _one(plan, "queue-eject").head == "head-b"
    events = (_built(1, "s1", "a"), _eject("b", "conflict", head="head-b"))
    after = plan_queue(_abc(*events, conflicts=met))  # the executor may still report it
    assert "b" not in after.entries and "queue-eject" not in _kinds(after)
    assert "b" not in after.waiting  # p2-r4: ejected, not waiting (R25)
    live = {"a": _live(100, "head-a"), "b": _live(101, "head-b2"), "c": _live(102, "head-c")}
    moved = plan_queue(_abc(*events, live=live, conflicts=met))
    assert moved.entries == ("a", "c", "b") and "queue-eject" not in _kinds(moved)


def test_a_conflict_ejection_without_a_head_reads_the_batchs_conflict_event() -> None:
    from dataclasses import replace

    conflict = {"kind": "conflict", "at": AT, "head": "head-b", "paths": ["x.py"],
                "delivered": "session", "handle": "h"}  # fmt: skip
    snap = _abc(_built(1, "s1", "a"), _eject("b", "conflict"))
    batches = tuple(
        b.model_copy(update={"events": [*b.events, Batch.model_validate(
            {"id": "z", "title": "z", "ids": ["super-fr#9"], "events": [conflict]}).events[0]]})
        if b.id == "b" else b for b in snap.batches
    )  # fmt: skip
    assert "b" not in plan_queue(replace(snap, batches=batches)).entries
    assert "b" in plan_queue(snap).entries  # no head anywhere: it is let back in


def test_an_ejected_entry_re_enters_only_when_its_head_moves() -> None:
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"), _eject("b"))
    kept_out = plan_queue(_abc(*events))
    assert kept_out.entries == ("a", "c") and kept_out.waiting == ()  # p2-r4
    live = {"a": _live(100, "head-a"), "b": _live(101, "head-b2"), "c": _live(102, "head-c")}
    assert plan_queue(_abc(*events, live=live)).entries == ("a", "c", "b")


# ------------------------------------------------------------- purity


def test_the_planner_reaches_no_git_forge_process_or_clock() -> None:
    import ast

    from tests.unit.triage_fixtures import forbidden_imports

    path = Path(__file__).resolve().parents[2] / "packages/fr/src/fr/triage/wave_queue.py"
    banned = ("fr_dispatch", "subprocess", "fr.triage.gitseam", "fr.ghclient", "fr.gh", "os",
              "time", "shutil", "fr.commands", "fr.triage.queue_exec")  # fmt: skip
    assert forbidden_imports(path, "fr.triage", banned) == []
    calls = {
        n.func.attr
        for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
    }
    assert not calls & {"now", "utcnow", "today"}


# ------------------------------------------------ a halted queue (R11, R22, R24, R34; p3-r1)


REFUSED = "the default branch refused the queue's push (GH013)"


def _halt(state: str = "held", *, land: str = "push", main: str = MAIN,
          detail: str = REFUSED) -> dict[str, Any]:  # fmt: skip
    return {"kind": "queue_halt", "at": AT, "state": state, "detail": detail, "land": land,
            "main": main}  # fmt: skip


@pytest.mark.parametrize("state", ["held", "stopped"])
def test_a_recorded_halt_lands_and_builds_nothing_and_is_a_need(state: str) -> None:
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"), _halt(state))
    plan = plan_queue(_abc(*events, slots=_green("s1", "s2")))
    assert _kinds(plan) == ["queue-need"]
    need = _one(plan, "queue-need")
    assert "GH013" in need.detail and state in need.detail
    assert "queue.land" in need.detail  # what lifts it


def test_a_halt_lifts_when_the_operator_changes_queue_land() -> None:
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"), _halt("held"))
    plan = plan_queue(_abc(*events, slots=_green("s1", "s2"), config=QueueConfig(land="merge")))
    assert _one(plan, "queue-land").entries == ("a", "b")


def test_a_halt_lifts_when_the_default_branch_moves_and_the_queue_rebuilds() -> None:
    events = (_built(1, "s1", "a"), _halt("stopped", land="merge", main=MAIN))
    plan = plan_queue(_abc(*events, base="m1" * 20, slots=_green("s1"),
                           config=QueueConfig(land="merge")))  # fmt: skip
    assert "queue-need" not in _kinds(plan)
    assert _one(plan, "queue-rebuild").base == "m1" * 20


CHECK_PENDING = (
    "the default branch refused the queue's push (`git push ...` failed in /w: remote: error: "
    "GH013: Repository rule violations found for refs/heads/main. remote: Review all "
    "repository rules at https://github.com/o/r/rules?ref=refs%2Fheads%2Fmain remote: remote: "
    '- Required status check "ci-ok" is expected. remote: To https://github.com/o/r ! [remote '
    "rejected] abc -> main (push declined due to repository rule violations)). Under ..."
)
MIXED = CHECK_PENDING.replace(
    "remote: - Required",
    "remote: - Changes must be made through a pull request. remote: - Required",
)


def test_a_halt_for_a_required_check_still_expected_stops_nothing() -> None:
    """gh#1905: a halt an older fr recorded for a pending required check clears by itself:
    the planner lands the green combination again, with no Need."""
    events = (_built(1, "s1", "a"), _halt("held", detail=CHECK_PENDING))
    plan = plan_queue(_abc(*events, slots=_green("s1")))
    assert "queue-need" not in _kinds(plan)
    assert _one(plan, "queue-land").entries == ("a",)


def test_a_real_halt_before_a_pending_check_halt_still_stops_the_queue() -> None:
    events = (_built(1, "s1", "a"), _halt("held"), _halt("held", detail=CHECK_PENDING))
    plan = plan_queue(_abc(*events, slots=_green("s1")))
    assert _kinds(plan) == ["queue-need"]
    assert "GH013" in _one(plan, "queue-need").detail


def test_a_halt_naming_a_rule_besides_a_pending_check_still_stops_the_queue() -> None:
    """Review d-r1: a refusal that also names a rule that never clears by itself is a halt."""
    plan = plan_queue(_abc(_built(1, "s1", "a"), _halt("held", detail=MIXED), slots=_green("s1")))
    assert _kinds(plan) == ["queue-need"]


def test_is_check_pending_reads_every_violation_line() -> None:
    from fr.triage.wave_queue import is_check_pending

    assert is_check_pending(CHECK_PENDING)
    assert not is_check_pending(MIXED)
    assert not is_check_pending(REFUSED)
    two = "error: GH013: Repository rule violations found for refs/heads/main.\n" + (
        '- Required status checks "a" and "b" are expected.\nTo /tmp/o.git\n ! [remote rejected]'
    )
    assert is_check_pending(two)


def test_a_halt_is_a_blocked_action_of_the_pass_so_needs_you_lists_it() -> None:
    from fr.triage.queue_reports import queue_reports as _queue_reports

    plan = plan_queue(_abc(_built(1, "s1", "a"), _halt("held"), slots=_green("s1")))
    (action,) = _queue_reports(plan)
    assert action.kind == "blocked" and "GH013" in action.detail


# ------------------------------------------------ a lost slot lease (R4, R24; p3-r8)


def test_a_combination_whose_slot_push_lost_its_lease_is_built_again() -> None:
    from fr.triage.wave_queue import replay, slot_leases

    lost = {"kind": "queue_slot_lost", "at": AT, "slot": 1, "sha": "s1", "found": "x9"}
    record = _record(_open(), _built(1, "s1", "a"), lost)
    assert 1 not in replay(record).combos
    assert slot_leases([record]) == {1: "x9"}
    plan = plan_queue(_abc(_built(1, "s1", "a"), lost, slots=_green("s1")))
    assert "queue-land" not in _kinds(plan)
    assert _one(plan, "queue-build").entries == ("a", "b")


def test_slot_leases_are_the_last_recorded_sha_of_each_slot_across_records() -> None:
    from fr.triage.wave_queue import slot_leases

    old = _record(_open(), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    new = _record(_open(), _built(1, "s3", "c"))
    assert slot_leases([old, new]) == {1: "s3", 2: "s2"}


# ------------------------------------------------ what the queue landed (R12; p3-r4)


def test_queue_landed_names_every_batch_a_queue_landed() -> None:
    from fr.triage.wave_queue import queue_landed

    one = _record(_open(), _built(1, "s1", "a"), _land("s1", "a"))
    two = _record(_open(), _land("s9", "b"), wave=2)
    assert queue_landed([one, two]) == frozenset({"a", "b"})


def test_a_conflict_with_a_reason_names_it_in_the_ejection() -> None:
    from fr.triage.wave_queue import BuildConflict

    why = "rebase would drop content from its merge commits"
    plan = plan_queue(_abc(conflicts={"a": BuildConflict("head-a", ("x.py",), why)}))
    eject = _one(plan, "queue-eject")
    assert why in eject.detail and eject.reason == "conflict"


# ------------------------ the one other entry: a PR the operator added (gates-and-queue R29)


def _other(n: int, *, at: str = AT) -> Any:
    from fr.triage.wave_queue import OtherEntry

    when = datetime.fromisoformat(at.replace("Z", "+00:00"))
    return OtherEntry(key=f"operator#{n}", pr=n, at=when)


def _o(n: int, **kw: Any) -> tuple[Any, dict[str, LivePr]]:
    live = {f"operator#{n}": _live(n, f"head-operator-{n}", **kw.pop("live", {}))}
    return _other(n, **kw), live


def test_an_operator_entry_is_built_at_once_whatever_waves_are_unfinished() -> None:
    """R28: no between-waves queue: a ready operator entry is built like any other."""
    entry, live = _o(8)
    for batches, stages in (([], {}), ([_batch("w2", 1, wave=2)], {"w2": "dispatched"})):
        plan = plan_queue(_qs(batches, stages, live=live, others=(entry,)))
        assert _one(plan, "queue-build").entries == ("operator#8",) and plan.waiting == ()


def test_the_other_entry_is_the_operators_pr_alone() -> None:
    """R29: no close-out, archive, export or housekeeping entry is planned, admitted or
    trusted: the entry type has no kind to name one, and the snapshot no refused list."""
    import dataclasses

    from fr.triage.batch_drive_types import Admitted
    from fr.triage.wave_queue import OtherEntry

    assert [f.name for f in dataclasses.fields(OtherEntry)] == ["key", "pr", "at"]
    assert OtherEntry("operator#1", 1).kind == "operator"
    assert "kind" not in {f.name for f in dataclasses.fields(Admitted)}
    names = {f.name for f in dataclasses.fields(QueueSnapshot)}
    assert not names & {"refused", "refused_entries"}
    import fr.triage.readiness as readiness

    for gone in ("other_readiness", "refused_others", "Refused"):
        assert not hasattr(readiness, gone)


def test_an_operator_entry_needs_an_open_green_unconflicted_pr() -> None:
    for live in ({"checks": "pending"}, {"state": "MERGED"}, {"mergeable": "CONFLICTING"},
                 {"checks": "failing", "failing": ("lint",)}):  # fmt: skip
        entry, pr = _o(7, live=live)
        kinds = _kinds(plan_queue(_qs([], {}, live=pr, others=(entry,))))
        # R32: a red or conflicting head is a Need at once (no session takes it back)
        assert kinds == (["queue-need"] if "failing" in live or "mergeable" in live else []), live


def test_an_operator_entry_held_by_ops_pre_waits_until_its_pass_is_settled() -> None:
    entry, live = _o(7, live={"labels": ("gate:ops-pre",)})
    assert _kinds(plan_queue(_qs([], {}, live=live, others=(entry,)))) == []
    plan = plan_queue(_qs([], {}, live=live, others=(entry,), released=frozenset({entry.key})))
    assert _one(plan, "queue-build").entries == ("operator#7",)


def test_ready_operator_entries_are_built_oldest_first() -> None:
    old, live = _o(8, at="2026-11-20T09:00:00Z")
    new, live2 = _o(7, at="2026-11-20T10:00:00Z")
    plan = plan_queue(_qs([], {}, live={**live, **live2}, others=(new, old)))
    assert _one(plan, "queue-build").entries == ("operator#8", "operator#7")


def test_an_operator_entry_lands_when_its_combination_is_green() -> None:
    entry, live = _o(7)
    rec = _record(_built(1, "s1", "operator#7", head="head-operator-7") | {
        "entry": {"pr": 7, "kind": "operator"}}, wave=None)  # fmt: skip
    plan = plan_queue(_qs([], {}, live=live, others=(entry,), records=(rec,),
                          slots={"s1": SlotCheck("green")}))  # fmt: skip
    land = _one(plan, "queue-land")
    assert land.entries == ("operator#7",) and land.sha == "s1"


def test_a_legacy_entry_standing_in_a_slot_is_never_planned_or_landed() -> None:
    """R29: a close-out an older fr built is read as `legacy`: never an entry, never landed,
    whatever its combination's checks say."""
    built = _built(1, "s1", "x", head="head-9") | {
        "entry": {"pr": 9, "kind": "legacy", "was": "closeout"}}  # fmt: skip
    rec = QueueRecord.model_validate({"repo": REPO, "scope": ME, "base": MAIN,
                                      "events": [built]})  # fmt: skip
    entry, live = _o(7)
    plan = plan_queue(
        _qs(
            [],
            {},
            live={**live, "legacy#9": _live(9, "head-9")},
            others=(entry,),
            records=(rec,),
            slots={"s1": SlotCheck("green")},
        )
    )
    assert "legacy#9" not in plan.entries
    assert "queue-land" not in _kinds(plan)
    assert _one(plan, "queue-build").entries == ("operator#7",)


def test_an_operator_entry_ejected_at_its_head_is_a_need_and_stays_out_until_its_head_moves() -> (
    None
):
    entry, live = _o(9)
    eject = {"kind": "queue_eject", "at": AT, "entry": {"pr": 9, "kind": "operator"},
             "reason": "conflict", "head": "head-operator-9"}  # fmt: skip
    snap = _qs([], {}, records=(_record(eject),), live=live, others=(entry,))
    plan = plan_queue(snap)
    assert plan.entries == ()
    need = _one(plan, "queue-need")
    assert "PR #9" in need.detail
    from dataclasses import replace

    moved = replace(snap, live={entry.key: _live(9, "head-new")})
    assert _one(plan_queue(moved), "queue-build").entries == ("operator#9",)


# ------------------------------- overlap-aware order (2026-11-29-queue-overlap-authority R3, R4)


def _files(snap: QueueSnapshot, **files: Sequence[str]) -> QueueSnapshot:
    """*snap* with each named entry's PR changing *files*."""
    from dataclasses import replace

    live = {k: replace(v, files=tuple(files.get(k, v.files))) for k, v in snap.live.items()}
    return replace(snap, live=live)


def test_an_unbuilt_entry_sharing_a_file_with_one_ahead_goes_behind_one_that_shares_none() -> None:
    plan = plan_queue(_files(_abc(), a=["x.py"], b=["pkg/x.py"], c=["z.py"]))
    assert plan.entries == ("a", "c", "b")
    assert _one(plan, "queue-build").entries == ("a", "c")


def test_ahead_means_built_or_earlier_and_not_itself_behind() -> None:
    # R3's example: b shares with a, c only with b, so c is not behind (b is not ahead of it)
    plan = plan_queue(_files(_abc(), a=["x.py"], b=["x.py", "y.py"], c=["y.py"]))
    assert plan.entries == ("a", "c", "b")


def test_a_built_entry_is_never_moved_and_an_unbuilt_one_sharing_with_it_goes_behind() -> None:
    built = _abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    plan = plan_queue(_files(built, a=["x.py"], b=["x.py"], c=["z.py"]))
    assert plan.entries == ("a", "b", "c")  # b shares with a, but it is built: it stays
    plan = plan_queue(_files(_abc(_built(1, "s1", "a")), a=["x.py"], b=["x.py"], c=["z.py"]))
    assert plan.entries == ("a", "c", "b")


def test_an_entry_whose_files_are_unread_overlaps_nothing() -> None:
    plan = plan_queue(_files(_abc(), a=[], b=["x.py"], c=["x.py"]))
    assert plan.entries == ("a", "b", "c")  # a unread: b is not behind; c is behind b
    plan = plan_queue(_files(_abc(), a=["x.py"], b=[], c=["z.py"]))
    assert plan.entries == ("a", "b", "c")


def test_an_entry_whose_files_are_unread_is_said_once_per_entry_and_head() -> None:
    """Review l-errors-r3: R3 orders it as sharing nothing, and the planner says so once,
    a `queue-warn` keyed on (entry, head) that the driver adds to `warned`."""
    from dataclasses import replace

    snap = _files(_abc(), a=[], b=["x.py"], c=["x.py"])
    (warn,) = [a for a in plan_queue(snap).actions if a.kind == "queue-warn"]
    assert warn.detail == (
        "a: its PR's changed files were not read; it is ordered as sharing nothing"
    )
    said = replace(snap, warned=frozenset({warn.key}))
    assert "queue-warn" not in _kinds(plan_queue(said))
    assert warn.key.endswith(f"\0a\0{snap.live['a'].head}")  # a new head is said again
    # nothing read at all: there is no overlap order to warn about
    assert "queue-warn" not in _kinds(plan_queue(_abc()))


def test_generated_and_version_files_are_not_shared() -> None:
    cfg = QueueConfig(generated=("*.lock",), versioned=("pyproject.toml",))
    snap = _abc(config=cfg)
    plan = plan_queue(_files(snap, a=["uv.lock", "pkg/pyproject.toml", "a.py"],
                             b=["uv.lock", "pyproject.toml", "b.py"], c=["c.py"]))  # fmt: skip
    assert plan.entries == ("a", "b", "c")


def test_the_order_changes_no_wave_batch_or_approval() -> None:
    """R4: only the order moves; the same snapshot without files plans the same things."""
    for events in ((), (_built(1, "s1", "a"),)):
        bare = plan_queue(_abc(*events))
        moved = plan_queue(_files(_abc(*events), a=["x.py"], b=["x.py"], c=["z.py"]))
        assert moved.waiting == bare.waiting
        assert sorted(moved.entries) == sorted(bare.entries)
        assert _kinds(moved) == _kinds(bare)
        assert {a.wave for a in moved.actions} == {a.wave for a in bare.actions}


def test_the_queue_config_carries_the_repos_generated_and_version_files() -> None:
    """R3: the order reads the repo's own `generated:` globs and `version.files`."""
    from fr.triage.model import QueueBlock, TriageConfig
    from fr.triage.queue_exec import queue_config

    repo = TriageConfig.model_validate({
        "generated": ["*.lock"],
        "version": {"source": {"file": "pyproject.toml", "key": "version"},
                    "files": ["pyproject.toml"], "set": "true"},
    })  # fmt: skip
    got = queue_config(QueueBlock(ci="push"), repo)
    assert (got.generated, got.versioned) == (("*.lock",), ("pyproject.toml",))
    assert queue_config(QueueBlock(ci="push")).generated == ()
