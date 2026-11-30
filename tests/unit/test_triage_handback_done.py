"""`done` takes a hand-back message, and the board reads it as the session's move
(spec 2026-11-30-batch-driver-truth R3, R4). The driver paths (probe, merge, archive and red
hand-backs with a runner reporting `done`) are in test_triage_batch_drive_cmd.py."""

from __future__ import annotations

from typing import get_args

import pytest
from fr.triage.handback_rules import TAKES_MESSAGE, red_decision, takes_message
from fr.triage.readiness import _whose_move

from tests.unit.test_triage_readiness import _batch, _qs

SESSION_STATUSES = ("working", "blocked", "idle", "done", "unknown", "absent")


def test_takes_message_is_idle_and_done_only() -> None:
    from fr_dispatch.protocols import SessionStatus

    assert set(get_args(SessionStatus)) == set(SESSION_STATUSES)
    assert {s for s in SESSION_STATUSES if takes_message(s)} == {"idle", "done"}
    assert TAKES_MESSAGE == {"idle", "done"} and not takes_message(None)


@pytest.mark.parametrize(
    ("status", "want"),
    [("idle", "handback"), ("done", "handback"), ("absent", "needs_you"),
     ("working", "wait"), ("unknown", "wait")],
)  # fmt: skip
def test_red_decision_hands_back_to_a_session_that_takes_a_message(status: str, want: str) -> None:
    assert red_decision([], 101, "sha", ["lint"], status) == want


def test_the_board_reads_done_like_idle_and_absent_as_the_operators() -> None:
    batch = _batch()
    idle = _whose_move("session", batch, _qs(batch, sessions={batch.id: "idle"}))
    done = _whose_move("session", batch, _qs(batch, sessions={batch.id: "done"}))
    absent = _whose_move("session", batch, _qs(batch, sessions={batch.id: "absent"}))
    assert done == idle and done.startswith("the session, idle")
    assert absent == "the operator (the session is absent)"
