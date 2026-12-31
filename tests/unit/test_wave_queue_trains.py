"""Trains (spec 2026-12-09-gates-and-queue R35b): the queue closes a train of the PRs that are
ready when no other train is being tested or landed, builds its slots, tests them and lands the
green prefix in one push. A PR that becomes ready meanwhile joins the next train, for which
nothing is built until this one has ended.

`fr.triage.wave_queue.plan_queue` is pure: every test builds a snapshot by hand and reads the
plan it returns. A train's start and end are the record's `train_open` and `train_end` events.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
from fr.triage.approval import UNREAD_HERE, First, Held, Unlabelled, dated
from fr.triage.label_trust import Unread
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
    NOW,
    PENDING,
    _abc,
    _approved,
    _batch,
    _built,
    _eject,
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


def test_a_waiting_pr_holds_no_outstanding_slot() -> None:
    from fr.triage.drive_limits import outstanding

    from tests.unit.test_triage_driver_cap import _wave28_snapshot

    snap, ids = _wave28_snapshot()
    assert set(outstanding(snap, snap.stages, waiting={"w28a"})) == set(ids) - {"w28a"}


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


# ------------------------------------------------ a red release (gates-and-queue R53, R52)

TRAIN = QueueConfig(release="train", release_program=("python3", "release_program.py"))
LATER = "2026-11-20T10:30:00Z"


def _rel(version: str = "9.6.0", sha: str = "") -> dict[str, Any]:
    return {"sha": sha or f"rel-{version}", "kind": "final", "version": version}


def _built_r(slot: int, sha: str, bid: str, *, parent: str = MAIN, at: str = AT,
             release: dict[str, Any] | None = None, retest: dict[str, Any] | None = None,
             checks: tuple[str, ...] = ()) -> dict[str, Any]:  # fmt: skip
    doc = {**_built(slot, sha, bid, parent=parent, at=at)}
    if release is not None:
        doc["release"] = release
    if retest is not None:
        doc["retest_of"], doc["retest_checks"] = retest, list(checks)
    return doc


def _released_train(**kw: Any) -> QueueSnapshot:
    events = (_open("a", "b"), _built_r(1, "s1", "a", release=_rel(sha="r1")),
              _built_r(2, "s2", "b", parent="s1", release=_rel(sha="r2")))  # fmt: skip
    extra = kw.pop("extra", ())
    return _abc(*events, *extra, config=TRAIN, **kw)


def test_a_red_slot_that_carried_a_release_is_tested_once_more_without_it() -> None:
    plan = plan_queue(_released_train(slots={"s1": GREEN, "s2": FAIL}))
    build = _one(plan, "queue-build")
    assert (build.entries, build.fresh_entry, build.no_release) == (("b",), "b", True)
    assert build.retest_of is not None and build.retest_of.version == "9.6.0"
    assert build.checks == ("test",)
    assert _kinds(plan) == ["queue-build"]


def test_red_again_without_its_release_the_pr_is_handed_back_as_today() -> None:
    retest = _built_r(2, "s2b", "b", parent="s1", at=LATER, retest=_rel(sha="r2"),
                      checks=("test",))  # fmt: skip
    plan = plan_queue(_released_train(extra=(retest,), slots={"s1": GREEN, "s2b": FAIL},
                                      sessions={"b": "idle"}))  # fmt: skip
    assert _kinds(plan) == ["queue-land", "queue-eject", "queue-train-end"]
    assert _one(plan, "queue-land").entries == ("a",)
    assert _one(plan, "queue-train-end").release_fault == ""


def test_green_without_its_release_the_release_is_at_fault_and_the_slots_before_land() -> None:
    retest = _built_r(2, "s2b", "b", parent="s1", at=LATER, retest=_rel(sha="r2"),
                      checks=("test",))  # fmt: skip
    plan = plan_queue(_released_train(extra=(retest,), slots={"s1": GREEN, "s2b": GREEN}))
    assert _kinds(plan) == ["queue-land", "queue-train-end"]
    land = _one(plan, "queue-land")
    assert (land.entries, land.sha) == (("a",), "s1")  # its release rides on s1's tip
    end = _one(plan, "queue-train-end")
    assert (end.release_fault, end.checks) == ("9.6.0", ("test",))
    assert "b" in plan.entries  # not handed back: it joins the next train


def test_the_next_train_carries_a_release_again_and_a_second_fault_blocks_it() -> None:
    first = (_open("b"), _built_r(1, "t1", "b", release=_rel(sha="q1")),
             _built_r(1, "t1b", "b", at=LATER, retest=_rel(sha="q1"), checks=("test",)),
             {**_end(at=LATER), "release_fault": "9.6.0", "checks": ["test"]})  # fmt: skip
    nxt = plan_queue(_abc(*first, config=TRAIN, stages={"a": "merged", "b": "pr-open",
                                                        "c": "pr-open"}))  # fmt: skip
    assert replay(nxt_record := _record_of(first)).faults == 1 and nxt_record
    assert not _one(nxt, "queue-build").no_release  # the next train carries it once more
    second = (*first, {**_open("b"), "at": "2026-11-20T11:00:00Z"},
              _built_r(1, "u1", "b", at="2026-11-20T11:00:00Z", release=_rel(sha="v1")),
              _built_r(1, "u1b", "b", at="2026-11-20T11:30:00Z", retest=_rel(sha="v1"),
                       checks=("test",)))  # fmt: skip
    plan = plan_queue(_abc(*second, config=TRAIN, slots={"u1b": GREEN},
                           stages={"a": "merged", "b": "pr-open", "c": "pr-open"}))  # fmt: skip
    block = _one(plan, "queue-release-block")
    assert (block.version, block.checks) == ("9.6.0", ("test",))


def _record_of(events: tuple[dict[str, Any], ...]) -> QueueRecord:
    from tests.unit.test_wave_queue_planner import _record

    return _record(*events, wave=None)


BLOCKED = {"kind": "release_blocked", "at": AT, "version": "9.6.0", "checks": ["test"]}


def test_while_a_release_is_blocked_trains_carry_none_prs_land_and_one_need_says_so() -> None:
    plan = plan_queue(_abc(BLOCKED, config=TRAIN))
    assert _one(plan, "queue-build").no_release
    need = [a for a in plan.actions if a.kind == "queue-need"]
    assert len(need) == 1 and "9.6.0 is blocked" in need[0].detail
    assert "fr triage queue release" in need[0].detail and "--retry" in need[0].detail
    assert replay(_record_of((BLOCKED,))).blocked is not None


def test_release_retry_lifts_the_block() -> None:
    retry = {"kind": "release_retry", "at": LATER, "by": "op"}
    rep = replay(_record_of((BLOCKED, retry)))
    assert rep.blocked is None and rep.faults == 0
    plan = plan_queue(_abc(BLOCKED, retry, config=TRAIN))
    assert not _one(plan, "queue-build").no_release
    assert "queue-need" not in _kinds(plan)


def test_the_release_events_need_judgements_schema_17() -> None:
    assert {"release_train", "release_blocked", "release_retry"} <= SCHEMA_17_EVENTS


# ------------------------------------------------ a release-only train (R52)


def _idle(*events: dict[str, Any], **kw: Any) -> QueueSnapshot:
    return _abc(*events, config=kw.pop("config", TRAIN),
                stages=dict.fromkeys("abc", "merged"), live={}, **kw)  # fmt: skip


def test_with_no_pr_ready_the_pass_asks_for_a_release_only_train() -> None:
    plan = plan_queue(_idle())
    act = _one(plan, "queue-release-train")
    assert (act.base, act.version) == (MAIN, "")
    assert plan_queue(_idle(config=QueueConfig())).actions == ()  # no release under workflow


def test_a_ready_pr_goes_in_a_train_of_its_own_and_no_release_only_train_forms() -> None:
    assert "queue-release-train" not in _kinds(plan_queue(_abc(config=TRAIN)))


def test_an_asked_version_forms_a_release_only_train_even_with_prs_ready() -> None:
    asked = {"kind": "release_retry", "at": AT, "version": "10.0.0", "by": "op"}
    act = _one(plan_queue(_abc(asked, config=TRAIN)), "queue-release-train")
    assert act.version == "10.0.0"


def test_no_release_only_train_forms_while_a_release_is_blocked() -> None:
    assert "queue-release-train" not in _kinds(plan_queue(_idle(BLOCKED)))


RT = {"kind": "release_train", "at": AT, "base": MAIN, "slot": 1,
      "release": {"sha": "rt", "kind": "final", "version": "9.6.0"}}  # fmt: skip


def test_a_release_only_train_waits_lands_alone_when_green_and_ends() -> None:
    assert plan_queue(_idle(RT, slots={"rt": PENDING})).actions == ()
    assert plan_queue(_idle(RT, slots={"rt": PENDING})).releasing
    plan = plan_queue(_idle(RT, slots={"rt": GREEN}))
    assert _kinds(plan) == ["queue-land", "queue-train-end"]
    land = _one(plan, "queue-land")
    assert (land.entries, land.sha, land.reason) == ((), "rt", "release")


def test_a_red_release_only_train_ends_with_its_release_at_fault() -> None:
    plan = plan_queue(_idle(RT, slots={"rt": FAIL}))
    end = _one(plan, "queue-train-end")
    assert (end.release_fault, end.checks) == ("9.6.0", ("test",))


def test_a_blocked_release_lets_pr_trains_start_though_its_ask_stands() -> None:
    """Lens l-tests-r17: only an ask that may still form its train goes before pull requests."""
    asked = {"kind": "release_retry", "at": AT, "version": "9.6.0", "by": "op"}
    assert replay(_record_of((asked, BLOCKED))).asked is not None
    assert "queue-train" in _kinds(plan_queue(_abc(asked, BLOCKED, config=TRAIN)))
    assert "queue-train" not in _kinds(plan_queue(_abc(asked, config=TRAIN)))


def test_a_release_only_train_that_lands_clears_the_asked_version() -> None:
    asked = {"kind": "release_retry", "at": AT, "version": "9.6.0", "by": "op"}
    rep = replay(_record_of((asked, RT, {"kind": "queue_land", "at": LATER, "main": "rt",
                                          "entries": []}, _end(at=LATER))))  # fmt: skip
    assert rep.asked is None and rep.release_train is None and rep.base == "rt"


# ------------------------------------------------ a refused asked release (review p10-r1)

ASKED = {"kind": "release_retry", "at": AT, "version": "9.6.0", "by": "op"}
REFUSED = {"kind": "release_refused", "at": LATER, "version": "9.6.0",
           "reason": "the asked 9.6.0 exists already"}  # fmt: skip


def test_a_refused_asked_release_lets_pr_trains_go_on_and_one_need_names_it() -> None:
    plan = plan_queue(_abc(ASKED, REFUSED, config=TRAIN))
    assert "queue-release-train" not in _kinds(plan)
    assert "queue-train" in _kinds(plan)  # the PRs land
    (need,) = [a for a in plan.actions if a.kind == "queue-need"]
    assert "9.6.0" in need.detail and "exists already" in need.detail
    assert "--cancel" in need.detail
    rep = replay(_record_of((ASKED, REFUSED)))
    assert rep.asked is None and rep.refused is not None


def test_cancel_drops_an_ask_and_its_refusal() -> None:
    cancel = {"kind": "release_retry", "at": "2026-11-20T11:00:00Z", "cancel": True, "by": "op"}
    rep = replay(_record_of((ASKED, cancel)))
    assert rep.asked is None
    rep = replay(_record_of((ASKED, REFUSED, cancel)))
    assert rep.refused is None
    assert "queue-need" not in _kinds(plan_queue(_abc(ASKED, REFUSED, cancel, config=TRAIN)))


def test_the_refused_event_needs_judgements_schema_17() -> None:
    assert "release_refused" in SCHEMA_17_EVENTS


@pytest.mark.parametrize("gates", [("ops-pre",), ("ops-post@Prod",)])
def test_a_merged_pr_held_by_ops_pre_or_a_malformed_hold_holds_gated_prs(
    gates: tuple[str, ...],
) -> None:
    """Lens l-errors-r5: such a merged PR holds a final (`fr release status`), so the queue
    reads it as waiting, as it reads a held tester instance."""
    from fr.triage.wave_queue import GatedMerged

    both = (GatedMerged(pr=90, wave=4, gates=("tester",)), GatedMerged(pr=80, wave=3, gates=gates))
    plan = plan_queue(_waves(gated_merged=both))
    assert plan.entries == ("u4",) and set(plan.waiting) == {"g3", "g4"}


# -- review t8-b2 (R34b): a driver stopped between the land and the eject of a red slot ----


def _stopped_after(release: str, *, ejected: bool) -> Any:
    """a and b land, c failed twice (R13's one fresh rebuild included); the driver stopped
    right after the land (and, with *ejected*, after the eject too), before `train_end`."""
    from fr.triage.wave_queue import QueueConfig

    rel = lambda v, sha: {"sha": sha, "kind": "rc", "version": v}  # noqa: E731
    train = release == "train"
    s1 = {**_built(1, "s1", "a"), **({"release": rel("1.0.1-rc.1", "r1")} if train else {})}
    s2 = {**_built(2, "s2", "b", parent="s1"),
          **({"release": rel("1.0.1-rc.2", "r2")} if train else {})}  # fmt: skip
    s3 = _built(3, "s3", "c", parent="s2")
    s3b = _built(3, "s3b", "c", parent="s2")
    main_after = "r2" if train else "s2"
    events = [_open("a", "b", "c"), s1, s2, s3, s3b, _land(main_after, "a", "b")]
    if ejected:
        events.append(_eject("c", head="head-c"))
    config = QueueConfig(depth=3, release=release,  # type: ignore[arg-type]
                         release_program=("python3", "x.py") if train else ())  # fmt: skip
    return plan_queue(_abc(*events, config=config, base=main_after,
                           stages={"a": "merged", "b": "merged", "c": "pr-open"},
                           slots={"s1": SlotCheck("green"), "s2": SlotCheck("green"),
                                  "s3": FAIL, "s3b": FAIL}))  # fmt: skip


@pytest.mark.parametrize("release", ["workflow", "train"])
def test_a_red_slot_recorded_before_a_stop_is_ejected_never_retested(release: str) -> None:
    """t8's probe, flipped: under a train release the land pushes the release commit, so the
    new `main` is the landed slot's release, not its combination. c's red result is durable:
    the next pass ejects it and builds nothing for it, as without a release."""
    kinds = _kinds(_stopped_after(release, ejected=False))
    assert "queue-eject" in kinds, kinds
    assert not [a for a in _stopped_after(release, ejected=False).actions
                if a.kind == "queue-build" and "c" in a.entries]  # fmt: skip


@pytest.mark.parametrize("release", ["workflow", "train"])
def test_a_slot_ejected_before_a_stop_is_neither_rebuilt_nor_handed_back_again(
    release: str,
) -> None:
    plan = _stopped_after(release, ejected=True)
    assert not [a for a in plan.actions if "c" in a.entries], plan.actions


# ------------------------- a combination whose gate failed only on a cancelled job (#1816)

RERUN = SlotCheck("pending", rerun=(7,))


def test_a_cancelled_only_slot_is_rerun_and_neither_rebuilt_nor_ejected() -> None:
    events = (_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    plan = plan_queue(_abc(*events, slots={"s1": GREEN, "s2": RERUN}))
    assert _kinds(plan) == ["queue-rerun"]
    rerun = _one(plan, "queue-rerun")
    assert (rerun.sha, rerun.runs, rerun.entries) == ("s2", (7,), ("b",))


def test_a_slot_behind_a_red_one_is_not_rerun_since_it_is_built_again() -> None:
    events = (_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    plan = plan_queue(_abc(*events, slots={"s1": FAIL, "s2": RERUN}))
    assert "queue-rerun" not in _kinds(plan) and "queue-build" in _kinds(plan)


def test_a_cancelled_only_release_train_is_rerun_and_its_release_not_at_fault() -> None:
    train = {"kind": "release_train", "at": AT, "base": MAIN, "slot": 1, "release": _rel(sha="r1")}
    plan = plan_queue(_abc(train, config=TRAIN, slots={"r1": RERUN}))
    assert _kinds(plan) == ["queue-rerun"]
    assert (_one(plan, "queue-rerun").sha, _one(plan, "queue-rerun").runs) == ("r1", (7,))


# ------------------------------------------------------------------ an approval not read

UNREAD = Unlabelled("the approved-fr label: not counted: HTTP 502", kept=True,
                    unread=Unread("HTTP 502"))  # fmt: skip


HELD = Held("old", "its change fragment cannot be read: remove x.yaml from the fr branch")
"""A recorded approval whose diff or change fragment could not be read (review p1-r11)."""


def _unread(snap: QueueSnapshot, *keys: str, verdict: Any = UNREAD) -> QueueSnapshot:
    return replace(snap, approvals={**snap.approvals, **dict.fromkeys(keys, verdict)})


@pytest.mark.parametrize(
    ("events", "slots", "members", "base"),
    [
        ((_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1")),
         {"s1": GREEN, "s2": PENDING}, ("a", "b"), MAIN),
        ((_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1")),
         _green("s1", "s2"), ("a", "b"), MAIN),
        ((_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1")),
         {"s1": GREEN, "s2": FAIL}, ("a", "b"), MAIN),
        ((_built(1, "s1", "a"),), _green("s1"), ("a",), MAIN),
        ((_built(1, "s1", "a"),), _green("s1"), ("a",), "moved"),
        ((), {}, ("a", "b"), MAIN),
    ],
    ids=["testing", "green", "red", "alone", "main-moved", "not-built"],
)  # fmt: skip
@pytest.mark.parametrize("which", [0, -1], ids=["first", "last"])
@pytest.mark.parametrize("verdict", [UNREAD, HELD], ids=["label", "held"])
def test_a_train_stays_as_it_is_while_a_members_approval_is_unread(
    events: tuple[Any, ...], slots: Any, members: tuple[str, ...], base: str, which: int,
    verdict: Any,
) -> None:  # fmt: skip
    """It lands nothing, builds nothing and does not end; once read, it goes on. Why it waits,
    and what lets it go on, is said once."""
    snap = _abc(_open(*members), *events, slots=slots, base=base)
    unread = _unread(snap, members[which], verdict=verdict)
    plan = plan_queue(unread)
    (warn,) = plan.actions
    assert warn.kind == "queue-warn" and warn.key and plan.train_waits
    reason = "HTTP 502" if verdict is UNREAD else "remove x.yaml from the fr branch"
    assert reason in warn.detail
    assert f"take the approved-fr label off {members[which]}" in warn.detail
    assert plan_queue(replace(unread, warned=frozenset({warn.key}))).actions == ()
    assert plan.entries[: len(members)] == members
    if events:
        assert states(unread)[members[which]].startswith("in train")
    waits = slots == {"s1": GREEN, "s2": PENDING}  # its CI still runs: nothing to do either way
    assert (plan_queue(snap).actions == ()) is waits


LASTING = "the forge's push log no longer goes back to 2026-01-01"


@pytest.mark.parametrize(
    ("verdict", "again"),
    [
        (HELD, True),
        (Held("old", LASTING, lasting=True), False),
        (UNREAD, True),
        (Unlabelled("not counted", kept=True, unread=Unread(LASTING, lasting=True)), False),
    ],
    ids=["held", "held-for-good", "label", "label-for-good"],
)
def test_a_train_that_waits_stall_hours_for_an_unread_approval_is_a_need_every_pass(
    verdict: Any, again: bool
) -> None:
    """Review p1-r15: said once at first, then a Need naming the PR, the cause and the way out;
    a cause no later read can change is never said to be read again. Review p1-r19: one that a
    later read may clear is a Need by the time the driver saw it first, never by the train's."""
    events = (_built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    snap = _unread(_abc(_open("a", "b"), *events, slots=_green("s1", "s2")), "b", verdict=verdict)
    cause = verdict.why if isinstance(verdict, Held) else verdict.unread.why
    (warn,) = plan_queue(snap).actions  # the train's last build is 2 h old
    assert warn.kind == "queue-warn" and cause in warn.detail
    assert ("reads it again" in warn.detail) is again
    for hours in (4, 24 * 30):
        late = replace(snap, now=NOW + timedelta(hours=hours), warned=frozenset({warn.key}))
        if again:
            late = _unread(late, "b", verdict=dated(verdict, NOW))
        (need,) = plan_queue(late).actions
        assert (need.kind, need.batch, need.entries) == ("queue-need", "b", ("b",))
        assert cause in need.detail and "take the approved-fr label off b" in need.detail
        assert "reads it again" not in need.detail
        recent = late.now - timedelta(hours=1)
        young = (
            _unread(late, "b", verdict=dated(verdict, recent)) if again
            else replace(late, head_changed={"b": recent})
        )  # fmt: skip
        assert plan_queue(young).actions == ()  # it may have waited for an hour only
        if again:
            assert plan_queue(_unread(late, "b", verdict=verdict)).actions == ()
    freed = replace(late, approvals={**late.approvals, "b": Unlabelled("no label")})
    assert "queue-land" in _kinds(plan_queue(freed))


def test_a_build_refused_for_stall_hours_is_a_need_while_a_build_is_planned() -> None:
    """Lens l-errors-r4: only the terminal said so, and the way out may be the operator's."""
    from fr.triage.wave_queue import RefusedBuild

    refused = RefusedBuild("PR #7: the log is cut; a final tag set by hand", NOW)
    snap = replace(_abc(), refused_build=refused)
    early, late = (replace(snap, now=NOW + timedelta(hours=h)) for h in (3, 4))
    assert "queue-need" not in _kinds(plan_queue(early))
    need, build = _one(plan_queue(late), "queue-need"), _one(plan_queue(late), "queue-build")
    assert f"has gone through for 4 h: {refused.why}" in need.detail
    assert "take the approved-fr label off" in need.detail and need.entries == build.entries
    asked = _abc(
        _open("a"), _end(), {"kind": "release_retry", "at": AT, "version": "9.6.0", "by": "op"}
    )
    asked = replace(asked, now=late.now, refused_build=refused,
                    config=QueueConfig(release="train"))  # fmt: skip
    need = _one(plan_queue(asked), "queue-need")
    assert "drop the asked release 9.6.0 with `fr triage queue release" in need.detail
    assert "--cancel --yes`" in need.detail
    tested = _abc(_open("a"), _built(1, "s1", "a"), slots={"s1": PENDING})
    assert plan_queue(replace(tested, now=late.now, refused_build=refused)).actions == ()


def test_what_only_a_page_did_not_read_is_no_need() -> None:
    """The page's own gap says nothing of the driver, which reads the approval itself."""
    snap = _abc(_open("a"), _built(1, "s1", "a"), slots=_green("s1"))
    late = replace(_unread(snap, "a", verdict=UNREAD_HERE), now=NOW + timedelta(days=30))
    assert _kinds(plan_queue(late)) == ["queue-warn"]


def test_a_pr_not_in_a_train_does_not_join_one_while_its_approval_is_unread() -> None:
    snap = _unread(_abc(), "a")
    plan = plan_queue(snap)
    assert _one(plan, "queue-build").entries == ("b", "c")
    assert plan.unread and not plan.train_waits
    said = "waiting: whether its approved-fr label counts was not read"
    assert states(snap)["a"].startswith(said)


def test_a_train_goes_on_without_a_member_whose_label_was_read_and_does_not_count() -> None:
    snap = _abc(_open("a"), _built(1, "s1", "a"), slots=_green("s1"))
    gone = replace(snap, approvals={**snap.approvals, "a": Unlabelled("by sam", kept=True)})
    assert "queue-train-end" in _kinds(plan_queue(gone))
    assert "queue-land" not in _kinds(plan_queue(gone))


@pytest.mark.parametrize("verdict", [UNREAD, HELD], ids=["label", "held"])
def test_an_operator_entry_in_a_train_holds_it_while_its_approval_is_unread(verdict: Any) -> None:
    """The driver admits no unread entry, so it is known by its approval alone."""
    key = "operator#7"
    built = _built(1, "s1", "x", head="h7") | {"entry": {"pr": 7, "kind": "operator"}}
    opened = _open() | {"members": [{"pr": 7, "kind": "operator"}]}
    snap = replace(_abc(opened, built, slots=_green("s1")), pending_operator={key: NOW})
    plan = plan_queue(_unread(snap, key, verdict=verdict))
    assert _kinds(plan) == ["queue-warn"] and plan.entries[0] == key
    assert states(_unread(snap, key, verdict=verdict))[key].startswith("in train")
    alone = states(_unread(replace(snap, records=()), key, verdict=verdict))[key]
    assert alone.startswith("waiting: ")
