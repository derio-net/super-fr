"""A batch PR whose own head is red or conflicting is handed back to its session, and becomes
a Need once a grace period passes with the head unchanged (spec 2026-12-09-gates-and-queue
R32, review p5-r4): a conflict waits the same time a red head does, never unbounded."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fr.triage.handback_rules import OWN_HEAD_GRACE, own_head_overdue
from fr.triage.model import ConflictEvent, RedHandbackEvent
from fr.triage.views import needs_you

from tests.unit.triage_board_fixtures import busy

NOW = datetime(2026, 10, 2, 12, 0, tzinfo=UTC)  # the busy board's clock
HEAD = "sha-12"


def _red(minutes_old: int, head: str = HEAD) -> RedHandbackEvent:
    return RedHandbackEvent(kind="red_handback", at=NOW - timedelta(minutes=minutes_old), pr=12,
                            head=head, checks=["ci-ok"], delivered="session")  # fmt: skip


def _conflict(minutes_old: int, head: str = HEAD, delivered: str = "session") -> ConflictEvent:
    return ConflictEvent(kind="conflict", at=NOW - timedelta(minutes=minutes_old), head=head,
                         paths=["a.py"], delivered=delivered)  # type: ignore[arg-type]  # fmt: skip


def test_the_grace_is_thirty_minutes() -> None:
    assert OWN_HEAD_GRACE == timedelta(minutes=30)


@pytest.mark.parametrize("make", [_red, _conflict])
def test_a_hand_back_at_the_live_head_is_overdue_after_the_grace(make: Any) -> None:
    assert own_head_overdue([make(31)], HEAD, NOW) is not None
    assert own_head_overdue([make(5)], HEAD, NOW) is None
    assert own_head_overdue([make(31, head="other")], HEAD, NOW) is None  # the head moved


def test_the_first_hand_back_at_the_head_starts_the_clock() -> None:
    """A second hand-back at the same head does not restart the grace."""
    got = own_head_overdue([_conflict(40), _conflict(2)], HEAD, NOW)
    assert got is not None and got.at == NOW - timedelta(minutes=40)


def test_a_held_conflict_is_left_to_its_own_need() -> None:
    assert own_head_overdue([_conflict(40, delivered="held")], HEAD, NOW) is None


def _board(event: Any) -> Any:
    facts, jd = busy()
    red = next(b for b in jd.batches if b.id == "c-red")
    owing = red.model_copy(update={"events": [*red.events, event]})
    return facts, jd.model_copy(
        update={"batches": [owing if b.id == "c-red" else b for b in jd.batches]}
    )


@pytest.mark.parametrize(("event", "kind"), [(_red(31), "red-pr"),
                                             (_conflict(31), "merge-conflict")])  # fmt: skip
def test_an_overdue_own_head_is_a_need(event: Any, kind: str) -> None:
    facts, jd = _board(event)
    got = [n for n in needs_you(facts, jd) if n.ref == "c-red" and n.kind == kind]
    assert len(got) == 1, got
    assert HEAD[:12] in got[0].text and "30 minutes" in got[0].text


@pytest.mark.parametrize("event", [_red(5), _conflict(5)])
def test_within_the_grace_the_session_has_it(event: Any) -> None:
    facts, jd = _board(event)
    kinds = {n.kind for n in needs_you(facts, jd) if n.ref == "c-red"}
    assert not kinds & {"red-pr", "merge-conflict"}
