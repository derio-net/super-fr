"""A red hand-back waits for the run's deliver, said once (spec 2026-11-30-batch-driver-truth
R5): `red_actions` over real `Delivered` values and `drive_pass` over a real cursor."""

from __future__ import annotations

import pytest
from fr.triage.batch_drive import drive_pass
from fr.triage.handback_plan import red_actions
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
    done = CursorPosition(run="r", step="deliver", kind="deliver-done")
    ready = drive_pass(_snap([b], stages, live=live, cursors={"b1": (head, done, "read")}))
    assert [a for a in ready.actions if a.red]
