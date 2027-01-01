"""The planner on a confirmed CI timeout (spec 2026-12-batch-ci-reliability R11-R14, R16-R19):
a slot that timed out is re-run on the same commit twice, then its entry (or its release) is
set aside as an infrastructure hold once the slots ahead are green. No rebuild, no red
ejection, no hand-back, no release retest and no release fault. Pure: each test builds a
snapshot by hand."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Any

from fr.triage.ci_timeout import NOT, TimedOutRun, Timeout
from fr.triage.wave_queue import QueueConfig, QueuePlan, SlotCheck, plan_queue, replay

from tests.unit.test_queue_timeouts_replay import _end, _open, release_timeout, timeout
from tests.unit.test_wave_queue_planner import (
    AT,
    GREEN,
    MAIN,
    NOW,
    PENDING,
    _abc,
    _built,
    _kinds,
    _one,
    _record,
)

TRAIN = QueueConfig(release="train", release_program=("python3", "release_program.py"))
RECENT = (NOW - timedelta(minutes=5)).isoformat()


def _timed_out(attempt: int, run: int = 7, jobs: tuple[str, ...] = ("test (3)",)) -> SlotCheck:
    return SlotCheck("failing", ("ci-ok",),
                     timeout=Timeout("timed-out", (TimedOutRun(run, attempt, jobs),)))  # fmt: skip


def _train(*extra: dict[str, Any], **kw: Any) -> QueuePlan:
    events = (_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))
    return plan_queue(_abc(*events, *extra, **kw))


def test_a_first_timeout_plans_a_recorded_retry_naming_its_cause() -> None:
    plan = _train(slots={"s1": GREEN, "s2": _timed_out(1)})
    assert _kinds(plan) == ["queue-timeout-retry"]
    retry = _one(plan, "queue-timeout-retry")
    assert (retry.sha, retry.runs, retry.entries, retry.head, retry.reason) == (
        "s2", (7,), ("b",), "head-b", "retry")  # fmt: skip
    assert "test (3) exceeded the job time limit" in retry.detail
    assert "retry 1 of 2" in retry.detail


def test_a_second_timeout_plans_the_second_retry() -> None:
    plan = _train(timeout("b", 7, 1, sha="s2"), slots={"s1": GREEN, "s2": _timed_out(2)})
    retry = _one(plan, "queue-timeout-retry")
    assert (retry.reason, retry.timeout.attempts if retry.timeout else ()) == ("retry", ((7, 2),))
    assert "retry 2 of 2" in retry.detail


def test_a_recorded_retry_never_asked_for_is_asked_however_long_ago_it_was_recorded() -> None:
    """p3-r2: the driver stopped between the record and the request, and stayed down past the
    wait: the next pass asks, it never holds on a re-run fr did not ask for."""
    recorded = timeout("b", 7, 1, sha="s2", at=AT)  # two hours before NOW
    plan = _train(recorded, slots={"s1": GREEN, "s2": _timed_out(1)})
    assert [(a.kind, a.reason) for a in plan.actions] == [("queue-timeout-retry", "ask")]


def test_an_asked_retry_the_forge_does_not_show_is_asked_again_then_held() -> None:
    """The wait runs from the first request the forge answered."""
    recorded = timeout("b", 7, 1, sha="s2", at=AT)
    asked = timeout("b", 7, 1, sha="s2", asked=True, at=RECENT)
    plan = _train(recorded, asked, slots={"s1": GREEN, "s2": _timed_out(1)})
    assert [(a.kind, a.reason) for a in plan.actions] == [("queue-timeout-retry", "ask-again")]
    assert "asked again, not shown yet" in plan.actions[0].detail
    late = timeout("b", 7, 1, sha="s2", asked=True, refused="HTTP 403: not allowed", at=AT)
    plan = _train(recorded, late, slots={"s1": GREEN, "s2": _timed_out(1)})
    assert _kinds(plan) == ["queue-land", "queue-timeout-hold", "queue-train-end"]
    hold = _one(plan, "queue-timeout-hold")
    assert (hold.attempts, hold.cause, hold.refused) == (1, "unstarted", "HTTP 403: not allowed")
    assert "did not start" in hold.detail and "HTTP 403: not allowed" in hold.detail


def test_one_retry_of_two_runs_spends_one_retry() -> None:
    """p3-r7: a candidate with two `ci.yml` runs timed out on both is retried once for both,
    and its next timeout is the second retry, not a hold."""
    first = timeout("b", 7, 1, sha="s2", more=(8,))
    asked = timeout("b", 7, 1, sha="s2", more=(8,), asked=True)
    both = SlotCheck("failing", ("ci-ok",), timeout=Timeout("timed-out", (
        TimedOutRun(7, 2, ("test (3)",)), TimedOutRun(8, 2, ("test (3)",)))))  # fmt: skip
    plan = _train(first, asked, slots={"s1": GREEN, "s2": both})
    retry = _one(plan, "queue-timeout-retry")
    assert retry.reason == "retry" and "retry 2 of 2" in retry.detail


def test_a_timeout_of_one_recorded_run_and_one_new_is_a_new_retry() -> None:
    """l-tests-r2: a retry is recorded only when every run of the timeout is: one run known
    and one new is the next retry, never an ask for the one already recorded."""
    known = (timeout("b", 7, 1, sha="s2"), timeout("b", 7, 1, sha="s2", asked=True))
    both = SlotCheck("failing", ("ci-ok",), timeout=Timeout("timed-out", (
        TimedOutRun(7, 1, ("test (3)",)), TimedOutRun(8, 1, ("test (3)",)))))  # fmt: skip
    retry = _one(_train(*known, slots={"s1": GREEN, "s2": both}), "queue-timeout-retry")
    assert retry.reason == "retry" and "retry 2 of 2" in retry.detail


def test_a_hold_after_a_rebuild_counts_the_ci_runs_that_timed_out() -> None:
    """p3-r9: the rebuilt candidate's run is at attempt 1, yet three runs timed out."""
    rebuilt = (timeout("b", 7, 1, sha="s2"),
               _built(2, "s2b", "b", parent="s1", at="2026-11-20T10:30:00Z"),
               timeout("b", 8, 1, sha="s2b", at="2026-11-20T10:30:00Z"))  # fmt: skip
    plan = _train(*rebuilt, slots={"s1": GREEN, "s2b": _timed_out(1, run=9)})
    hold = _one(plan, "queue-timeout-hold")
    assert hold.attempts == 3 and "in 3 attempts" in hold.detail


def test_a_hold_after_two_retries_of_two_runs_counts_three_runs_of_ci() -> None:
    two = SlotCheck("failing", ("ci-ok",), timeout=Timeout("timed-out", (
        TimedOutRun(7, 3, ("test (3)",)), TimedOutRun(8, 3, ("test (3)",)))))  # fmt: skip
    spent = (timeout("b", 7, 1, sha="s2", more=(8,)), timeout("b", 7, 2, sha="s2", more=(8,)))
    hold = _one(_train(*spent, slots={"s1": GREEN, "s2": two}), "queue-timeout-hold")
    assert hold.attempts == 3


def test_the_third_timeout_holds_once_the_slots_ahead_are_green_and_lands_them() -> None:
    spent = (timeout("b", 7, 1, sha="s2"), timeout("b", 7, 2, sha="s2"))
    plan = _train(*spent, slots={"s1": GREEN, "s2": _timed_out(3)}, sessions={"b": "idle"})
    assert _kinds(plan) == ["queue-land", "queue-timeout-hold", "queue-train-end"]
    assert _one(plan, "queue-land").entries == ("a",)
    hold = _one(plan, "queue-timeout-hold")
    assert (hold.entries, hold.sha, hold.head, hold.attempts) == (("b",), "s2", "head-b", 3)
    assert (hold.cause, hold.refused) == ("spent", "")
    end = _one(plan, "queue-train-end")
    assert (end.release_fault, end.checks) == ("", ())
    assert plan.entries == ("c",)  # out at its head; the others go on
    waiting = _train(*spent, slots={"s1": PENDING, "s2": _timed_out(3)})
    assert waiting.actions == ()  # the hold waits for the slots ahead


def test_a_timeout_on_a_slot_with_a_release_neither_retests_nor_blames_it() -> None:
    rel = {"sha": "r2", "kind": "final", "version": "9.6.0"}
    events = (_open("a", "b"), _built(1, "s1", "a"),
              {**_built(2, "s2", "b", parent="s1"), "release": rel},
              timeout("b", 7, 1, sha="r2"), timeout("b", 7, 2, sha="r2"))  # fmt: skip
    plan = plan_queue(_abc(*events, config=TRAIN, slots={"s1": GREEN, "s2": _timed_out(3)}))
    assert _kinds(plan) == ["queue-land", "queue-timeout-hold", "queue-train-end"]
    assert _one(plan, "queue-timeout-hold").sha == "r2"  # the commit CI tested
    assert not any(a.retest_of or a.release_fault for a in plan.actions)


def test_two_slots_timing_out_together_retry_only_the_front_one() -> None:
    plan = _train(slots={"s1": _timed_out(1, run=5), "s2": _timed_out(1)})
    retry = _one(plan, "queue-timeout-retry")
    assert (retry.sha, retry.runs, retry.entries) == ("s1", (5,), ("a",))


def test_a_slot_behind_a_testing_one_is_retried_and_held_only_once_it_is_green() -> None:
    plan = _train(slots={"s1": PENDING, "s2": _timed_out(1)})
    assert _kinds(plan) == ["queue-timeout-retry"]


def test_an_unread_slot_waits_and_is_one_need_after_the_check_wait() -> None:
    def unread(minutes: int) -> SlotCheck:
        since = NOW - timedelta(minutes=minutes)
        return SlotCheck("pending", timeout=Timeout("unread", why="HTTP 502", since=since))

    assert _train(slots={"s1": GREEN, "s2": unread(5)}).actions == ()
    plan = _train(slots={"s1": GREEN, "s2": unread(61)})
    (need,) = plan.actions
    assert need.kind == "queue-need" and "HTTP 502" in need.detail and "s2" in need.detail


def test_a_real_failure_a_mixed_one_and_a_plain_cancellation_plan_what_they_plan_today() -> None:
    red = SlotCheck("failing", ("ci-ok",))
    rerun = SlotCheck("pending", rerun=(7,))
    for today in (red, rerun):
        judged = replace(today, timeout=NOT)
        assert _train(slots={"s1": GREEN, "s2": judged}) == _train(
            slots={"s1": GREEN, "s2": today})  # fmt: skip
    second = (_built(2, "s2b", "b", parent="s1", at="2026-11-20T10:30:00Z"),)
    plan = _train(*second, slots={"s1": GREEN, "s2": red, "s2b": replace(red, timeout=NOT)},
                  sessions={"b": "idle"})  # fmt: skip
    assert _kinds(plan) == ["queue-land", "queue-eject", "queue-train-end"]


def _release(*extra: dict[str, Any], slot: SlotCheck, base: str = MAIN) -> QueuePlan:
    train = {"kind": "release_train", "at": AT, "base": MAIN, "slot": 1,
             "release": {"sha": "r1", "kind": "final", "version": "9.6.0"}}  # fmt: skip
    return plan_queue(_abc(train, *extra, config=TRAIN, base=base, slots={"r1": slot}))


def test_an_unread_release_only_train_waits_and_is_one_need_after_the_check_wait() -> None:
    """l-tests-r3: a release-only train whose timeout evidence cannot be read waits as a PR
    train does, and after `check_wait_minutes` is one Need naming its commit."""

    def unread(minutes: int) -> SlotCheck:
        since = NOW - timedelta(minutes=minutes)
        return SlotCheck("pending", timeout=Timeout("unread", why="HTTP 502", since=since))

    assert _release(slot=unread(5)).actions == ()
    (need,) = _release(slot=unread(61)).actions
    assert need.kind == "queue-need" and "HTTP 502" in need.detail and "r1" in need.detail


def test_a_release_only_train_retries_then_holds_with_no_fault() -> None:
    first = _release(slot=_timed_out(1, run=9))
    retry = _one(first, "queue-timeout-retry")
    assert (retry.sha, retry.entries, retry.version, retry.base) == ("r1", (), "9.6.0", MAIN)
    spent = (release_timeout(9, 1), release_timeout(9, 2))
    plan = _release(*spent, slot=_timed_out(3, run=9))
    assert _kinds(plan) == ["queue-timeout-hold", "queue-train-end"]
    assert _one(plan, "queue-train-end").release_fault == ""
    assert _one(plan, "queue-timeout-hold").attempts == 3


def test_a_release_held_while_its_train_still_stands_plans_only_the_train_end() -> None:
    """p3-r3: the pass that held it did not end the train (landings were paused, or the driver
    stopped): the hold is recorded once, the train's end is all that is left."""
    held = (release_timeout(9, 1), release_timeout(9, 2),
            release_timeout(9, 3, held=True, at="2026-11-20T10:30:00Z"))  # fmt: skip
    for _ in range(3):
        plan = _release(*held, slot=_timed_out(3, run=9))
        assert _kinds(plan) == ["queue-need", "queue-train-end"]


def test_a_held_release_forms_no_release_train_on_the_same_main() -> None:
    held = (release_timeout(9, 3, held=True, at="2026-11-20T10:30:00Z"),
            _end(at="2026-11-20T10:30:00Z"))  # fmt: skip
    stages = dict.fromkeys("abc", "merged")
    plan = plan_queue(_abc(*held, config=TRAIN, stages=stages, live={}))
    assert "queue-release-train" not in _kinds(plan)
    (need,) = [a for a in plan.actions if a.kind == "queue-need"]
    assert "9.6.0" in need.detail and "fr triage queue retry" in need.detail
    assert "new head" not in need.detail and "main moves" in need.detail  # p3-r5
    rep = replay(_record(*held, wave=None))
    assert rep.faults == 0
    moved = plan_queue(_abc(*held, config=TRAIN, stages=stages, live={}, base="m2" * 20))
    assert "queue-release-train" in _kinds(moved)  # a moved main starts a new count
