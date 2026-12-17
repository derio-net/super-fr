"""Trains (spec 2026-12-09-gates-and-queue R35b): the queue closes a train of the PRs that are
ready when no other train is being tested or landed, builds its slots, tests them and lands the
green prefix in one push. A PR that becomes ready meanwhile joins the next train, for which
nothing is built until this one has ended.

`fr.triage.wave_queue.plan_queue` is pure: every test builds a snapshot by hand and reads the
plan it returns. A train's start and end are the record's `train_open` and `train_end` events.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from fr.triage.approval import First
from fr.triage.model import SCHEMA_17_EVENTS, QueueRecord
from fr.triage.wave_queue import (
    QueueConfig,
    QueueSnapshot,
    SlotCheck,
    plan_queue,
    replay,
    states,
)

from tests.unit.test_wave_queue_planner import (
    AT,
    DELIVERED,
    GREEN,
    MAIN,
    PENDING,
    _abc,
    _approved,
    _batch,
    _built,
    _green,
    _kinds,
    _land,
    _live,
    _one,
)

pytestmark = pytest.mark.own_artifacts

FAIL = SlotCheck("failing", ("test",))


def _open(*bids: str, base: str = MAIN, at: str = AT) -> dict[str, Any]:
    return {"kind": "train_open", "at": at, "base": base,
            "members": [{"batch": b} for b in bids]}  # fmt: skip


def _end(at: str = AT, detail: str = "") -> dict[str, Any]:
    return {"kind": "train_end", "at": at, "detail": detail}


def _with_d(snap: QueueSnapshot) -> QueueSnapshot:
    """*snap* with a fourth batch, d, approved last."""
    d = _batch("d", 4, events=[_approved(103, 40)])
    return replace(
        snap, batches=(*snap.batches, d), live={**snap.live, "d": _live(103, "head-d")},
        approvals={**snap.approvals, "d": First("head-d")},
        stages={**snap.stages, "d": "pr-open"},
        cursors={**snap.cursors, "d": ("head-d", DELIVERED, "read")},
    )  # fmt: skip


# ------------------------------------------------------------------ closing a train


def test_with_no_train_the_pass_closes_one_of_the_ready_prs_up_to_the_depth() -> None:
    plan = plan_queue(_abc())
    train = _one(plan, "queue-train")
    assert (train.entries, train.base) == (("a", "b"), MAIN)
    build = _one(plan, "queue-build")
    assert (build.entries, build.slots, build.base) == (("a", "b"), (1, 2), MAIN)
    assert _kinds(plan) == ["queue-train", "queue-build"]


def test_a_train_is_replayed_from_its_events_and_ends_with_train_end() -> None:
    from tests.unit.test_wave_queue_planner import _record

    rec = _record(_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    rep = replay(rec)
    assert rep.train is not None and rep.train.members == ("a", "b") and rep.trains
    ended = replay(_record(_open("a", "b"), _end()))
    assert ended.train is None and ended.trains


def test_the_train_events_need_judgements_schema_17() -> None:
    assert {"train_open", "train_end"} <= SCHEMA_17_EVENTS


def test_a_pr_ready_while_the_train_is_tested_is_ready_and_nothing_is_built_for_it() -> None:
    snap = _with_d(_abc(_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
                        slots={"s1": PENDING, "s2": PENDING}))  # fmt: skip
    plan = plan_queue(snap)
    assert plan.actions == ()
    known = states(snap)
    assert known["c"] == "ready" and known["d"] == "ready"
    assert known["a"].startswith("in train") and known["b"].startswith("in train")


def test_a_green_first_slot_waits_for_the_rest_of_its_train() -> None:
    """Before trains, a green slot 1 landed alone and slot 2 kept testing on it: a train lands
    its green prefix in one push, once its slots are decided."""
    plan = plan_queue(_abc(_open("a", "b"), _built(1, "s1", "a"),
                           _built(2, "s2", "b", parent="s1"),
                           slots={"s1": GREEN, "s2": PENDING}))  # fmt: skip
    assert plan.actions == ()


def test_a_green_train_lands_in_one_push_and_ends_and_builds_nothing_more() -> None:
    plan = plan_queue(_abc(_open("a", "b"), _built(1, "s1", "a"),
                           _built(2, "s2", "b", parent="s1"),
                           slots=_green("s1", "s2")))  # fmt: skip
    land = _one(plan, "queue-land")
    assert (land.entries, land.sha) == (("a", "b"), "s2")
    assert _kinds(plan) == ["queue-land", "queue-train-end"]
    assert plan.entries == ("c",)


def test_the_next_pass_closes_the_next_train_on_the_new_tip() -> None:
    events = (_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
              _land("s2", "a", "b"), _end())  # fmt: skip
    live = {"c": _live(102, "head-c")}
    plan = plan_queue(_abc(*events, base="s2", live=live,
                           stages={"a": "merged", "b": "merged", "c": "pr-open"}))  # fmt: skip
    train = _one(plan, "queue-train")
    assert (train.entries, train.base) == (("c",), "s2")
    assert _one(plan, "queue-build").base == "s2"
    assert "queue-warn" not in _kinds(plan)  # the landing moved main, not a foreign push


def test_the_green_prefix_lands_the_first_red_is_handed_back_and_the_train_ends() -> None:
    events = (_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
              _built(2, "s2b", "b", parent="s1", at="2026-11-20T10:30:00Z"))  # fmt: skip
    plan = plan_queue(_abc(*events, slots={"s1": GREEN, "s2": FAIL, "s2b": FAIL},
                           sessions={"b": "idle"}))  # fmt: skip
    assert _kinds(plan) == ["queue-land", "queue-eject", "queue-train-end"]
    assert _one(plan, "queue-land").entries == ("a",)
    eject = _one(plan, "queue-eject")
    assert (eject.entries, eject.reason, eject.sha) == (("b",), "red", "s2b")
    assert plan.entries == ("c",)


def test_slots_after_a_red_one_are_not_kept_standing_and_join_the_next_train() -> None:
    events = (_open("a", "b", "c"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
              _built(3, "s3", "c", parent="s2"),
              _built(2, "s2b", "b", parent="s1", at="2026-11-20T10:30:00Z"),
              _built(3, "s3b", "c", parent="s2b", at="2026-11-20T10:30:00Z"))  # fmt: skip
    plan = plan_queue(_abc(*events, config=QueueConfig(depth=3), sessions={"b": "idle"},
                           slots={"s1": GREEN, "s2b": FAIL, "s3b": PENDING}))  # fmt: skip
    assert _kinds(plan) == ["queue-land", "queue-eject", "queue-train-end"]
    assert plan.entries == ("c",)  # out of the train: it joins the next one
    later = "2026-11-20T11:00:00Z"
    after = (*events, _land("s1", "a", at=later), {"kind": "queue_eject", "at": later,
             "entry": {"batch": "b"}, "reason": "red", "head": "head-b", "checks": ["test"]},
             _end(at=later))  # fmt: skip
    nxt = plan_queue(_abc(*after, base="s1", config=QueueConfig(depth=3),
                          stages={"a": "merged", "b": "pr-open", "c": "pr-open"}))  # fmt: skip
    train = _one(nxt, "queue-train")
    assert (train.entries, train.base) == (("c",), "s1")


def test_a_first_red_slot_is_rebuilt_once_fresh_inside_its_train_and_nothing_lands() -> None:
    plan = plan_queue(_abc(_open("a", "b"), _built(1, "s1", "a"),
                           _built(2, "s2", "b", parent="s1"),
                           slots={"s1": GREEN, "s2": FAIL}))  # fmt: skip
    assert _kinds(plan) == ["queue-build"]
    build = _one(plan, "queue-build")
    assert (build.entries, build.slots, build.base, build.fresh_entry) == (
        ("b",), (2,), "s1", "b")  # fmt: skip


def test_a_red_first_slot_lands_nothing_and_ends_the_train() -> None:
    events = (_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
              _built(1, "s1b", "a", at="2026-11-20T10:30:00Z"),
              _built(2, "s2b", "b", parent="s1b", at="2026-11-20T10:30:00Z"))  # fmt: skip
    plan = plan_queue(_abc(*events, slots={"s1b": FAIL}, sessions={"a": "idle"}))
    assert _kinds(plan) == ["queue-eject", "queue-train-end"]


def test_a_member_whose_head_moved_is_built_again_inside_its_train() -> None:
    live = {"a": _live(100, "head-a"), "b": _live(101, "head-b2"), "c": _live(102, "head-c")}
    plan = plan_queue(_abc(_open("a", "b"), _built(1, "s1", "a"),
                           _built(2, "s2", "b", parent="s1"), live=live,
                           slots=_green("s1", "s2")))  # fmt: skip
    assert _kinds(plan) == ["queue-build"]
    build = _one(plan, "queue-build")
    assert (build.entries, build.base, build.slots) == (("b",), "s1", (2,))


def test_a_train_with_no_member_left_ends_and_the_next_one_closes() -> None:
    live = {"c": _live(102, "head-c")}
    plan = plan_queue(_abc(_open("a", "b"), _built(1, "s1", "a"),
                           _built(2, "s2", "b", parent="s1"), live=live,
                           stages={"a": "cancelled", "b": "cancelled",
                                   "c": "pr-open"}))  # fmt: skip
    assert _kinds(plan) == ["queue-train-end", "queue-train", "queue-build"]
    assert _one(plan, "queue-train").entries == ("c",)


def test_a_foreign_move_of_main_builds_the_same_members_again_as_a_new_train() -> None:
    """R35d: fr never moves `main` under its own train; a change that reaches it outside the
    queue does, and the train is built again on the new tip, with the same members."""
    snap = _with_d(_abc(_open("a", "b"), _built(1, "s1", "a"),
                        _built(2, "s2", "b", parent="s1"), base="f1",
                        slots=_green("s1", "s2")))  # fmt: skip
    plan = plan_queue(snap)
    assert "queue-land" not in _kinds(plan)
    train = _one(plan, "queue-train")
    assert (train.entries, train.base) == (("a", "b"), "f1")
    rebuild = _one(plan, "queue-rebuild")
    assert (rebuild.entries, rebuild.base) == (("a", "b"), "f1")


def test_a_record_from_before_trains_lands_its_standing_combinations_as_one_train() -> None:
    """A record an fr without trains wrote has no `train_open`: its standing combinations are
    the train, so a driver upgraded mid-flight lands them and goes on with trains."""
    plan = plan_queue(_abc(_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
                           slots=_green("s1", "s2")))  # fmt: skip
    assert _kinds(plan) == ["queue-land", "queue-train-end"]


def test_a_record_with_no_train_event_and_nothing_standing_closes_a_train() -> None:
    rec = QueueRecord.model_validate({"repo": "derio-net/super-fr", "scope": "s-11111111",
                                      "base": MAIN, "events": []})  # fmt: skip
    snap = replace(_abc(), records=(rec,))
    assert _kinds(plan_queue(snap)) == ["queue-train", "queue-build"]
