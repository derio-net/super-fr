"""A move's dispatch continues the batch's dispatch; it is no new one (review p3-r6).

`--recover --to herdr-core` records a moving success and then a dispatch on the new runner
(`replace_runner.moved`, R11). That dispatch names the runner and handle every later read
uses (`last_dispatch`), but the batch's work did not start again: its hand-back budget, a
held conflict, which PRs are its own, its idle age and the board's running mark all carry
over, as they do across an in-place replacement.
"""

from datetime import UTC, datetime, timedelta

from fr.triage.batch import dispatch_start, last_dispatch, of_dispatch
from fr.triage.handback_rules import (
    HANDBACKS_PER_DISPATCH,
    handbacks_since,
    held_conflict,
    spends_handback,
)
from fr.triage.model import ConflictEvent, DispatchEvent, Launch, ReplacementEvent
from fr.triage.replace_runner import continues_move, moved

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def _dispatch(at, runner="herdr", handle="p1"):
    return DispatchEvent(
        kind="dispatch", at=at, runner=runner, handle=handle, branch="feat/b", reserved_version=None
    )


def _conflict(at, delivered="session"):
    return ConflictEvent(
        kind="conflict", at=at, head=f"h{at.minute}", paths=["a.py"], delivered=delivered
    )


def _move(at, original):
    audit = ReplacementEvent(
        kind="replacement",
        at=at,
        attempt="a1",
        result="success",
        reason="server gone",
        old=Launch(runner="herdr", harness="claude", model="m"),
        new=Launch(runner="herdr-core", harness="claude", model="m"),
        handle="p1",
        pane="p1",
        name="n",
        branch="feat/b",
        recover=True,
        target_pane="t7",
        session="s-1",
    )
    return moved(audit, handle="t7", at=at, original=original)


class _Batch:
    id = "b"

    def __init__(self, events):
        self.events = events


def _moved_events(*between):
    first = _dispatch(T0)
    return [first, *between, *_move(T0 + timedelta(hours=2), first)]


def test_the_moves_dispatch_is_a_continuation_and_last_dispatch_still_names_it():
    events = _moved_events()
    assert continues_move(events, len(events) - 1)
    assert not continues_move(events, 0)
    batch = _Batch(events)
    assert last_dispatch(batch).runner == "herdr-core"  # runner and handle
    assert dispatch_start(batch) == events[0]


def test_the_hand_back_budget_carries_over_a_move():
    events = _moved_events(*(_conflict(T0 + timedelta(minutes=m)) for m in (1, 2)))
    assert handbacks_since(events, spends_handback) == HANDBACKS_PER_DISPATCH


def test_a_held_conflict_stays_held_across_a_move():
    held = _conflict(T0 + timedelta(minutes=5), delivered="held")
    assert held_conflict(_Batch(_moved_events(held))) == held


def test_a_real_redispatch_still_resets_both():
    held = _conflict(T0 + timedelta(minutes=5), delivered="held")
    events = [_dispatch(T0), held, _dispatch(T0 + timedelta(hours=1), handle="p2")]
    assert held_conflict(_Batch(events)) is None
    assert handbacks_since(events, spends_handback) == 0
    assert dispatch_start(_Batch(events)) == events[-1]


def test_a_pr_opened_before_the_move_is_still_the_batchs():
    from fr.triage.model import PullRequest

    batch = _Batch(_moved_events())
    pr = PullRequest.model_validate(
        {
            "repo": "o/r",
            "number": 4,
            "title": "t",
            "state": "OPEN",
            "is_draft": False,
            "url": "https://example.com/o/r/pull/4",
            "head_ref": "feat/b",
            "created_at": (T0 + timedelta(hours=1)).isoformat(),
        }
    )
    assert not of_dispatch(pr, last_dispatch(batch))  # the move's own time would drop it
    assert of_dispatch(pr, dispatch_start(batch))


def test_a_moves_dispatch_keeps_the_idle_age_of_the_batch():
    from fr.triage.batch_drive import idle_session

    batch = _Batch(_moved_events())
    now = T0 + timedelta(hours=2, minutes=1)  # one minute after the move
    found = idle_session(
        batch,
        repo="o/r",
        closeout=False,
        status="idle",
        stage="dispatched",
        archives=[],
        now=now,
        threshold=30,
    )
    assert found is not None and found.since == T0


def test_a_moves_dispatch_adds_no_second_running_mark(monkeypatch):
    from fr.triage import replay

    monkeypatch.setattr(replay, "derive_batch_stage", lambda b, f: "dispatched")
    monkeypatch.setattr(replay, "batch_pr", lambda b, f: None)
    monkeypatch.setattr(replay, "batch_end", lambda b, f: None)
    marks = replay._marks(_Batch(_moved_events()), None, T0)
    assert [(m.at, m.column) for m in marks] == [(T0, "running")]
