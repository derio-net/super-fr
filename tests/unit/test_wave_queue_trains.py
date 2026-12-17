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


# --------------------------------- the waiting list for gated PRs (gates-and-queue R36a)


def _waves(**kw: Any) -> QueueSnapshot:
    """Ready PRs of waves 3 and 4: g3 and g4 gated (`gate:tester`), u4 ungated."""
    batches = [_batch("g3", 1, wave=3, events=[_approved(100, 10)]),
               _batch("g4", 2, wave=4, events=[_approved(101, 20)]),
               _batch("u4", 3, wave=4, events=[_approved(102, 30)])]  # fmt: skip
    live = {"g3": _live(100, "head-g3", labels=("gate:tester",)),
            "g4": _live(101, "head-g4", labels=("gate:tester@staging",)),
            "u4": _live(102, "head-u4", labels=())}  # fmt: skip
    from tests.unit.test_wave_queue_planner import _qs

    return _qs(batches, dict.fromkeys(live, "pr-open"), live=live,
               config=QueueConfig(depth=3), **kw)  # fmt: skip


def test_with_no_merged_pr_waiting_the_lowest_waves_gated_prs_go_first() -> None:
    plan = plan_queue(_waves())
    assert set(plan.entries) == {"g3", "u4"} and plan.waiting == ("g4",)
    assert _one(plan, "queue-build").entries == ("g3", "u4")
    known = states(_waves())
    assert known["g4"] == "waiting: gates of wave 3 (#100)"


def test_a_gated_pr_is_admitted_only_while_every_waiting_merged_pr_is_of_its_own_wave() -> None:
    from fr.triage.wave_queue import GatedMerged

    waiting4 = (GatedMerged(pr=90, wave=4, gates=("tester",)),)
    plan = plan_queue(_waves(gated_merged=waiting4))
    assert set(plan.entries) == {"g4", "u4"} and plan.waiting == ("g3",)
    assert states(_waves(gated_merged=waiting4))["g3"] == "waiting: gates of wave 4 (#90)"


def test_merged_prs_of_two_waves_waiting_admit_no_gated_pr() -> None:
    from fr.triage.wave_queue import GatedMerged

    both = (GatedMerged(pr=90, wave=4, gates=("tester",)),
            GatedMerged(pr=80, wave=3, gates=("ops-post",)))  # fmt: skip
    plan = plan_queue(_waves(gated_merged=both))
    assert plan.entries == ("u4",) and set(plan.waiting) == {"g3", "g4"}


def test_a_pr_with_no_post_merge_gate_is_admitted_from_any_wave() -> None:
    from fr.triage.wave_queue import GatedMerged

    plan = plan_queue(_waves(gated_merged=(GatedMerged(pr=90, wave=9, gates=("tester",)),)))
    assert plan.entries == ("u4",)


def test_an_instance_that_does_not_hold_a_final_is_not_counted() -> None:
    """R36b: `tester@prod` holds the close-out only, so neither a merged PR nor a ready one is
    waited on for it."""
    from fr.triage.wave_queue import GatedMerged

    envs = {"staging": True, "prod": False}
    merged = (GatedMerged(pr=90, wave=9, gates=("tester@prod",)),)
    plan = plan_queue(_waves(gated_merged=merged, final_envs=envs))
    assert set(plan.entries) == {"g3", "u4"} and plan.waiting == ("g4",)  # lowest first
    prod = _waves(final_envs=envs)
    live = {**prod.live, "g4": _live(101, "head-g4", labels=("gate:tester@prod",))}
    plan = plan_queue(replace(prod, live=live))
    assert set(plan.entries) == {"g3", "g4", "u4"}


def test_a_waiting_pr_holds_no_session_slot() -> None:
    from fr.triage.batch_drive import cap_occupants

    from tests.unit.test_triage_driver_cap import _wave28_snapshot

    snap, ids = _wave28_snapshot()
    assert cap_occupants(snap, snap.stages, waiting={"w28a"}) == frozenset(ids) - {"w28a"}


def test_a_waiting_prs_conflict_is_shown_and_not_handed_back() -> None:
    snap = _waves()
    live = {**snap.live, "g4": replace(snap.live["g4"], mergeable="CONFLICTING")}
    snap = replace(snap, live=live)
    plan = plan_queue(snap)
    assert "g4" in plan.waiting
    state = states(snap)["g4"]
    assert state.startswith("waiting: gates of wave 3") and "conflicts" in state


def test_an_operator_gated_pr_belongs_to_the_wave_whose_gates_are_open() -> None:
    from fr.triage.wave_queue import GatedMerged, OtherEntry

    snap = _waves(gated_merged=(GatedMerged(pr=90, wave=4, gates=("tester",)),))
    op = _live(200, "head-op", labels=("gate:tester",))
    snap = replace(snap, live={**snap.live, "operator#200": op},
                   others=(OtherEntry("operator#200", 200),))  # fmt: skip
    plan = plan_queue(snap)
    assert "operator#200" in plan.entries and "operator#200" not in plan.waiting


def test_with_the_gated_pr_read_unavailable_no_gated_pr_is_admitted_and_says_why() -> None:
    snap = _waves(gated_unread="the label list of derio-net/super-fr failed: HTTP 502")
    plan = plan_queue(snap)
    assert plan.entries == ("u4",) and set(plan.waiting) == {"g3", "g4"}
    assert "HTTP 502" in states(snap)["g3"] and states(snap)["g3"].startswith("waiting:")


def test_a_pr_whose_labels_were_not_read_waits_and_says_why() -> None:
    snap = _waves()
    snap = replace(snap, live={**snap.live, "u4": replace(snap.live["u4"], labels=None)})
    assert "u4" in plan_queue(snap).waiting
    assert "labels were not read" in states(snap)["u4"]
