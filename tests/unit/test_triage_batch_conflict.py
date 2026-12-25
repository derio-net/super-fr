"""Conflict hand-back (spec 2026-10-06-verification-strategies §G; R19-R22).

The `conflict` event and the
judgements schema that carries it, and the pure decision the driver takes on it.
Nothing here reaches a forge, a runner or a clone.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fr.triage.batch_drive import ConflictDecision, conflict_decision
from fr.triage.model import (
    JUDGEMENTS_READS,
    CancelEvent,
    ConflictEvent,
    DispatchEvent,
    Judgements,
)
from pydantic import ValidationError

AT = datetime(2026, 10, 6, 12, 0, tzinfo=UTC)


# ------------------------------------------------------- ConflictEvent, schema 5


CONFLICT = {
    "kind": "conflict",
    "at": "2026-10-06T12:00:00Z",
    "head": "sha-101",
    "paths": ["src/a.py"],
    "delivered": "session",
    "handle": "derio-net/super-fr/run/batch-b1",
}


def _judgements(schema: int, *events: dict[str, Any]) -> dict[str, Any]:
    dispatch = {"kind": "dispatch", "at": "2026-10-06T10:00:00Z", "runner": "fake",
                "handle": "h", "branch": "feat/batch-b1"}  # fmt: skip
    return {
        "schema": schema,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {"super-fr#1": {"tier": 1}},
        "batches": [
            {"id": "b1", "title": "b1", "ids": ["super-fr#1"], "events": [dispatch, *events]}
        ],
    }


def test_the_writer_writes_schema_5_and_the_reader_reads_1_to_5() -> None:
    assert 5 in JUDGEMENTS_READS
    assert Judgements.model_validate({"schema": 5}).schema_ == 5


@pytest.mark.parametrize("delivered", ["session", "fresh", "held"])
def test_a_conflict_event_round_trips_on_schema_5(delivered: str) -> None:
    got = Judgements.model_validate(_judgements(5, {**CONFLICT, "delivered": delivered}))
    event = got.batches[0].events[-1]
    assert isinstance(event, ConflictEvent)
    assert (event.head, event.paths, event.delivered) == ("sha-101", ["src/a.py"], delivered)
    again = Judgements.model_validate(got.model_dump(mode="json", by_alias=True))
    assert again == got


@pytest.mark.parametrize("schema", [2, 3, 4])
def test_a_conflict_event_needs_schema_5(schema: int) -> None:
    with pytest.raises(ValidationError, match="`conflict` events need schema 5"):
        Judgements.model_validate(_judgements(schema, CONFLICT))


def test_a_conflict_event_needs_a_refused_path_and_a_known_delivery() -> None:
    with pytest.raises(ValidationError):
        ConflictEvent.model_validate({**CONFLICT, "paths": []})
    with pytest.raises(ValidationError):
        ConflictEvent.model_validate({**CONFLICT, "delivered": "mail"})


# ------------------------------------------------------- conflict_decision (R21, R22)


def _dispatch(at: datetime = AT) -> DispatchEvent:
    return DispatchEvent(kind="dispatch", at=at, runner="fake", handle="h", branch="feat/batch-b1")


def _conflict(head: str, delivered: str, at: datetime) -> ConflictEvent:
    return ConflictEvent(
        kind="conflict", at=at, head=head, paths=["src/a.py"],
        delivered=delivered, handle=None,  # type: ignore[arg-type]
    )  # fmt: skip


def _t(minutes: int) -> datetime:
    return AT + timedelta(minutes=minutes)


def test_a_first_conflict_is_handed_back() -> None:
    got = conflict_decision([_dispatch()], "sha-1", ("src/a.py",), ())
    assert got == ConflictDecision("handback")


@pytest.mark.parametrize("delivered", ["session", "fresh", "held"])
def test_a_head_already_handed_back_or_held_is_skipped(delivered: str) -> None:
    events = [_dispatch(), _conflict("sha-1", delivered, _t(1))]
    assert conflict_decision(events, "sha-1", ("src/a.py",), ()) == ConflictDecision("skip")


def test_a_conflict_sharing_a_path_with_an_earlier_one_this_pass_waits_behind_it() -> None:
    earlier = (("b0", ("README.md",)), ("b2", ("src/a.py", "x.py")), ("b3", ("src/a.py",)))
    got = conflict_decision([_dispatch()], "sha-1", ("src/a.py",), earlier)
    assert got == ConflictDecision("wait-behind", behind="b2")
    unrelated = (("b0", ("README.md",)),)
    assert conflict_decision([_dispatch()], "sha-1", ("src/a.py",), unrelated).kind == "handback"


def test_the_same_head_is_skipped_even_when_it_would_wait_behind() -> None:
    events = [_dispatch(), _conflict("sha-1", "session", _t(1))]
    got = conflict_decision(events, "sha-1", ("src/a.py",), (("b2", ("src/a.py",)),))
    assert got.kind == "skip"


def test_two_hand_backs_since_the_dispatch_hold_the_third() -> None:
    events = [_dispatch(), _conflict("sha-1", "session", _t(1)), _conflict("sha-2", "fresh", _t(2))]
    assert conflict_decision(events, "sha-3", ("src/a.py",), ()) == ConflictDecision("held")


def test_held_events_never_count_toward_the_bound() -> None:
    events = [_dispatch(), _conflict("sha-1", "session", _t(1)), _conflict("sha-2", "held", _t(2))]
    assert conflict_decision(events, "sha-3", ("src/a.py",), ()).kind == "handback"


def test_a_new_dispatch_resets_the_count() -> None:
    events = [
        _dispatch(),
        _conflict("sha-1", "session", _t(1)),
        _conflict("sha-2", "fresh", _t(2)),
        CancelEvent(kind="cancel", at=_t(3)),
        _dispatch(_t(4)),
    ]
    assert conflict_decision(events, "sha-3", ("src/a.py",), ()).kind == "handback"


# ---------------------------------- archive_conflict_decision (merge-truth R12, §E)


def _closeout(at: datetime) -> Any:
    from fr.triage.model import CloseoutEvent

    return CloseoutEvent(kind="closeout", at=at, runner="fake", handle="c", run="r1")


def _archive_conflict(head: str, delivered: str, at: datetime) -> Any:
    from fr.triage.model import ArchiveConflictEvent

    return ArchiveConflictEvent(
        kind="archive_conflict", at=at, head=head, pr=7, delivered=delivered,  # type: ignore[arg-type]
        handle=None,
    )  # fmt: skip


def test_archive_conflict_decision_skips_a_head_already_handed_back() -> None:
    from fr.triage.batch_drive import archive_conflict_decision

    events = [_dispatch(), _closeout(_t(1)), _archive_conflict("sha-1", "session", _t(2))]
    assert archive_conflict_decision(events, "sha-1") == "skip"
    assert archive_conflict_decision(events, "sha-2") == "handback"


def test_archive_conflict_decision_holds_after_two_hand_backs_since_the_closeout() -> None:
    from fr.triage.batch_drive import archive_conflict_decision

    events = [_dispatch(), _closeout(_t(1)),
              _archive_conflict("sha-1", "session", _t(2)),
              _archive_conflict("sha-2", "fresh", _t(3))]  # fmt: skip
    assert archive_conflict_decision(events, "sha-3") == "held"
    held = [*events[:3], _archive_conflict("sha-2", "held", _t(3))]
    assert archive_conflict_decision(held, "sha-3") == "handback"  # held never counts
    # two before an earlier close-out do not count against a later one
    earlier = [_dispatch(), _archive_conflict("sha-1", "session", _t(1)),
               _archive_conflict("sha-2", "fresh", _t(2)), _closeout(_t(3))]  # fmt: skip
    assert archive_conflict_decision(earlier, "sha-3") == "handback"


def test_archive_conflict_decision_ignores_batch_pr_conflict_events() -> None:
    from fr.triage.batch_drive import archive_conflict_decision

    events = [_dispatch(), _closeout(_t(1)),
              _conflict("sha-1", "session", _t(2)), _conflict("sha-2", "fresh", _t(3))]  # fmt: skip
    assert archive_conflict_decision(events, "sha-1") == "handback"


def test_archive_conflict_item_id_names_the_batch_and_the_count() -> None:
    from fr.triage.batch_drive import archive_conflict_item_id

    assert archive_conflict_item_id("derio-net/super-fr", "b1", 2) == (
        "derio-net/super-fr/run/archive-conflict-b1-2"
    )


# ------------------------------------- fresh_sessions (batch-driver-fixes R1, R2)


def _batch_of(*events: Any) -> Any:
    from fr.triage.model import Batch

    return Batch.model_validate(
        {"id": "b1", "title": "b1", "ids": ["super-fr#1"], "events": list(events)}
    )


def _on(runner: str, event: Any) -> Any:
    return event.model_copy(update={"runner": runner})


def test_fresh_sessions_names_each_with_the_runner_it_was_started_on() -> None:
    from fr.triage.handback_rules import fresh_sessions

    batch = _batch_of(
        _on("one", _dispatch()),
        _conflict("sha-1", "session", _t(1)),
        _conflict("sha-2", "fresh", _t(2)),
        CancelEvent(kind="cancel", at=_t(3)),
        _on("two", _dispatch(_t(4))),
        _conflict("sha-3", "fresh", _t(5)),
        _conflict("sha-4", "held", _t(6)),
        _on("three", _closeout(_t(7))),
        _archive_conflict("sha-5", "fresh", _t(8)),
        _archive_conflict("sha-6", "session", _t(9)),
        _on("hand", _closeout(_t(10))),
        _archive_conflict("sha-7", "fresh", _t(11)),
    )
    # numbered over the whole batch, never again from 1 after a new dispatch or close-out
    assert fresh_sessions("o/r", batch) == (
        ("o/r/run/conflict-b1-1", "one"),
        ("o/r/run/conflict-b1-2", "two"),
        ("o/r/run/archive-conflict-b1-1", "three"),
        ("o/r/run/archive-conflict-b1-2", None),  # a close-out by hand names no runner
    )


def test_fresh_sessions_of_a_batch_handed_back_to_its_own_session_are_none() -> None:
    from fr.triage.handback_rules import fresh_sessions

    batch = _batch_of(_dispatch(), _conflict("sha-1", "session", _t(1)))
    assert fresh_sessions("o/r", batch) == ()
