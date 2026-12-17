"""A red hand-back waits for the run's deliver, said once (spec 2026-11-30-batch-driver-truth
R5): `red_actions` over real `Delivered` values and `drive_pass` over a real cursor."""

from __future__ import annotations

import pytest
from fr.triage.batch_drive import drive_pass
from fr.triage.ci_rerun import RerunVerdict
from fr.triage.handback_plan import red_actions, run_owns_red
from fr.triage.model import CursorPosition
from fr.triage.readiness import Delivered

from tests.unit.test_triage_batch_drive import _dispatched, _live, _snap

PR = _live(7, "a" * 40, checks="failing", failing=("lint",))


def test_delivered_and_no_cursor_hand_back_red() -> None:
    for d in (Delivered("delivered"), Delivered("no-cursor", "no run cursor names b")):
        (a,) = red_actions("b1", PR, d, frozenset())
        assert a.kind == "warn" and a.red and a.checks == ("lint",) and a.pr == 7
        assert a.detail == f"PR #7 CI failing at {PR.head[:12]}: lint"


def test_at_step_waits_for_its_own_loop() -> None:
    (a,) = red_actions("b1", PR, Delivered("at-step", "run R is at implement"), frozenset())
    assert a.kind == "warn" and not a.red
    assert a.detail.endswith("run R is at implement: its own loop owns it")
    assert a.head == f"red-wait\0b1\0{PR.head}\0at-step"


def test_at_step_with_its_session_absent_is_handed_back() -> None:
    """l-errors-r1: no session, no loop to own the red head: the old red hand-back."""
    d = Delivered("at-step", "run R is at implement")
    (a,) = red_actions("b1", PR, d, frozenset(), "absent")
    assert a.red and a.head == PR.head
    for status in ("idle", "working", "blocked", "done", "unknown", None):
        (w,) = red_actions("b1", PR, d, frozenset(), status)
        assert not w.red and w.detail.endswith("its own loop owns it")


@pytest.mark.parametrize("state", ["unread", "stale-head", "no-clone"])
def test_an_unreadable_cursor_waits_for_the_read(state: str) -> None:
    (a,) = red_actions("b1", PR, Delivered(state, "why"), frozenset())  # type: ignore[arg-type]
    assert not a.red and a.detail.endswith("why: the hand-back waits")
    assert a.head == f"red-wait\0b1\0{PR.head}\0{state}"


def test_a_waiting_warn_is_said_once() -> None:
    d = Delivered("at-step", "run R is at implement")
    (a,) = red_actions("b1", PR, d, frozenset())
    assert red_actions("b1", PR, d, frozenset({a.head})) == []
    # another state at the same head is a new thing to say
    assert red_actions("b1", PR, Delivered("unread", "x"), frozenset({a.head}))


def test_drive_pass_plans_no_red_action_while_the_run_is_at_a_step() -> None:
    b = _dispatched("b1", 1)
    stages = {"b1": "pr-open"}
    head = "h1"
    live = {"b1": _live(1001, head, checks="failing", failing=("lint",))}
    at_step = CursorPosition(run="r", step="implement", kind="none")
    waiting = drive_pass(_snap([b], stages, live=live, cursors={"b1": (head, at_step, "read")}))
    assert not [a for a in waiting.actions if a.red]
    assert any("its own loop owns it" in a.detail for a in waiting.actions)
    done = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)
    ready = drive_pass(_snap([b], stages, live=live, cursors={"b1": (head, done, "read")}))
    assert [a for a in ready.actions if a.red]


def test_a_red_pr_whose_cursor_was_read_at_another_head_stays_a_need() -> None:
    """l-tests-r3, the stale-head case: the facts' cursor is always read at the facts' head,
    so the board meets it only through the driver's plan: its warn is no run-owned one."""
    live = {"b1": _live(1001, "h2", checks="failing", failing=("lint",))}
    at_step = CursorPosition(run="r", step="implement", kind="none")
    plan = drive_pass(
        _snap([_dispatched("b1", 1)], {"b1": "pr-open"}, live=live,
              cursors={"b1": ("h1", at_step, "read")})
    )  # fmt: skip
    (warn,) = [a for a in plan.actions if a.kind == "warn" and a.batch == "b1"]
    assert "the run cursor was read at h1" in warn.detail and not run_owns_red(warn.head)


# --- a cancelled-only gate is re-run once before the hand-back (R12, R13) -----------------


def _with(verdict: RerunVerdict | None) -> object:
    from dataclasses import replace

    return replace(PR, rerun=verdict)


def test_a_rerun_verdict_plans_ci_rerun_instead_of_a_hand_back() -> None:
    pr = _with(RerunVerdict("rerun", (7,)))
    (a,) = red_actions("b1", pr, Delivered("delivered"), frozenset())  # type: ignore[arg-type]
    assert (a.kind, a.runs, a.pr, a.head, a.red) == ("ci-rerun", (7,), 7, PR.head, False)


def test_a_wait_verdict_warns_once_and_hands_nothing_back() -> None:
    pr = _with(RerunVerdict("wait"))
    (a,) = red_actions("b1", pr, Delivered("delivered"), frozenset())  # type: ignore[arg-type]
    assert a.kind == "warn" and not a.red and "waiting" in a.detail
    assert red_actions("b1", pr, Delivered("delivered"), frozenset({a.head})) == []  # type: ignore[arg-type]


@pytest.mark.parametrize("verdict", [None, RerunVerdict("red")])
def test_a_red_or_missing_verdict_hands_back_as_today(verdict: RerunVerdict | None) -> None:
    (a,) = red_actions("b1", _with(verdict), Delivered("delivered"), frozenset())  # type: ignore[arg-type]
    assert a.kind == "warn" and a.red


def test_drive_pass_counts_a_ci_rerun_as_pending_work() -> None:
    live = {"b1": _live(1001, "h1", checks="failing", failing=("ci-ok",),
                        rerun=RerunVerdict("rerun", (9,)))}  # fmt: skip
    done = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)
    plan = drive_pass(
        _snap([_dispatched("b1", 1)], {"b1": "pr-open"}, live=live,
              cursors={"b1": ("h1", done, "read")})
    )  # fmt: skip
    assert [a.runs for a in plan.actions if a.kind == "ci-rerun"] == [(9,)]
    assert not [a for a in plan.actions if a.red]
    assert plan.summary.pending >= 1
    assert not plan.summary.done and not plan.summary.stalled  # p3-r5
