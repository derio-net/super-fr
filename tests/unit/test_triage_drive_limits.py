"""The wave driver's two limits, as a pure module (spec 2026-12-batch-worker-capacity R2-R5,
R8, R9): what counts against the outstanding limit and the worker limit, with its words, and
the hold line that names them."""

from __future__ import annotations

import json
import os
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.triage import drive_limits
from fr.triage.activity import Seen
from fr.triage.drive_limits import (
    BLOCKED,
    JUST_HANDED,
    JUST_STARTED,
    NOT_READ,
    WAITS,
    WORKING,
    Reading,
    Record,
    active_workers,
    hold,
    load_record,
    outstanding,
    save_record,
)
from fr.triage.model import Batch

from tests.unit.test_triage_batch_drive import _batch, _snap

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
OLD = "2026-12-29T08:00:00Z"  # a dispatch long ago: no 5-minute case
ITEM = "derio-net/super-fr/run/batch-{}"


def _at(minutes_ago: float) -> str:
    return (NOW - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")


def _worker(
    bid: str, n: int, *events: dict[str, Any], at: str = OLD, runner: str = "fake"
) -> Batch:
    dispatch = {"kind": "dispatch", "at": at, "runner": runner, "handle": "h",
                "branch": f"feat/batch-{bid}"}  # fmt: skip
    return _batch(bid, n, events=[dispatch, *events])


def _count(
    batches: list[Batch],
    seen: dict[str, Seen | str],
    *,
    stages: dict[str, str] | None = None,
    landed: dict[str, datetime] | None = None,
    elsewhere: frozenset[str] = frozenset(),
    rehomed: dict[str, datetime] | None = None,
    previous: frozenset[str] = frozenset(),
) -> dict[str, str]:
    sessions = {
        b.id: ((ITEM.format(b.id), str(b.events[0].runner)),)  # type: ignore[union-attr]
        for b in batches
        if b.events
    }
    reading = Reading(
        sessions=sessions,
        seen={ITEM.format(k): v for k, v in seen.items()},
        elsewhere=elsewhere,
        rehomed=rehomed or {},
        previous=previous,
    )
    stages = stages or {b.id: "dispatched" for b in batches}
    return active_workers(batches, stages, landed or {}, reading, NOW)


# ------------------------------------------------------------ what counts (R3, R4)


@pytest.mark.parametrize(
    ("seen", "words"),
    [
        (Seen(status="working"), WORKING),
        (Seen(status="idle", background=True), WORKING),
        (Seen(status="done", background=True), WORKING),
        (Seen(status="blocked", reason="question"), WAITS),
        (Seen(status="blocked", reason="permission"), WAITS),
        (Seen(status="blocked"), BLOCKED),
        (Seen(status="unknown"), "state unknown: the runner cannot tell"),
        ("hc timed out", "state unknown: hc timed out"),
        (Seen(status="idle"), None),
        (Seen(status="done"), None),
        (Seen(status="absent"), None),
    ],
)
@pytest.mark.parametrize("stage", ["dispatched", "pr-open", "merged", "cancelled"])
def test_the_table_row_by_row_in_flight_landed_and_cancelled(
    seen: Seen | str, words: str | None, stage: str
) -> None:
    batch = _worker("a", 1)
    landed = {"a": NOW - timedelta(hours=2)} if stage == "merged" else {}
    if stage == "cancelled":
        batch = _worker("a", 1, {"kind": "cancel", "at": _at(120)})
    got = _count([batch], {"a": seen}, stages={"a": stage}, landed=landed)
    assert got == ({} if words is None else {"a": words})


def test_a_session_the_runner_did_not_answer_for_is_unknown_not_free() -> None:
    got = _count([_worker("a", 1)], {})
    assert got == {"a": f"state unknown: {NOT_READ}"}


def test_a_batch_with_two_sessions_counts_once_with_its_first_state_in_table_order() -> None:
    batch = _worker("a", 1)
    conflict = "derio-net/super-fr/run/conflict-a-1"
    reading = Reading(
        sessions={"a": ((ITEM.format("a"), "fake"), (conflict, "fake"))},
        seen={
            ITEM.format("a"): Seen(status="blocked", reason="question"),
            conflict: Seen(status="working"),
        },  # fmt: skip
    )
    got = active_workers([batch], {"a": "dispatched"}, {}, reading, NOW)
    assert got == {"a": WORKING}


def test_a_runner_this_driver_does_not_carry_counts_in_flight_with_its_own_words() -> None:
    batch = _worker("a", 1, runner="claude-cloud")
    got = _count([batch], {}, elsewhere=frozenset({"claude-cloud"}))
    assert got == {"a": "runs on claude-cloud, which this driver does not read"}


def test_a_runner_this_driver_does_not_carry_counts_no_more_once_landed() -> None:
    batch = _worker("a", 1, runner="claude-cloud")
    got = _count(
        [batch], {}, stages={"a": "merged"}, landed={"a": NOW - timedelta(hours=1)},
        elsewhere=frozenset({"claude-cloud"}),
    )  # fmt: skip
    assert got == {}


# ------------------------------------------------------------ the 5-minute case (R3)


@pytest.mark.parametrize(
    ("event", "words"),
    [
        ({"kind": "conflict", "head": "h1", "paths": ["a.py"], "delivered": "session"},
         JUST_HANDED),
        ({"kind": "conflict", "head": "h1", "paths": ["a.py"], "delivered": "fresh"},
         JUST_HANDED),
        ({"kind": "archive_conflict", "head": "h1", "pr": 7, "delivered": "fresh"},
         JUST_HANDED),
        ({"kind": "red_handback", "pr": 7, "head": "h1", "delivered": "session"}, JUST_HANDED),
        ({"kind": "red_handback", "pr": 7, "head": "h1", "delivered": "none"}, None),
        ({"kind": "conflict", "head": "h1", "paths": ["a.py"], "delivered": "held"}, None),
    ],
)  # fmt: skip
def test_each_hand_back_kind_under_five_minutes_holds_a_slot(
    event: dict[str, Any], words: str | None
) -> None:
    batch = _worker("a", 1, {**event, "at": _at(2)})
    got = _count([batch], {"a": Seen(status="idle")})
    assert got == ({} if words is None else {"a": words})


def test_a_dispatch_or_an_adoption_under_five_minutes_holds_a_slot_while_unlisted() -> None:
    got = _count([_worker("a", 1, at=_at(1))], {"a": Seen(status="absent")})
    assert got == {"a": JUST_STARTED}


def test_a_succeeded_replacement_under_five_minutes_holds_a_slot() -> None:
    launch = {"runner": "fake"}
    replaced = {
        "kind": "replacement", "at": _at(3), "attempt": "r1", "result": "success",
        "reason": "stuck", "old": launch, "new": launch, "handle": "h2", "pane": "p",
        "name": "n", "branch": "feat/batch-a",
    }  # fmt: skip
    failed = {**replaced, "result": "failure"}
    assert _count([_worker("a", 1, replaced)], {"a": Seen(status="idle")}) == {"a": JUST_STARTED}
    assert _count([_worker("a", 1, failed)], {"a": Seen(status="idle")}) == {}


def test_a_rehome_under_five_minutes_holds_a_slot() -> None:
    got = _count(
        [_worker("a", 1)], {"a": Seen(status="idle")}, rehomed={"a": NOW - timedelta(minutes=1)}
    )
    assert got == {"a": JUST_STARTED}


def test_a_later_cancel_ends_the_five_minute_case() -> None:
    batch = _worker("a", 1, {"kind": "cancel", "at": _at(1)}, at=_at(3))
    got = _count([batch], {"a": Seen(status="absent")}, stages={"a": "cancelled"})
    assert got == {}


def test_an_event_ahead_of_the_clock_counts_as_now() -> None:
    ahead = (NOW + timedelta(hours=2)).isoformat().replace("+00:00", "Z")
    got = _count([_worker("a", 1, at=ahead)], {"a": Seen(status="idle")})
    assert got == {"a": JUST_STARTED}


@pytest.mark.parametrize(("minutes", "counts"), [(4.9, True), (5, False), (6, False)])
def test_the_five_minute_boundary(minutes: float, counts: bool) -> None:
    got = _count([_worker("a", 1, at=_at(minutes))], {"a": Seen(status="idle")})
    assert got == ({"a": JUST_STARTED} if counts else {})


# ------------------------------------------------------------ after landing (R5)


@pytest.mark.parametrize(
    ("hours", "seen", "words"),
    [
        (23.9, Seen(status="working"), WORKING),
        (23.9, "hc timed out", "state unknown: hc timed out"),
        (24.1, Seen(status="working"), None),  # not looked at: no previous reading
    ],
)
def test_a_landed_batch_is_looked_at_for_24_hours_from_its_landing(
    hours: float, seen: Seen | str, words: str | None
) -> None:
    got = _count(
        [_worker("a", 1)], {"a": seen}, stages={"a": "merged"},
        landed={"a": NOW - timedelta(hours=hours)},
    )  # fmt: skip
    assert got == ({} if words is None else {"a": words})


@pytest.mark.parametrize(
    ("seen", "words"),
    [
        (Seen(status="working"), WORKING),
        (Seen(status="blocked", reason="question"), WAITS),
        ("hc timed out", None),  # past the 24 hours only working and blocked count
        (Seen(status="unknown"), None),
        (Seen(status="idle"), None),
    ],
)
def test_past_24_hours_a_batch_the_last_reading_saw_working_counts_while_it_still_works(
    seen: Seen | str, words: str | None
) -> None:
    got = _count(
        [_worker("a", 1)], {"a": seen}, stages={"a": "merged"},
        landed={"a": NOW - timedelta(days=3)}, previous=frozenset({"a"}),
    )  # fmt: skip
    assert got == ({} if words is None else {"a": words})


def test_past_24_hours_a_failed_read_keeps_the_batch_read_until_a_good_read_clears_it() -> None:
    """l-errors-r2: working, unread, working again counts again; idle clears it for good."""
    batches, item = [_worker("a", 1)], ITEM.format("a")
    previous: frozenset[str] = frozenset({"a"})
    got = []
    for seen in (Seen(status="working"), "hc timed out", Seen(status="unknown"),
                 Seen(status="working"), Seen(status="idle"), Seen(status="working")):  # fmt: skip
        reading = Reading(sessions={"a": ((item, "fake"),)}, seen={item: seen}, previous=previous)
        args = (batches, {"a": "merged"}, {"a": NOW - timedelta(days=3)}, reading, NOW)
        workers = active_workers(*args)
        record = drive_limits.Record(
            at=NOW, max_inflight=4, max_workers=4, outstanding={}, workers=workers,
            watched=tuple(drive_limits.still_watched(batches, {"a": "merged"}, reading)),
        )  # fmt: skip
        previous = record.previous()
        got.append(workers)
    assert got == [{"a": WORKING}, {}, {}, {"a": WORKING}, {}, {}]


def test_a_failed_read_that_spans_the_24_hour_mark_keeps_the_batch_read() -> None:
    """l-errors-r7: landed 23h58m ago, working; the read fails at 23h59m; read again at
    24h05m, it counts again."""
    batches, item = [_worker("a", 1)], ITEM.format("a")
    landed = {"a": NOW - timedelta(hours=23, minutes=58)}
    previous: frozenset[str] = frozenset()
    got = []
    for later, seen in ((0, Seen(status="working")), (1, "hc timed out"),
                        (7, Seen(status="working"))):  # fmt: skip
        now = NOW + timedelta(minutes=later)
        reading = Reading(sessions={"a": ((item, "fake"),)}, seen={item: seen}, previous=previous)
        args = (batches, {"a": "merged"}, landed, reading, now)
        workers = active_workers(*args)
        previous = drive_limits.Record(
            at=now, max_inflight=4, max_workers=4, outstanding={}, workers=workers,
            watched=tuple(drive_limits.still_watched(batches, {"a": "merged"}, reading)),
        ).previous()  # fmt: skip
        got.append(workers)
    assert got == [{"a": WORKING}, {"a": "state unknown: hc timed out"}, {"a": WORKING}]


def test_a_cancelled_batch_counts_24_hours_from_its_last_event() -> None:
    inside = _worker("a", 1, {"kind": "cancel", "at": _at(60 * 23)})
    outside = _worker("b", 2, {"kind": "cancel", "at": _at(60 * 25)})
    got = _count(
        [inside, outside], {"a": Seen(status="working"), "b": Seen(status="working")},
        stages={"a": "cancelled", "b": "cancelled"},
    )  # fmt: skip
    assert got == {"a": WORKING}


def test_candidates_are_those_in_flight_recent_or_seen_working() -> None:
    batches = [
        _worker("fly", 1),
        _worker("landed", 2),
        _worker("old", 3),
        _worker("kept", 4),
        _batch("proposed", 5),
    ]
    stages = {"fly": "dispatched", "landed": "merged", "old": "merged", "kept": "merged",
              "proposed": "proposed"}  # fmt: skip
    landed = {"landed": NOW - timedelta(hours=1), "old": NOW - timedelta(days=2),
              "kept": NOW - timedelta(days=2)}  # fmt: skip
    got = drive_limits.candidates(batches, stages, landed, frozenset({"kept"}), NOW)
    assert [b.id for b in got] == ["fly", "landed", "kept"]


# ------------------------------------------------------------ records are no activity (#2383)

LONG_AGO = "2026-12-01T08:00:00Z"


def _records(minutes_ago: float = 1, n: int = 300) -> list[dict[str, Any]]:
    """*n* archive records and claim releases up to *minutes_ago*: what a driver that adopted
    an archived batch on every pass left (super-fr#2383)."""
    out: list[dict[str, Any]] = []
    for i in range(n, 0, -1):
        at = _at(minutes_ago + i)
        out.append({"kind": "closeout", "at": at, "runner": "herdr", "handle": "h2",
                    "archive": "chore/closeout-2026-12-01-1", "archived": 0})  # fmt: skip
        out.append({"kind": "claims_released", "at": at, "keys": ["super-fr#1"]})
    return out


def _archived(bid: str, n: int, *more: dict[str, Any], until: float = 1) -> Batch:
    """Dispatched weeks ago on `herdr`, archive records up to *until* minutes ago, then *more*."""
    return _worker(bid, n, *_records(until), *more, at=LONG_AGO, runner="herdr")


LANDED_LONG_AGO = NOW - timedelta(days=20)


@pytest.mark.parametrize("elsewhere", [frozenset(), frozenset({"herdr"})])
def test_archive_records_are_no_sign_of_a_worker(elsewhere: frozenset[str]) -> None:
    """R3, R4: an archived batch whose history ends in hundreds of repeated archive records
    and claim releases, the last a minute ago, is not looked at and holds no slot, with its
    runner unread or one this driver does not carry."""
    batches = [_archived("old", 1), _archived("older", 2)]
    stages = dict.fromkeys(("old", "older"), "merged")
    landed = dict.fromkeys(("old", "older"), LANDED_LONG_AGO)
    assert drive_limits.candidates(batches, stages, landed, frozenset(), NOW) == []
    got = _count(batches, {"old": "herdr: socket error", "older": "herdr: socket error"},
                 stages=stages, landed=landed, elsewhere=elsewhere)  # fmt: skip
    assert got == {}


def _protected() -> tuple[list[Batch], dict[str, str], dict[str, datetime]]:
    """R5: beside the archived batches, each batch that keeps its slot."""
    handed = {"kind": "red_handback", "at": _at(2), "pr": 9, "head": "h9", "delivered": "session"}
    batches = [
        _archived("archived", 1),
        _worker("flying", 2),
        _worker("landed", 3),
        _worker("cancelled", 4, {"kind": "cancel", "at": _at(60 * 23)}),
        _archived(
            "closing",
            5,
            {"kind": "closeout", "at": _at(60), "runner": "fake", "handle": "h3"},
            until=61,
        ),  # fmt: skip
        _worker("working", 6),
        _worker("blocked", 7),
        _worker("started", 8, at=_at(1)),
        _worker("handed", 9, handed),
        _archived(
            "again",
            10,
            {
                "kind": "dispatch",
                "at": _at(120),
                "runner": "herdr",
                "handle": "h4",
                "branch": "feat/batch-again",
            },
            until=121,
        ),  # fmt: skip
        _worker("seen", 11),
    ]
    stages = {b.id: "merged" for b in batches}
    stages.update(flying="dispatched", cancelled="cancelled", working="pr-open",
                  blocked="dispatched", started="dispatched", handed="pr-open")  # fmt: skip
    landed = {b: LANDED_LONG_AGO for b, s in stages.items() if s == "merged"}
    landed["landed"] = NOW - timedelta(hours=23)
    return batches, stages, landed


def test_each_protected_case_keeps_its_slot_beside_archived_batches() -> None:
    """R5: an unread session in flight, one landed, cancelled or with a close-out started in the
    last 24 hours, a working and a blocked one, one started or handed work under 5 minutes
    ago, a batch dispatched again after its archive, and one the last reading saw working
    past the 24 hours keep their slot; the archived batch alone holds none."""
    batches, stages, landed = _protected()
    unread = "herdr: socket error"
    seen: dict[str, Seen | str] = {b.id: unread for b in batches}
    seen.update(working=Seen(status="working"), blocked=Seen(status="blocked"),
                started=Seen(status="idle"), handed=Seen(status="idle"),
                seen=Seen(status="working"))  # fmt: skip
    got = _count(batches, seen, stages=stages, landed=landed, previous=frozenset({"seen"}))
    words = f"state unknown: {unread}"
    assert got == {
        "flying": words, "landed": words, "cancelled": words, "closing": words,
        "working": WORKING, "blocked": BLOCKED, "started": JUST_STARTED, "handed": JUST_HANDED,
        "again": words, "seen": WORKING,
    }  # fmt: skip
    looked_at = drive_limits.candidates(batches, stages, landed, frozenset({"seen"}), NOW)
    assert "archived" not in {b.id for b in looked_at}


# ------------------------------------------------------------ outstanding (R2)


def _mix() -> Any:
    batches = [
        _worker("sel", 1),
        _worker("gated", 2),
        _worker("other", 3),
        _worker("refused", 4),
        _worker("unread", 5),
    ]
    stages = {b.id: "pr-open" if b.id == "gated" else "dispatched" for b in batches}
    return _snap(batches, stages, drive=frozenset({"sel", "gated", "refused", "unread"}),
                 selected=frozenset({"sel", "gated", "refused"}))  # fmt: skip


def test_outstanding_counts_the_drives_selection_in_flight_only() -> None:
    snap = _mix()
    got = outstanding(snap, snap.stages, waiting={"gated", "refused"})
    # outside the selection: never; a waiting gated PR and a refused repo: no; a selected
    # batch whose repo was not read this pass: yes, its slot is not free
    assert set(got) == {"sel", "unread"}
    assert got["sel"] == "dispatched, no PR yet"


def test_outstanding_with_no_selection_counts_every_batch_in_flight() -> None:
    snap = _snap([_worker("a", 1), _worker("b", 2)], {"a": "dispatched", "b": "pr-open"})
    assert set(outstanding(snap, snap.stages)) == {"a", "b"}
    assert outstanding(snap, snap.stages)["b"] == "its PR is open"


def test_no_reading_counts_every_batch_in_flight_as_not_read() -> None:
    snap = _snap(
        [_worker("a", 1), _worker("b", 2), _batch("c", 3)],
        {"a": "dispatched", "b": "merged", "c": "proposed"},
        workers=None,
    )
    assert drive_limits.workers_of(snap, snap.stages) == {"a": NOT_READ}


# ------------------------------------------------------------ the hold line (R9)


def test_the_hold_line_names_the_outstanding_limit_alone() -> None:
    line = hold({"a": "dispatched, no PR yet", "b": "its PR is open"}, {"a": WORKING},
                max_inflight=2, max_workers=3)  # fmt: skip
    assert line == (
        "the outstanding limit (--max-inflight 2) is full: a (dispatched, no PR yet), "
        "b (its PR is open); a slot frees when one of them lands or is cancelled"
    )


def test_the_hold_line_names_the_worker_limit_alone() -> None:
    line = hold({"a": "its PR is open"}, {"a": WORKING, "z": "state unknown: hc timed out"},
                max_inflight=5, max_workers=2)  # fmt: skip
    assert line == (
        "the worker limit (--max-workers 2) is full: a (working), z (state unknown: hc timed "
        "out); a slot frees when one of them goes idle, finishes or is gone"
    )


def test_the_hold_line_names_both_when_both_are_full() -> None:
    line = hold({"a": "its PR is open"}, {"a": WORKING}, max_inflight=1, max_workers=1)
    assert line is not None
    assert line.startswith("the outstanding limit (--max-inflight 1) is full: a (its PR is open)")
    assert "; and the worker limit (--max-workers 1) is full: a (working)" in line
    assert drive_limits.limits_named(line) == ("outstanding", "worker")


def test_no_hold_while_both_have_room() -> None:
    assert hold({"a": "its PR is open"}, {}, max_inflight=2, max_workers=1) is None


def test_limits_named_reads_only_a_limits_hold() -> None:
    assert drive_limits.limits_named("its members await a live walk: no work") == ()
    line = hold({}, {"a": WORKING}, max_inflight=3, max_workers=1)
    assert drive_limits.limits_named(line or "") == ("worker",)
    assert drive_limits.held_phrase(line or "") == "held by the worker limit"


# ------------------------------------------------------------ the record (R11)


def _record() -> Record:
    return Record(
        at=NOW, max_inflight=5, max_workers=2, named=("a", "b"),
        outstanding={"a": "its PR is open"}, workers={"a": WORKING},
        held={"c": ("worker",)},
    )  # fmt: skip


def test_the_record_round_trips_private(tmp_path: Path) -> None:
    save_record(tmp_path, _record())
    path = tmp_path / drive_limits.RECORD_FILE
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert load_record(tmp_path) == (_record(), None)


def test_no_record_is_none_with_no_note(tmp_path: Path) -> None:
    assert load_record(tmp_path) == (None, None)


@pytest.mark.parametrize(
    "text",
    [
        "{not json",
        json.dumps({"schema": 2}),
        json.dumps({**json.loads(_record().model_dump_json(by_alias=True)), "extra": 1}),
    ],
)
def test_an_unusable_record_is_no_record_with_a_note(tmp_path: Path, text: str) -> None:
    (tmp_path / drive_limits.RECORD_FILE).write_text(text)
    got, note = load_record(tmp_path)
    assert got is None
    assert note is not None and drive_limits.RECORD_FILE in note


def test_the_record_is_never_on_the_state_ref() -> None:
    from fr.triage.state_ref import REF_FILES

    assert drive_limits.RECORD_FILE not in REF_FILES
