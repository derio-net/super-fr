"""`fr.triage.activity`: one record of what each batch in flight does (spec
2026-12-batch-operator-wait-alerts R1, R2, R5, R6, R7, R17).

Pure: every test passes its own clock. The record's file is the only effect (`load`,
`save`), in a temporary state directory.
"""

from __future__ import annotations

import json
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fr.triage import activity as act

T0 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
ITEM = "o/r/run/batch-a"
CONFLICT = "o/r/run/conflict-a-1"


def _at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def _flight(
    batch: str = "a",
    *,
    items: tuple[act.Item, ...] | None = None,
    repo: str = "o/r",
    counted: bool = True,
    **forge: object,
) -> act.Flight:
    return act.Flight(
        batch=batch,
        repo=repo,
        issues=(f"{repo}#1",),
        forge=act.Forge(read_at=T0, **forge),  # type: ignore[arg-type]
        items=items
        if items is not None
        else (act.Item(id=f"{repo}/run/batch-{batch}", role="batch"),),
        counted=counted,
    )


def _published(*flights: act.Flight, read: tuple[str, ...] = ("o/r",)) -> act.Published:
    return act.Published(flights=flights, read_repos=frozenset(read))


def _asks(at: datetime | None = T0, *, handle: str = "t1", reason: str = "question") -> act.Seen:
    return act.Seen(
        status="blocked",
        reason=reason,  # type: ignore[arg-type]
        changed_at=at,
        handle=handle,
        where="space / a",
        reach=f"hc attach {handle}",
    )


def _seen(status: str, at: datetime | None = None, **kw: object) -> act.Seen:
    return act.Seen(status=status, changed_at=at, handle="t1", **kw)  # type: ignore[arg-type]


def _observe(
    record: act.Record,
    reads: dict[str, act.Seen],
    now: datetime,
    published: act.Published | None = None,
) -> tuple[act.Record, tuple[act.Change, ...]]:
    return act.observe(record, published, reads, now)


def _start(*flights: act.Flight, reads: dict[str, act.Seen] | None = None) -> act.Record:
    record, _ = _observe(act.Record(), reads or {}, T0, _published(*(flights or (_flight(),))))
    return record


def _kinds(record: act.Record, now: datetime, batch: str = "a") -> list[str]:
    return [f.kind for f in act.activities(record.batches[batch], now)]


# ---------------------------------------------------------------- the facts (R1)


@pytest.mark.parametrize(
    ("seen", "forge", "kind", "since", "at_least"),
    [
        (_asks(_at(-3)), {}, "wait", _at(-3), False),
        (_seen("blocked", _at(-2)), {}, "blocked", _at(-2), False),
        (_seen("working", _at(-4)), {}, "working", _at(-4), False),
        (_seen("idle", _at(-1), background=True), {}, "working", _at(-1), False),
        (_seen("idle", _at(-6)), {}, "idle", _at(-6), False),
        (_seen("done", None), {}, "idle", T0, True),
        (_seen("absent"), {}, "gone", T0, True),  # gone at fr's first look: since then at least
    ],
)
def test_each_session_fact_with_its_age(
    seen: act.Seen, forge: dict, kind: str, since: datetime, at_least: bool
) -> None:
    record = _start(_flight(**forge), reads={ITEM: seen})
    (fact,) = act.activities(record.batches["a"], _at(1))
    assert (fact.kind, fact.since, fact.at_least) == (kind, since, at_least)


def test_a_wait_line_names_its_reason_and_age_and_at_least_without_a_runner_time() -> None:
    exact = _start(reads={ITEM: _asks(_at(-5))})
    assert act.fact_line(act.headline(exact.batches["a"], T0), T0) == (
        "waits for your answer (question) 5m"
    )
    first_look = _start(reads={ITEM: _asks(None, reason="permission")})
    assert act.fact_line(act.headline(first_look.batches["a"], _at(4)), _at(4)) == (
        "waits for your answer (permission) ≥4m"
    )


def test_an_age_without_a_runner_time_goes_on_while_the_status_stays() -> None:
    """Classic herdr and the cloud give no time: each look keeps the first one's."""
    record = _start(reads={ITEM: _seen("idle")})
    for minute in (5, 10):
        record, _ = _observe(record, {ITEM: _seen("idle")}, _at(minute))
    assert act.fact_line(act.headline(record.batches["a"], _at(10)), _at(10)) == "idle ≥10m"
    record, _ = _observe(record, {ITEM: _seen("working")}, _at(12))
    assert act.fact_line(act.headline(record.batches["a"], _at(13)), _at(13)) == "working ≥1m"


def test_stalled_is_idle_past_the_time_the_session_owes_work() -> None:
    item = act.Item(id=ITEM, role="batch", owes_from=_at(30))
    record = _start(_flight(items=(item,)), reads={ITEM: _seen("idle", _at(-1))})
    record, _ = _observe(record, {ITEM: _seen("idle", _at(-1))}, _at(29))
    assert _kinds(record, _at(29)) == ["idle"]
    assert _kinds(record, _at(30)) == ["stalled"]


@pytest.mark.parametrize(
    ("step", "word"),
    [
        ("implement-phase", "working: implementing"),
        ("review-impl", "working: reviewing"),
        ("lens-review", "working: reviewing"),
        ("deliver", "working: deliver"),
        (None, "working"),
    ],
)
def test_working_names_the_runs_step_when_it_is_known(step: str | None, word: str) -> None:
    record = _start(_flight(step=step, step_read_at=T0), reads={ITEM: _seen("working", T0)})
    assert act.headline(record.batches["a"], T0).text == word


def test_a_step_no_later_pass_could_read_says_when_it_was_read() -> None:
    """l-errors-r18: the forge was read again and the step was not, for longer than 5 minutes."""
    record = _start(_flight(step="implement-phase", step_read_at=T0), reads={ITEM: _asks(T0)})
    works = {ITEM: _seen("working", T0)}
    for minute, line in (
        (5, "working: implementing 5m"),
        (600, "working: implementing 10h 0m, step read 10h 0m ago"),
    ):
        forge = act.Forge(read_at=_at(minute))  # a pass that read no step
        flight = _flight().model_copy(update={"forge": forge})
        record, _ = _observe(record, works, _at(minute), _published(flight))
        assert act.card_lines(record, _at(minute)) == {"a": line}
        assert act.status_lines(record, _at(minute))[-1] == f"    {line}"
    record, _ = _observe(_start(_flight(step="deliver", step_read_at=T0)), works, _at(600))
    assert act.card_lines(record, _at(600)) == {"a": "working: deliver 10h 0m"}  # no later pass


def test_a_notice_names_the_next_level_at_the_rules_own_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-simplicity-r14."""
    times = {**act.LEVEL_AFTER, "escalation": timedelta(minutes=10)}
    monkeypatch.setattr(act, "LEVEL_AFTER", times)
    record = _start(reads={ITEM: _asks(T0)})
    (wait,) = act.open_waits(record.batches["a"])
    for level, said in (
        ("new", "question, 0m, reminder at 5m."),
        ("reminder", "question, 0m, escalation at 10m."),
        ("escalation", "question, 0m, escalation."),
    ):
        assert said in act.notice_text("s-1", [act.Owed("a", wait, level)], record, T0)  # type: ignore[arg-type]


def test_the_forge_facts_and_their_first_seen_ages() -> None:
    record = _start(_flight(head="h1", ci_running=True))
    record, _ = _observe(record, {}, _at(5), _published(_flight(head="h1", ci_running=True)))
    ci = next(f for f in act.activities(record.batches["a"], _at(5)) if f.kind == "ci")
    assert (ci.since, ci.at_least) == (T0, True)  # running at the first look: since then at least
    assert act.fact_line(ci, _at(5)) == "CI running ≥5m"
    record, _ = _observe(record, {}, _at(6), _published(_flight(head="h2", ci_running=True)))
    ci = next(f for f in act.activities(record.batches["a"], _at(6)) if f.kind == "ci")
    assert (ci.since, ci.at_least) == (_at(6), False)  # a new head, seen start: exact
    queued = _start(_flight(queue="in train"))
    assert [f.text for f in act.activities(queued.batches["a"], T0)] == [
        "in the merge queue (in train)",
        "unknown",
    ]
    approval = _start(_flight(delivered=True, awaiting_approval=True))
    assert _kinds(approval, T0)[:1] == ["approval"]


def test_completed_only_when_nothing_above_it_holds() -> None:
    done = _start(_flight(delivered=True), reads={ITEM: _seen("done", _at(-1))})
    assert _kinds(done, T0) == ["completed"]  # delivered: neither idle nor stalled
    working = _start(_flight(delivered=True), reads={ITEM: _seen("working", T0)})
    assert _kinds(working, T0) == ["working"]
    gone = _start(_flight(delivered=True), reads={ITEM: _seen("absent")})
    assert _kinds(gone, T0) == ["completed"]  # a delivered run's session may be gone


def test_a_session_never_read_is_unknown_with_no_age_never_zero() -> None:
    record = _start()
    (fact,) = act.activities(record.batches["a"], T0)
    assert (fact.kind, fact.since) == ("unknown", None)
    assert act.fact_line(fact, T0) == "unknown, age unknown"


def test_the_headline_follows_the_tables_order() -> None:
    assert act.ORDER == (
        "wait",
        "blocked",
        "working",
        "ci",
        "queue",
        "approval",
        "completed",
        "stalled",
        "idle",
        "gone",
        "unknown",
    )
    items = (act.Item(id=ITEM, role="batch"), act.Item(id=CONFLICT, role="conflict"))
    record = _start(
        _flight(items=items, ci_running=True, head="h"),
        reads={ITEM: _seen("working", T0), CONFLICT: _asks(T0)},
    )
    assert _kinds(record, T0) == ["wait", "working", "ci"]
    assert act.headline(record.batches["a"], T0).kind == "wait"


# ----------------------------------------------- facts that hold together (R1)


def test_a_wait_holds_with_ci_running_and_with_the_queue_and_across_the_change() -> None:
    record = _start(_flight(head="h", ci_running=True), reads={ITEM: _asks(T0)})
    assert _kinds(record, T0) == ["wait", "ci"]
    record, changes = _observe(
        record, {ITEM: _asks(T0)}, _at(3), _published(_flight(head="h", queue="ready"))
    )
    assert changes == ()  # the forge moved; the wait did not
    assert _kinds(record, _at(3)) == ["wait", "queue"]
    assert act.headline(record.batches["a"], _at(3)).since == T0


# --------------------------------------------------------- identity (R5, R6, R7)


def test_the_same_status_time_keeps_the_wait() -> None:
    record = _start(reads={ITEM: _asks(T0)})
    record, changes = _observe(record, {ITEM: _asks(T0)}, _at(10))
    assert changes == ()
    (wait,) = act.open_waits(record.batches["a"])
    assert (wait.start, wait.confirmed_at) == (T0, _at(10))


def test_a_new_status_time_is_a_second_question_with_its_own_age() -> None:
    record = _start(reads={ITEM: _asks(T0)})
    record, changes = _observe(record, {ITEM: _asks(_at(1))}, _at(1))
    assert [(c.how, c.wait.start) for c in changes] == [("ended", T0), ("opened", _at(1))]
    assert changes[0].wait.ended == "another question"
    (wait,) = act.open_waits(record.batches["a"])
    assert wait.start == _at(1)


def test_a_question_that_became_a_permission_prompt_is_another_wait() -> None:
    """The runner may give both one time: the reason is part of a wait's identity."""
    record = _start(reads={ITEM: _asks(T0)})
    record, changes = _observe(record, {ITEM: _asks(T0, reason="permission")}, _at(1))
    assert [(c.how, c.wait.reason) for c in changes] == [
        ("ended", "question"),
        ("opened", "permission"),
    ]
    assert changes[0].wait.ended == "another question"


def test_another_handle_is_a_replacement() -> None:
    record = _start(reads={ITEM: _asks(T0)})
    record, changes = _observe(record, {ITEM: _asks(T0, handle="t9")}, _at(1))
    assert [c.how for c in changes] == ["ended", "opened"]
    assert changes[0].wait.ended == "replaced"


@pytest.mark.parametrize("how", ["failed read", "unknown status"])
def test_a_failed_read_or_an_unknown_status_ends_nothing_and_shows_the_last_confirmation(
    how: str,
) -> None:
    record = _start(reads={ITEM: _asks(T0)})
    reads = {} if how == "failed read" else {ITEM: _seen("unknown")}
    record, changes = _observe(record, reads, _at(4))
    assert changes == ()
    fact = act.headline(record.batches["a"], _at(4))
    assert (fact.kind, fact.since, fact.last_seen) == ("wait", T0, T0)
    assert act.fact_line(fact, _at(4)) == "waits for your answer (question) 4m, last seen 10:00 UTC"


def test_a_runner_that_cannot_be_reached_ends_nothing() -> None:
    record = _start(reads={ITEM: _asks(T0)})
    for minute in range(1, 6):  # no read at all, minute after minute
        record, changes = _observe(record, {}, _at(minute))
        assert changes == ()
    assert len(act.open_waits(record.batches["a"])) == 1


@pytest.mark.parametrize(
    ("status", "how"),
    [
        ("working", "working"),
        ("idle", "idle"),
        ("done", "done"),
        ("absent", "gone"),
        ("blocked", "blocked, reason unknown"),  # an error, or a block that names no kind
    ],
)
def test_a_positive_read_ends_the_wait_with_its_reason(status: str, how: str) -> None:
    record = _start(reads={ITEM: _asks(T0)})
    record, changes = _observe(record, {ITEM: _seen(status, _at(2))}, _at(2))
    (change,) = changes
    assert (change.how, change.wait.ended, change.wait.ended_at) == ("ended", how, _at(2))
    assert act.open_waits(record.batches["a"]) == ()


def test_a_wait_that_comes_back_with_its_identity_keeps_its_age_and_its_level() -> None:
    record = _start(reads={ITEM: _asks(T0)})
    entry = record.batches["a"]
    given = entry.model_copy(
        update={"waits": (entry.waits[0].model_copy(update={"level": "reminder"}),)}
    )
    record = record.model_copy(update={"batches": {"a": given}})
    record, _ = _observe(record, {ITEM: _seen("absent")}, _at(1))  # looked gone, wrongly
    record, changes = _observe(record, {ITEM: _asks(T0)}, _at(2))
    assert [c.how for c in changes] == ["reopened"]
    (wait,) = act.open_waits(record.batches["a"])
    assert (wait.start, wait.level, wait.ended) == (T0, "reminder", None)


def test_a_runner_time_in_the_future_counts_as_now() -> None:
    record = _start(reads={ITEM: _asks(_at(5))})
    (wait,) = act.open_waits(record.batches["a"])
    assert (wait.start, wait.exact) == (T0, True)


# ------------------------------------------------------- what a pass publishes (R4, R6)


def test_an_unread_repo_keeps_its_batch_and_its_wait() -> None:
    record = _start(reads={ITEM: _asks(T0)})
    record, changes = _observe(record, {}, _at(1), _published(read=()))
    assert changes == ()
    assert "a" in record.batches and len(act.open_waits(record.batches["a"])) == 1


def test_a_batch_read_as_not_in_flight_ends_its_waits() -> None:
    record = _start(reads={ITEM: _asks(T0)})
    record, changes = _observe(record, {}, _at(1), _published())
    (change,) = changes
    assert (change.how, change.wait.ended) == ("ended", "no longer in flight")
    assert record.batches == {}


def test_ended_waits_are_capped_at_twenty_per_batch() -> None:
    record = _start(reads={ITEM: _asks(T0)})
    for n in range(1, 30):
        record, _ = _observe(record, {ITEM: _asks(_at(n))}, _at(n))
    waits = record.batches["a"].waits
    assert act.ENDED_KEPT == 20
    assert [w.start for w in waits if w.ended is not None] == [_at(n) for n in range(9, 29)]
    assert [w.start for w in waits if w.ended is None] == [_at(29)]


# ------------------------------------------------------------------ breakdown (R3)


def test_the_breakdown_adds_up_and_names_the_longest_wait() -> None:
    flights = [_flight(b, items=(act.Item(id=f"o/r/run/batch-{b}", role="batch"),)) for b in "abcd"]
    reads = {
        "o/r/run/batch-a": _seen("working", T0),
        "o/r/run/batch-b": _asks(_at(-62)),
        "o/r/run/batch-c": _asks(_at(-5)),
        "o/r/run/batch-d": _asks(_at(-1)),
    }
    record = _start(*flights, reads=reads)
    line = act.breakdown(record, "abcd", T0)
    assert line == "1 working, 3 wait for your answer, longest 1h 2m"


def test_a_counted_batch_missing_from_the_record_is_unknown() -> None:
    record = _start(reads={ITEM: _seen("working", T0)})
    assert act.breakdown(record, {"a", "x", "y"}, T0) == "1 working, 2 unknown"
    assert act.breakdown(act.Record(), {"a", "b"}, T0) == "2 unknown"


def test_the_breakdown_describes_exactly_the_counted_batches_and_names_waits_outside() -> None:
    """p1-r6: a waiting batch the summary does not count (another repo, unread, a close-out)
    is never counted in, nor does it push a counted batch out; its wait is named after."""
    items = {b: (act.Item(id=f"o/r/run/batch-{b}", role="batch"),) for b in "ab"}
    reads = {"o/r/run/batch-a": _asks(_at(-7)), "o/r/run/batch-b": _seen("working", T0)}
    record = _start(_flight("a", items=items["a"]), _flight("b", items=items["b"]), reads=reads)
    assert act.breakdown(record, {"b"}, T0) == "1 working; also waiting for your answer: a 7m"
    assert act.breakdown(record, set(), T0) == "also waiting for your answer: a 7m"
    assert act.breakdown(record, {"a", "b"}, T0) == "1 working, 1 wait for your answer, longest 7m"
    assert act.counted(record) == {"a", "b"}


def test_no_good_read_for_five_minutes_makes_a_sessions_facts_unknown_but_keeps_its_wait() -> None:
    """p1-r3: failed reads move no fact on; after `STALE_AFTER` without a good read a session
    is unknown, with when it was last seen. An open wait stays, with its last confirmation."""
    record = _start(reads={ITEM: _seen("working", T0)})
    for minute in (2, 4, 6, 17 * 60):  # every read fails
        record, _ = _observe(record, {}, _at(minute))
    (fact,) = act.activities(record.batches["a"], _at(17 * 60))
    line = act.fact_line(fact, _at(17 * 60))
    assert line == "unknown, age unknown, last seen 2026-12-29 10:00 UTC"  # another day
    assert act.breakdown(record, {"a"}, _at(5)) == "1 working"
    assert act.breakdown(record, {"a"}, _at(17 * 60)) == "1 unknown; no session read for 17h 0m"
    assert act.breakdown(record, set(), _at(17 * 60)) == ""  # nothing in flight to read
    assert record.read_at == T0  # the last good read, not the last tick
    assert act.status_lines(record, _at(17 * 60))[0] == "sessions: last read 17h 0m ago"

    waiting = _start(reads={ITEM: _asks(T0)})
    waiting, _ = _observe(waiting, {}, _at(6))
    fact = act.headline(waiting.batches["a"], _at(6))
    assert act.fact_line(fact, _at(6)) == "waits for your answer (question) 6m, last seen 10:00 UTC"
    assert act.breakdown(waiting, {"a"}, _at(6)) == (  # l-errors-r7: the wait may be answered
        "1 wait for your answer, longest 6m; no session read for 6m"
    )
    assert act.breakdown(waiting, set(), _at(6)) == (
        "no session read for 6m; also waiting for your answer: a 6m"
    )


def test_a_good_read_keeps_a_session_current_and_moves_read_at() -> None:
    record = _start(reads={ITEM: _seen("working", T0)})
    record, _ = _observe(record, {ITEM: _seen("working", T0)}, _at(10))
    assert _kinds(record, _at(12)) == ["working"]
    assert record.read_at == _at(10)


def test_a_flight_of_a_repo_not_read_keeps_its_forge_and_takes_its_new_sessions() -> None:
    """p1-r1: a carried repo's batch keeps what the last read saw of the forge; a batch the
    record lacks there is added (a dispatch in a carried repo)."""
    record = _start(_flight(head="h1", ci_running=True))
    other = act.Item(id="o/r/run/conflict-a-1", role="conflict")
    carried = _flight(items=(act.Item(id=ITEM), other))
    record, _ = _observe(record, {}, _at(1), _published(carried, _flight("b"), read=()))
    entry = record.batches["a"]
    assert (entry.flight.forge.head, entry.flight.forge.ci_running) == ("h1", True)
    assert [i.id for i in entry.flight.items] == [ITEM, other.id]
    assert set(record.batches) == {"a", "b"}


def test_a_read_flight_that_no_longer_lists_a_session_ends_its_wait() -> None:
    """p1-r17: a batch kept after landing for its close-out lists that session alone; the
    batch's own session is read no more, so its open wait ends instead of staying forever."""
    closeout = act.Item(id="o/r/run/closeout-a", role="closeout")
    record = _start(_flight(items=(act.Item(id=ITEM), closeout)), reads={ITEM: _asks(T0)})
    record, changes = _observe(record, {}, _at(1), _published(_flight(items=(closeout,))))
    assert [(c.how, c.wait.item, c.wait.ended) for c in changes] == [
        ("ended", ITEM, "no longer watched")
    ]
    assert act.open_waits(record.batches["a"]) == ()


def test_a_flight_of_a_repo_not_read_ends_no_wait_of_a_session_it_does_not_list() -> None:
    """p1-r17: a carried or unread repo's flight says nothing of what the batch still runs."""
    closeout = act.Item(id="o/r/run/closeout-a", role="closeout")
    record = _start(_flight(items=(act.Item(id=ITEM), closeout)), reads={ITEM: _asks(T0)})
    published = _published(_flight(items=(closeout,)), read=())
    record, changes = _observe(record, {}, _at(1), published)
    assert changes == ()
    assert len(act.open_waits(record.batches["a"])) == 1


def test_a_forge_fact_holding_at_the_first_live_read_is_at_least() -> None:
    """p1-r18: a batch seeded from the state on disk (no live read) whose first live read
    finds CI running at a new head: since then at least, never an exact 0m."""
    record, _ = _observe(act.Record(), {}, T0, _published(_flight(head="h0"), read=()))
    live = _published(_flight(head="h1", ci_running=True))
    record, _ = _observe(record, {}, _at(40), live)
    (ci,) = [f for f in act.activities(record.batches["a"], _at(41)) if f.kind == "ci"]
    assert act.fact_line(ci, _at(41)) == "CI running ≥1m"
    record, _ = _observe(record, {}, _at(50), _published(_flight(head="h2", ci_running=True)))
    (ci,) = [f for f in act.activities(record.batches["a"], _at(51)) if f.kind == "ci"]
    assert act.fact_line(ci, _at(51)) == "CI running 1m"  # began between two live reads


def test_a_session_gone_at_its_first_good_read_is_at_least() -> None:
    """p1-r18: hc was down when the batch entered the record; the first good read, hours
    later, finds the session gone: since then at least."""
    record = _start()
    record, _ = _observe(record, {ITEM: _seen("absent")}, _at(180))
    (gone,) = act.activities(record.batches["a"], _at(181))
    assert act.fact_line(gone, _at(181)) == "session gone ≥1m"
    record, _ = _observe(record, {ITEM: _seen("absent")}, _at(182))
    other = _start(reads={ITEM: _seen("working", T0)})
    other, _ = _observe(other, {ITEM: _seen("absent")}, _at(2))
    (gone,) = act.activities(other.batches["a"], _at(3))
    assert act.fact_line(gone, _at(3)) == "session gone 1m"  # gone between two good reads


def test_a_page_with_no_record_of_a_batch_knows_no_ages() -> None:
    """p1-r8: a page that observes a batch no driver recorded cannot say since when."""
    record, _ = act.observe(
        act.Record(), _published(_flight(head="h1", ci_running=True)),
        {ITEM: _seen("idle")}, T0, unknown_ages=True,
    )  # fmt: skip
    assert [act.fact_line(f, _at(3)) for f in act.activities(record.batches["a"], _at(3))] == [
        "CI running, age unknown",
        "idle, age unknown",
    ]


# ---------------------------------------------------------------- the file (R17)


def test_a_round_trip_keeps_the_record_private_and_holds_no_text(tmp_path: Path) -> None:
    record = _start(reads={ITEM: _asks(T0)})
    act.save(tmp_path, record)
    path = tmp_path / act.ACTIVITY_FILE
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    loaded, note = act.load(tmp_path)
    assert (loaded, note) == (record, None)
    assert "Favourite" not in path.read_text(encoding="utf-8")
    keys = json.loads(path.read_text(encoding="utf-8"))["batches"]["a"]["sessions"][ITEM]["seen"]
    assert set(keys) == {"status", "reason", "changed_at", "handle", "where", "reach", "background"}


@pytest.mark.parametrize(
    "text", ["{not json", '{"schema": 2, "batches": {}}', '{"schema": 1, "batches": {}, "x": 1}']
)
def test_an_unreadable_or_newer_shaped_file_starts_over_with_a_warning(
    tmp_path: Path, text: str
) -> None:
    (tmp_path / act.ACTIVITY_FILE).write_text(text, encoding="utf-8")
    record, note = act.load(tmp_path)
    assert record == act.Record()
    assert note is not None and "starts over" in note


def test_no_file_is_an_empty_record_and_no_warning(tmp_path: Path) -> None:
    assert act.load(tmp_path) == (act.Record(), None)
