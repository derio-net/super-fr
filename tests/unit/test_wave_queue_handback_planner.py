"""The planner's hand-back onto the stack target, the re-issue and the carry hold (spec
2026-11-24-wave-queue-gaps R1, R2, R4, R5, R6; §A).

Pure: each test builds a `QueueSnapshot` by hand, with the `leads` and `carries` git would
have answered, and reads the plan.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from fr.triage.model import Batch
from fr.triage.wave_queue import BuildConflict, OtherEntry, QueueConfig, QueueSnapshot, plan_queue

from tests.unit.test_wave_queue_planner import (
    AT,
    MAIN,
    _abc,
    _built,
    _eject,
    _kinds,
    _live,
    _one,
)

PUSH_SQUASH = {"config": QueueConfig(land="push"), "method": "squash"}


def _with_conflict(snap: QueueSnapshot, bid: str, **event: Any) -> QueueSnapshot:
    doc = {"kind": "conflict", "at": AT, "head": f"head-{bid}", "paths": ["x.py"],
           "delivered": "session", "handle": "h", **event}  # fmt: skip
    extra = Batch.model_validate({"id": "z", "title": "z", "ids": ["super-fr#9"],
                                  "events": [doc]}).events[0]  # fmt: skip
    batches = tuple(b.model_copy(update={"events": [*b.events, extra]}) if b.id == bid else b
                    for b in snap.batches)  # fmt: skip
    return replace(snap, batches=batches)


# ------------------------------------------------------------- (a) the eject's target (R1)


def test_a_conflict_ejection_names_the_last_standing_combination_and_its_slot() -> None:
    plan = plan_queue(
        _abc(
            _built(1, "s1", "a"), conflicts={"b": BuildConflict("head-b", ("x.py",))}, **PUSH_SQUASH
        )
    )
    eject = _one(plan, "queue-eject")
    assert (eject.base, eject.slots) == ("s1", (1,))


def test_a_conflict_ejection_with_nothing_standing_names_the_base() -> None:
    plan = plan_queue(_abc(conflicts={"a": BuildConflict("head-a", ("x.py",))}, **PUSH_SQUASH))
    eject = _one(plan, "queue-eject")
    assert (eject.base, eject.slots) == (MAIN, ())


# ------------------------------------------------------------- (b) the re-issue (R2)


def _ejected_b(**kw: Any) -> QueueSnapshot:
    events = (_built(1, "s1", "a"), _eject("b", "conflict", head="head-b"))
    return _with_conflict(_abc(*events, **kw), "b", onto="s0")


def test_an_ejected_entry_whose_onto_no_longer_leads_is_reissued_once_on_the_new_target() -> None:
    plan = plan_queue(_ejected_b(leads={"b": False}, **PUSH_SQUASH))
    reissue = _one(plan, "queue-reissue")
    assert reissue.entries == ("b",) and reissue.batch == "b" and reissue.head == "head-b"
    assert (reissue.base, reissue.slots) == ("s1", (1,))
    assert reissue.paths == ("x.py",)
    assert "b" not in plan.entries


def test_an_ejected_entry_whose_onto_still_leads_is_not_reissued() -> None:
    plan = plan_queue(_ejected_b(leads={"b": True}, **PUSH_SQUASH))
    assert "queue-reissue" not in _kinds(plan)


def test_an_unreadable_lead_holds_the_entry_with_a_warning() -> None:
    plan = plan_queue(_ejected_b(leads={"b": None}, **PUSH_SQUASH))
    assert "queue-reissue" not in _kinds(plan)
    warn = _one(plan, "queue-warn")
    assert "b" in warn.detail and warn.key


# ------------------------------------------------------------- (c) the carry hold (R4)


def test_a_carrying_entry_is_not_built_and_yields_one_carry_action() -> None:
    plan = plan_queue(_abc(_built(1, "s1", "a"), carries={"b": ("dead" * 10,)}, **PUSH_SQUASH))
    assert "b" not in plan.entries
    assert "queue-build" not in _kinds(plan)  # gates-and-queue R35b: c joins the next train
    carry = _one(plan, "queue-carry")
    assert carry.entries == ("b",) and carry.batch == "b" and carry.head == "head-b"
    assert carry.carried == ("dead" * 10,)
    assert carry.base == "s1" and carry.slots == (1,)


def test_a_carrying_head_already_briefed_is_held_without_a_second_brief() -> None:
    snap = _with_conflict(_abc(carries={"b": ("dead" * 10,)}, **PUSH_SQUASH), "b",
                          onto="s1", reissue=True)  # fmt: skip
    plan = plan_queue(snap)
    assert "b" not in plan.entries and "queue-carry" not in _kinds(plan)


def test_an_empty_carry_builds_as_today() -> None:
    plan = plan_queue(_abc(carries={"a": (), "b": ()}, **PUSH_SQUASH))
    assert _one(plan, "queue-build").entries == ("a", "b")


# ------------------------------------------------------------- (d) unreadable (R5)


@pytest.mark.parametrize("field", ["carries", "leads"])
def test_an_unreadable_carry_or_lead_drops_the_entry_with_a_warning(field: str) -> None:
    plan = plan_queue(_abc(**{field: {"a": None}}, **PUSH_SQUASH))
    assert "a" not in plan.entries
    assert _one(plan, "queue-build").entries == ("b", "c")
    warn = _one(plan, "queue-warn")
    assert "a" in warn.detail and "held" in warn.detail


def test_an_unreadable_lineage_already_warned_is_held_silently() -> None:
    first = plan_queue(_abc(carries={"a": None}, **PUSH_SQUASH))
    key = _one(first, "queue-warn").key
    again = plan_queue(_abc(carries={"a": None}, warned=frozenset({key}), **PUSH_SQUASH))
    assert "a" not in again.entries and "queue-warn" not in _kinds(again)


# ------------------------------------------------------------- (e) main mode


@pytest.mark.parametrize(
    "mode",
    [{"config": QueueConfig(land="merge"), "method": "squash"},
     {"config": QueueConfig(land="push"), "method": "rebase"}],
)  # fmt: skip
def test_under_land_merge_or_rebase_nothing_fires_and_the_eject_names_the_base(
    mode: dict[str, Any],
) -> None:
    plan = plan_queue(
        _abc(
            _built(1, "s1", "a"),
            carries={"c": ("dead" * 10,)},
            conflicts={"b": BuildConflict("head-b", ("x.py",))},
            **mode,
        )
    )
    eject = _one(plan, "queue-eject")
    assert (eject.base, eject.slots) == (MAIN, ())
    assert "queue-carry" not in _kinds(plan) and "queue-warn" not in _kinds(plan)
    reissue = plan_queue(_ejected_b(leads={"b": False}, **mode))
    assert "queue-reissue" not in _kinds(reissue)


# ------------------------------------------------------------- R6: a non-batch entry


def _with_other(snap: QueueSnapshot, **kw: Any) -> QueueSnapshot:
    other = OtherEntry("operator#7", 7, at=snap.now)
    live = {**snap.live, "operator#7": _live(7, "head-hk")}
    return replace(snap, others=(other,), live=live, **kw)


def test_a_carrying_non_batch_entry_is_a_need_naming_the_commit() -> None:
    snap = _with_other(_abc(_built(1, "s1", "a"), **PUSH_SQUASH),
                       carries={"operator#7": ("dead" * 10,)})  # fmt: skip
    plan = plan_queue(snap)
    need = next(a for a in plan.actions if a.kind == "queue-need" and "PR #7" in a.detail)
    assert "s1" in need.detail and "operator#7" not in plan.entries


def test_an_ejected_non_batch_entry_need_names_the_commit_to_merge() -> None:
    events = (_built(1, "s1", "a"),
              {"kind": "queue_eject", "at": AT, "entry": {"pr": 7, "kind": "operator"},
               "reason": "conflict", "head": "head-hk"})  # fmt: skip
    plan = plan_queue(_with_other(_abc(*events, **PUSH_SQUASH)))
    need = next(a for a in plan.actions if a.kind == "queue-need" and "PR #7" in a.detail)
    assert "merge `s1`" in need.detail and "fr-queue/" in need.detail


# ------------------------------------------------------------- review findings of phase 1


def test_a_budget_held_handback_is_not_reissued_when_its_onto_stops_leading() -> None:  # p1-r2
    events = (_built(1, "s1", "a"), _eject("b", "conflict", head="head-b"))
    snap = _with_conflict(_abc(*events, leads={"b": False}, **PUSH_SQUASH), "b", onto="s0",
                          delivered="held", handle=None)  # fmt: skip
    assert "queue-reissue" not in _kinds(plan_queue(snap))


def test_a_carrying_entry_is_not_rebuilt_when_main_moved() -> None:  # p1-r5
    snap = _abc(_built(1, "s1", "a"), carries={"a": ("dead" * 10,)}, base="moved" * 8,
                **PUSH_SQUASH)  # fmt: skip
    plan = plan_queue(snap)
    # gates-and-queue R35b: a, the train, is held, so the next train closes on the new main
    build = _one(plan, "queue-build")
    assert "a" not in build.entries and build.entries == ("b", "c")
    assert build.slots == (1, 2) and build.base == "moved" * 8
    assert "a" not in plan.entries
    assert _one(plan, "queue-carry").batch == "a"


# ------------------------------------------------------------- lens review (tests)


def test_a_foreign_move_of_main_reissues_once_naming_the_rebuilt_target() -> None:  # l-tests-r3
    """R2's other cause: `main` moved outside the queue, so the hand-back's `onto` (slot 1 on
    the old base) no longer leads. The rebuild pass re-briefs nothing while nothing stands on
    the moved base; the next pass, with the rebuilt combinations recorded, re-issues once on
    the last of them."""
    moved = "mv" * 20
    ejected = (_built(1, "s1", "a"), _eject("b", "conflict", head="head-b"))
    rebuilt = (_built(1, "r1", "a", base=moved, parent=moved),
               _built(2, "r2", "c", base=moved, parent="r1"))  # fmt: skip
    passes = [
        _with_conflict(_abc(*ejected, base=moved, leads={"b": False}, **PUSH_SQUASH), "b",
                       onto="s1"),
        _with_conflict(_abc(*ejected, *rebuilt, base=moved, leads={"b": False}, **PUSH_SQUASH),
                       "b", onto="s1"),
    ]  # fmt: skip
    plans = [plan_queue(p) for p in passes]
    assert "queue-rebuild" in _kinds(plans[0])
    reissues = [a for p in plans for a in p.actions if a.kind == "queue-reissue"]
    assert [(a.batch, a.base, a.slots) for a in reissues] == [("b", "r2", (2,))]


# ------------------------------------------------------------- lens review (errors): R5's hold
# escalates after stall_hours


def test_an_unreadable_onto_held_past_stall_hours_is_a_need_naming_the_commit_and_batch() -> None:
    """l-errors-r4: the hand-back's `onto` git cannot read (a dead slot commit a fresh clone
    lacks) holds the entry each pass; after `stall_hours` from the hand-back it is a Need."""
    young = plan_queue(_ejected_b(leads={"b": None}, config=QueueConfig(land="push"),
                                  method="squash"))  # fmt: skip
    assert "queue-warn" in _kinds(young) and "queue-need" not in _kinds(young)
    old = plan_queue(_ejected_b(leads={"b": None}, config=QueueConfig(land="push",
                                stall_hours=1), method="squash"))  # fmt: skip
    need = _one(old, "queue-need")
    assert need.batch == "b" and need.entries == ("b",) and "s0" in need.detail
    assert "queue-warn" not in _kinds(old) and "queue-reissue" not in _kinds(old)


def test_an_unreadable_head_held_past_stall_hours_is_a_need_naming_the_head() -> None:
    from datetime import timedelta

    from tests.unit.test_wave_queue_planner import NOW

    snap = _abc(carries={"a": None}, head_changed={"a": NOW - timedelta(hours=2)},
                config=QueueConfig(land="push", stall_hours=1), method="squash")  # fmt: skip
    plan = plan_queue(snap)
    need = _one(plan, "queue-need")
    assert need.batch == "a" and "head-a" in need.detail and "a" not in plan.entries
    recent = replace(snap, head_changed={"a": NOW - timedelta(minutes=10)})
    assert "queue-need" not in _kinds(plan_queue(recent))


# ---------------------------------- trials ahead of the build (queue-overlap-authority R5-R8)

PUSH_MERGE_1 = {"config": QueueConfig(land="push", depth=1), "method": "merge"}


def _shared(snap: QueueSnapshot, **files: tuple[str, ...]) -> QueueSnapshot:
    live = {k: replace(v, files=files.get(k, v.files)) for k, v in snap.live.items()}
    return replace(snap, live=live)


def _trialled(*events: Any, **kw: Any) -> QueueSnapshot:
    """a built in the one slot (s1, pending), b sharing x.py with it, c sharing nothing."""
    kw = {**PUSH_MERGE_1, **kw}
    return _shared(_abc(_built(1, "s1", "a"), *events, **kw), a=("x.py",), b=("x.py",),
                   c=("z.py",))  # fmt: skip


def _trials(plan: Any) -> list[Any]:
    return [a for a in plan.actions if a.kind == "queue-trial"]


def test_a_waiting_entry_sharing_a_file_ahead_is_trialled_on_the_stack_target() -> None:
    plan = plan_queue(_trialled())
    assert plan.entries == ("a", "c", "b")
    (trial,) = _trials(plan)
    assert (trial.batch, trial.entries, trial.head) == ("b", ("b",), "head-b")
    assert (trial.base, trial.slots) == ("s1", (1,))


def test_no_trial_for_an_entry_in_the_window_nor_one_sharing_nothing() -> None:
    plan = plan_queue(_trialled())
    assert {t.batch for t in _trials(plan)} == {"b"}  # never a (in the window), never c


def test_a_non_batch_entry_is_never_trialled() -> None:
    other = OtherEntry("operator#7", 7, at=_abc().now)
    snap = _trialled()
    live = {**snap.live, "operator#7": _live(7, "head-hk", files=("x.py",))}
    plan = plan_queue(replace(snap, others=(other,), live=live))
    assert "operator#7" in plan.entries
    assert {t.batch for t in _trials(plan)} == {"b"}


@pytest.mark.parametrize(
    "mode",
    [{"config": QueueConfig(land="merge", depth=1), "method": "merge"},
     {"config": QueueConfig(land="push", depth=1), "method": "rebase"}],
)  # fmt: skip
def test_no_trial_under_land_merge_or_rebase(mode: dict[str, Any]) -> None:
    assert _trials(plan_queue(_trialled(**mode))) == []


def test_no_trial_in_a_pass_that_builds_rebuilds_or_lands() -> None:
    from tests.unit.test_wave_queue_planner import _green

    deeper = {"config": QueueConfig(land="push", depth=2), "method": "merge"}
    builds = plan_queue(_shared(_abc(**{**PUSH_MERGE_1, **deeper}), a=("x.py",), b=("x.py",),
                                c=("z.py",)))  # fmt: skip
    assert "queue-build" in _kinds(builds) and _trials(builds) == []
    lands = plan_queue(_trialled(slots=_green("s1")))
    assert "queue-land" in _kinds(lands) and _trials(lands) == []
    rebuilds = plan_queue(_trialled(base="mv" * 20))
    assert "queue-rebuild" in _kinds(rebuilds) and _trials(rebuilds) == []


def test_no_trial_again_while_a_result_holds_for_that_head_and_target() -> None:
    plan = plan_queue(_trialled(trials={("b", "head-b", "s1"): ()}))
    assert _trials(plan) == []
    moved = plan_queue(_trialled(trials={("b", "head-b", "s0"): ()}))  # another target
    assert [t.batch for t in _trials(moved)] == ["b"]


def test_a_trial_is_no_report_kind() -> None:
    from fr.triage.wave_queue import REPORT_KINDS

    assert "queue-trial" not in REPORT_KINDS


# ---------------------------------- using a trial's result (queue-overlap-authority R6, R7)


def _ejects(plan: Any) -> list[Any]:
    return [a for a in plan.actions if a.kind == "queue-eject"]


def test_a_trial_conflict_at_the_same_head_and_target_ejects_the_entry_to_be_handed_back() -> None:
    plan = plan_queue(_trialled(trials={("b", "head-b", "s1"): ("x.py",)}))
    (eject,) = _ejects(plan)
    assert (eject.entries, eject.batch, eject.head) == (("b",), "b", "head-b")
    assert (eject.reason, eject.paths, eject.decision) == ("conflict", ("x.py",), "handback")
    assert (eject.base, eject.slots) == ("s1", (1,))
    assert "x.py" in eject.detail
    assert eject.detail.endswith("(found by a trial merge onto s1 ahead of the build)")
    assert "b" not in plan.entries and _trials(plan) == []


def test_a_clean_trial_changes_nothing() -> None:
    plan = plan_queue(_trialled(trials={("b", "head-b", "s1"): ()}))
    assert _ejects(plan) == [] and plan.entries == ("a", "c", "b")


@pytest.mark.parametrize("key", [("b", "head-b-old", "s1"), ("b", "head-b", "s0")])
def test_a_result_whose_head_or_target_moved_is_ignored_and_trialled_again(
    key: tuple[str, str, str],
) -> None:
    plan = plan_queue(_trialled(trials={key: ("x.py",)}))
    assert _ejects(plan) == []
    assert [(t.batch, t.head, t.base) for t in _trials(plan)] == [("b", "head-b", "s1")]


def test_two_trial_conflicts_on_one_path_are_handed_back_one_per_pass_in_queue_order() -> None:
    both = {("b", "head-b", "s1"): ("x.py",), ("c", "head-c", "s1"): ("x.py",)}
    snap = _shared(_abc(_built(1, "s1", "a"), trials=both, **PUSH_MERGE_1),
                   a=("x.py",), b=("x.py",), c=("x.py",))  # fmt: skip
    first = plan_queue(snap)
    assert [e.batch for e in _ejects(first)] == ["b"] and "c" in first.entries
    later = _shared(_with_conflict(_abc(_built(1, "s1", "a"), _eject("b", "conflict",
                    head="head-b"), trials=both, **PUSH_MERGE_1), "b", onto="s1"),
                    a=("x.py",), b=("x.py",), c=("x.py",))  # fmt: skip
    second = plan_queue(later)
    assert [e.batch for e in _ejects(second)] == ["c"]


def test_a_trial_conflict_sharing_a_path_with_a_build_conflict_of_the_pass_keeps_its_place() -> (
    None
):
    from tests.unit.test_wave_queue_planner import MAIN

    snap = _trialled(conflicts={"a": BuildConflict("head-a", ("x.py",))},
                     trials={("b", "head-b", MAIN): ("x.py",)})  # fmt: skip
    plan = plan_queue(snap)
    assert [e.batch for e in _ejects(plan)] == ["a"]
    assert "b" in plan.entries


def test_an_entry_ejected_by_a_trial_re_enters_once_its_head_moves() -> None:
    from fr.triage.approval import First

    from tests.unit.test_wave_queue_planner import DELIVERED

    snap = _trialled(_eject("b", "conflict", head="head-b"),
                     trials={("b", "head-b", "s1"): ("x.py",)})  # fmt: skip
    assert "b" not in plan_queue(snap).entries
    moved = replace(snap.live["b"], head="head-b2")
    snap = replace(snap, live={**snap.live, "b": moved},
                   approvals={**snap.approvals, "b": First("head-b2")},
                   cursors={**snap.cursors, "b": ("head-b2", DELIVERED, "read")})  # fmt: skip
    plan = plan_queue(snap)
    assert "b" in plan.entries and _ejects(plan) == []


def test_ejecting_a_trialled_entry_leaves_the_window_and_the_target_alone() -> None:
    from tests.unit.test_wave_queue_planner import _green

    bare = plan_queue(_trialled(slots=_green("s1")))
    plan = plan_queue(_trialled(slots=_green("s1"), trials={("b", "head-b", "s1"): ("x.py",)}))
    assert [a for a in plan.actions if a.kind != "queue-eject"] == list(bare.actions)
    assert _one(plan, "queue-eject").base == "s1"


def test_a_trial_handback_is_reissued_when_its_onto_stops_leading() -> None:
    """R6: a trial's hand-back recorded `onto` = the target it merged onto; once that commit
    no longer leads to `main`, it is re-issued on the new target, like a build's."""
    snap = _trialled(_eject("b", "conflict", head="head-b"), leads={"b": False},
                     trials={("b", "head-b", "s1"): ("x.py",)})  # fmt: skip
    snap = _with_conflict(snap, "b", onto="s0")
    plan = plan_queue(snap)
    reissue = _one(plan, "queue-reissue")
    assert (reissue.batch, reissue.base, reissue.slots) == ("b", "s1", (1,))
    assert _ejects(plan) == [] and _trials(plan) == []


# ------------------------------------------------------------- review findings of lens-review


def test_two_trial_conflicts_on_different_paths_are_both_handed_back_in_one_pass() -> None:
    """Review l-tests-r3, R7: only a shared path defers the second; on different paths both
    entries are ejected for their hand-backs in the same pass, in queue order."""
    both = {("b", "head-b", "s1"): ("x.py",), ("c", "head-c", "s1"): ("y.py",)}
    snap = _shared(_abc(_built(1, "s1", "a"), trials=both, **PUSH_MERGE_1),
                   a=("x.py", "y.py"), b=("x.py",), c=("y.py",))  # fmt: skip
    plan = plan_queue(snap)
    assert [(e.batch, e.paths, e.decision) for e in _ejects(plan)] == [
        ("b", ("x.py",), "handback"), ("c", ("y.py",), "handback")]  # fmt: skip
    assert plan.entries == ("a",)


def _spent(snap: QueueSnapshot, bid: str) -> QueueSnapshot:
    """*snap* with *bid*'s hand-back budget spent: two delivered hand-backs since dispatch."""
    for n in (1, 2):
        snap = _with_conflict(snap, bid, head=f"head-{bid}-old{n}")
    return snap


def test_a_trial_conflict_on_a_spent_budget_is_held_as_a_build_conflict_is() -> None:
    """Review l-tests-r5: R6 treats a trial's conflict as a build's, budget included: with
    `HANDBACKS_PER_DISPATCH` spent, both eject the entry with the decision `held` (no third
    hand-back), and nothing else in the pass differs."""
    from fr.triage.handback_rules import HANDBACKS_PER_DISPATCH

    assert HANDBACKS_PER_DISPATCH == 2  # `_spent` spends exactly this many
    trial = plan_queue(_spent(_trialled(trials={("b", "head-b", "s1"): ("x.py",)}), "b"))
    build = plan_queue(_spent(_trialled(conflicts={"b": BuildConflict("head-b", ("x.py",))}),
                              "b"))  # fmt: skip
    (t,), (b,) = _ejects(trial), _ejects(build)
    assert (t.batch, t.reason, t.paths, t.decision) == ("b", "conflict", ("x.py",), "held")
    assert (b.batch, b.reason, b.paths, b.decision) == ("b", "conflict", ("x.py",), "held")
    assert "b" not in trial.entries and "b" not in build.entries
    assert trial.entries == build.entries and _kinds(trial) == _kinds(build)
    assert (t.base, t.slots) == (b.base, b.slots) == ("s1", (1,))
