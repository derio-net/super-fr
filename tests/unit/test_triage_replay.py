"""The board replay's data (spec 2026-11-30-history-page-ux R4, R5, R5a, R7, R8, §C)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fr.triage.dwell import Entry, Interval, Ledger
from fr.triage.model import Facts, Judgements
from fr.triage.replay import Span, _event_spans, _Mark, _overlay, _tidy, batch_spans, replay_data
from fr.triage.snapshot import Snapshot, take_snapshot

from tests.unit.triage_board_fixtures import batch, facts, issue, j, judgements, pr

T = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
NOW = T + timedelta(days=10)


def at(hours: float) -> datetime:
    return T + timedelta(hours=hours)


def iso(hours: float) -> str:
    return at(hours).isoformat()


def dispatch(bid: str, hours: float = 0) -> dict[str, Any]:
    return {
        "kind": "dispatch",
        "at": iso(hours),
        "runner": "fake",
        "handle": "h",
        "branch": f"feat/batch-{bid}",
    }


def cancel(hours: float) -> dict[str, Any]:
    return {"kind": "cancel", "at": iso(hours), "reason": "no"}


def post_merge(hours: float) -> dict[str, Any]:
    return {"kind": "post_merge", "at": iso(hours)}


def closeout(hours: float) -> dict[str, Any]:
    return {
        "kind": "closeout",
        "at": iso(hours),
        "runner": "fake",
        "handle": "h",
        "archived": 7,
    }


def world(batches: list[dict[str, Any]], **kw: Any) -> tuple[Facts, Judgements]:
    raw = kw.pop("issues", [issue(i + 1) for i in range(len(batches))])
    return facts(raw, **kw), judgements({f"widgets#{i['number']}": j() for i in raw}, batches)


def spans(
    f: Facts,
    jd: Judgements,
    bid: str = "a",
    ledger: Ledger | None = None,
    snaps: list[tuple[datetime, Snapshot]] | None = None,
    now: datetime = NOW,
) -> tuple[Span, ...]:
    b = next(x for x in jd.batches if x.id == bid)
    return batch_spans(b, f, jd, ledger or Ledger(), snaps or [], now)


def cols(out: tuple[Span, ...]) -> list[str]:
    return [s.column for s in out]


def entry(column: str, since: float, *, first: bool = False, **kw: Any) -> Entry:
    return Entry(
        column=column,  # type: ignore[arg-type]
        column_since=at(since),
        column_first_seen=first,
        wait=None,
        wait_since=at(since),
        wait_first_seen=first,
        **kw,
    )


def interval(column: str, start: float, end: float, *, first: bool = False) -> Interval:
    return Interval(
        column=column,  # type: ignore[arg-type]
        wait=None,
        start=at(start),
        end=at(end),
        first_seen=first,
    )


def test_a_dispatch_starts_running() -> None:
    f, jd = world([batch("a", [1], wave=1, events=[dispatch("a", 1)])])
    out = spans(f, jd)
    assert cols(out) == ["running"]
    assert out[0].start == at(1) and out[0].end is None and not out[0].exact


def test_the_pr_opening_starts_pr_open() -> None:
    merged = pr(10, "feat/batch-a", created_at=iso(2))
    f, jd = world([batch("a", [1], events=[dispatch("a", 1)])], issues=[issue(1, prs=[merged])])
    out = spans(f, jd)
    assert cols(out) == ["running", "pr-open"]
    assert out[0].end == at(2) and out[1].start == at(2)


def test_the_merge_starts_closing_out_from_merged_at_else_post_merge() -> None:
    merged = pr(10, "feat/batch-a", state="MERGED", created_at=iso(2), merged_at=iso(3))
    f, jd = world(
        [batch("a", [1], events=[dispatch("a", 1), post_merge(9)])],
        issues=[issue(1, state="closed", prs=[merged])],
    )
    out = spans(f, jd)
    assert cols(out) == ["running", "pr-open", "closing-out"]
    assert out[2].start == at(3)
    bare = pr(10, "feat/batch-a", state="MERGED", created_at=iso(2))
    f2, jd2 = world(
        [batch("a", [1], events=[dispatch("a", 1), post_merge(9)])],
        issues=[issue(1, state="closed", prs=[bare])],
    )
    assert spans(f2, jd2)[-1].start == at(9)


def test_an_archived_closeout_starts_done_or_partial() -> None:
    merged = pr(10, "feat/batch-a", state="MERGED", created_at=iso(2), merged_at=iso(3))
    f, jd = world(
        [batch("a", [1], events=[dispatch("a", 1), closeout(5)])],
        issues=[issue(1, state="closed", prs=[merged])],
    )
    out = spans(f, jd)
    assert out[-1].column == "done" and out[-1].start == at(5)
    # a member left open: the batch is partial, so the archived close-out lands in Partial
    f2, jd2 = world(
        [batch("a", [1, 2], events=[dispatch("a", 1), closeout(5)])],
        issues=[issue(1, state="closed", prs=[merged]), issue(2)],
    )
    last = spans(f2, jd2)[-1]
    assert last.column == "partial" and last.pill == "partial"


def test_a_cancel_starts_done_with_a_cancelled_pill() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 1), cancel(4)])])
    last = spans(f, jd)[-1]
    assert (last.column, last.pill, last.start) == ("done", "cancelled", at(4))


def test_a_cancelled_batch_keeps_its_pill_after_its_closeout_is_archived() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 1), cancel(4), closeout(6)])])
    out = spans(f, jd)
    # before the fix the archived close-out opened a pill-less `done` span at hour 6
    assert [(s.column, s.pill, s.end) for s in out if s.start >= at(4)] == [
        ("done", "cancelled", None)
    ]


def test_abandoned_and_left_scope_end_done_approximate() -> None:
    closed = pr(10, "feat/batch-a", state="CLOSED", created_at=iso(2))
    f, jd = world([batch("a", [1], events=[dispatch("a", 1)])], issues=[issue(1, prs=[closed])])
    last = spans(f, jd)[-1]
    assert (last.column, last.pill, last.exact) == ("done", "abandoned", False)
    assert last.start == at(2)  # the last event, approximate, never before the PR opened
    # left scope: the batch's repo is not in the facts
    f2 = f.model_copy(update={"repos": ["other/repo"]})
    gone = spans(f2, jd)[-1]
    assert (gone.column, gone.pill, gone.exact) == ("done", "left-scope", False)


def test_obsolete_ends_in_obsolete_approximate() -> None:
    f, jd = world([batch("a", [1], wave=1)], issues=[issue(1, state="closed")])
    out = spans(f, jd)
    assert out[-1].column == "obsolete" and not out[-1].exact
    assert out[-1].end is None


def test_a_re_dispatch_after_a_cancel_is_running_again() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 1), cancel(2), dispatch("a", 3)])])
    out = spans(f, jd)
    assert cols(out) == ["running", "done", "running"]
    assert out[1].pill == "cancelled" and out[2].pill == ""


def test_before_dispatch_waiting_until_every_after_meets_the_dependency_then_proposed() -> None:
    merged = pr(10, "feat/batch-m", state="MERGED", created_at=iso(1), merged_at=iso(5))
    f, jd = world(
        [
            batch("m", [1], events=[dispatch("m", 0)]),
            batch("o", [2]),  # obsolete: never dispatched, its issue is closed
            batch("a", [3], after=["m", "o"], events=[dispatch("a", 20)]),
        ],
        issues=[
            issue(1, state="closed", prs=[merged]),
            issue(2, state="closed"),
            issue(3),
        ],
    )
    snap = take_snapshot(f, jd, acceptance=None)
    out = spans(f, jd, "a", snaps=[(at(0), snap)])
    assert cols(out) == ["waiting", "proposed", "running"]
    assert out[0].start == at(0)
    assert out[1].start == at(5) and out[2].start == at(20)


def test_first_sighting_is_the_earliest_of_event_snapshot_and_ledger() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 10)])])
    snap = take_snapshot(f, jd, acceptance=None)
    assert spans(f, jd)[0].column == "running"  # no earlier sighting: it starts at dispatch
    out = spans(f, jd, snaps=[(at(2), snap)])
    assert out[0].column == "proposed" and out[0].start == at(2)
    ledger = Ledger(batches={"a": entry("proposed", 1, first=True)})
    out2 = spans(f, jd, ledger=ledger, snaps=[(at(2), snap)])
    assert out2[0].start == at(1)


def test_a_ledger_interval_overrides_events_and_is_exact() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 1)])])
    ledger = Ledger(
        batches={"a": entry("needs-reviewer", 6, intervals=(interval("running", 2, 6),))}
    )
    out = spans(f, jd, ledger=ledger)
    assert [(s.column, s.exact) for s in out] == [
        ("running", False),
        ("running", True),
        ("needs-reviewer", True),
    ]
    assert out[1].start == at(2) and out[1].end == at(6)
    assert out[2].start == at(6) and out[2].end is None


def test_a_first_seen_or_truncated_ledger_span_is_not_exact() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 1)])])
    first = Ledger(
        batches={"a": entry("running", 6, intervals=(interval("running", 2, 6, first=True),))}
    )
    out = spans(f, jd, ledger=first)
    assert all(not s.exact for s in out if s.start == at(2))
    trunc = Ledger(
        batches={"a": entry("running", 6, truncated=True, intervals=(interval("running", 2, 6),))}
    )
    assert all(not s.exact for s in spans(f, jd, ledger=trunc))


def test_the_open_ledger_interval_runs_to_now() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 1)])])
    ledger = Ledger(batches={"a": entry("needs-developer", 4)})
    last = spans(f, jd, ledger=ledger)[-1]
    assert last.column == "needs-developer" and last.exact and last.end is None


def test_replay_data_start_is_the_earliest_of_events_snapshots_and_ledger() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 5)])])
    snap = take_snapshot(f, jd, acceptance=None)
    data = replay_data(f, jd, Ledger(), [(at(3), snap)], NOW)
    assert data["start"] == iso(3).replace("+00:00", "Z")
    ledger = Ledger(batches={"a": entry("running", 1, first=True)})
    assert replay_data(f, jd, ledger, [(at(3), snap)], NOW)["start"] == iso(1).replace(
        "+00:00", "Z"
    )
    assert data["end"] == NOW.isoformat().replace("+00:00", "Z")


def test_replay_data_exact_from_is_the_first_ledger_interval_or_null() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 5)])])
    assert replay_data(f, jd, Ledger(), [], NOW)["exact_from"] is None
    ledger = Ledger(batches={"a": entry("running", 6, intervals=(interval("proposed", 4, 6),))})
    assert replay_data(f, jd, ledger, [], NOW)["exact_from"] == iso(4).replace("+00:00", "Z")


def test_replay_data_waves_have_first_and_end_with_string_keys() -> None:
    f, jd = world(
        [
            batch("a", [1], wave=1, events=[dispatch("a", 1), cancel(3)]),
            batch("b", [2], wave=2, events=[dispatch("b", 2)]),
            batch("c", [3]),
        ]
    )
    data = replay_data(f, jd, Ledger(), [], NOW)
    waves = {w["wave"]: w for w in data["waves"]}
    assert set(waves) == {"1", "2"}
    assert waves["1"]["first"] == iso(1).replace("+00:00", "Z")
    assert waves["1"]["end"] == iso(3).replace("+00:00", "Z")
    assert waves["2"]["end"] is None
    by_id = {b["id"]: b for b in data["batches"]}
    assert by_id["a"]["wave"] == "1" and by_id["c"]["wave"] is None
    assert by_id["a"]["dispatch"] == iso(1).replace("+00:00", "Z")
    assert [b["id"] for b in data["batches"]] == ["a", "b", "c"]


def test_each_snapshot_carries_its_server_rendered_panel() -> None:
    f, jd = world([batch("a", [1], events=[dispatch("a", 5)])])
    snap = take_snapshot(f, jd, acceptance=None)
    seen: list[Snapshot | None] = []

    def panel(s: Snapshot, previous: Snapshot | None) -> str:
        seen.append(previous)
        return f"<p>{len(seen)}</p>"

    data = replay_data(f, jd, Ledger(), [(at(2), snap), (at(3), snap)], NOW, panel=panel)
    assert [s["panel"] for s in data["snapshots"]] == ["<p>1</p>", "<p>2</p>"]
    assert seen[0] is None and seen[1] is snap
    assert data["snapshots"][0]["at"] == iso(2).replace("+00:00", "Z")


# -- _overlay: how a ledger interval replaces what the events said (§C) --------------------

N = at(100)


def sp(column: str, a: float, b: float | None, exact: bool = False, pill: str = "") -> Span:
    return Span(column, at(a), None if b is None else at(b), exact, pill)  # type: ignore[arg-type]


def iv(column: str, a: float, b: float, exact: bool = True) -> tuple[str, datetime, datetime, bool]:
    return (column, at(a), at(b), exact)


def shape(out: Any) -> list[tuple[str, float, float | None, bool, str]]:
    def h(d: datetime | None) -> float | None:
        return None if d is None else (d - T).total_seconds() / 3600

    return [(s.column, h(s.start), h(s.end), s.exact, s.pill) for s in out]  # type: ignore[misc]


def test_overlay_carries_the_pill_into_the_same_column_interval() -> None:
    out = _overlay([sp("done", 0, None, pill="cancelled")], [iv("done", 5, 10)], N)  # type: ignore[list-item]
    assert shape(out) == [
        ("done", 0, 5, False, "cancelled"),
        ("done", 5, 10, True, "cancelled"),  # the exact span keeps the pill
        ("done", 10, None, False, "cancelled"),
    ]


def test_overlay_does_not_carry_a_pill_into_another_column() -> None:
    out = _overlay([sp("done", 0, None, pill="abandoned")], [iv("running", 5, 10)], N)  # type: ignore[list-item]
    assert shape(out)[1] == ("running", 5, 10, True, "")


def test_overlay_an_interval_spanning_several_event_spans_replaces_them() -> None:
    spans_ = [sp("running", 0, 4), sp("pr-open", 4, 8), sp("done", 8, None)]
    out = _overlay(spans_, [iv("needs-reviewer", 2, 10)], N)
    assert shape(out) == [
        ("running", 0, 2, False, ""),
        ("needs-reviewer", 2, 10, True, ""),
        ("done", 10, None, False, ""),
    ]


def test_overlay_an_interval_starting_before_the_first_span() -> None:
    out = _overlay([sp("running", 5, None)], [iv("proposed", 2, 7)], N)
    assert shape(out) == [
        ("proposed", 2, 7, True, ""),
        ("running", 7, None, False, ""),
    ]


def test_overlay_an_interval_that_only_touches_a_span_lends_nothing_to_it() -> None:
    # touching at the interval's start: the span before it is untouched and lends no pill
    before = _overlay([sp("done", 0, 5, pill="cancelled")], [iv("done", 5, 8)], N)
    assert shape(before) == [("done", 0, 5, False, "cancelled"), ("done", 5, 8, True, "")]
    # touching at the interval's end: the span after it neither shrinks nor lends its pill
    after = _overlay([sp("done", 8, None, pill="abandoned")], [iv("done", 5, 8)], N)
    assert shape(after) == [("done", 5, 8, True, ""), ("done", 8, None, False, "abandoned")]


def test_overlay_leaves_no_empty_remnant_when_a_span_starts_where_the_interval_does() -> None:
    out = _overlay([sp("running", 2, None)], [iv("pr-open", 2, 5)], N)
    assert shape(out) == [("pr-open", 2, 5, True, ""), ("running", 5, None, False, "")]


# -- _tidy -------------------------------------------------------------------------------------


def test_tidy_joins_neighbours_that_say_the_same() -> None:
    out = _tidy([sp("running", 0, 3), sp("running", 3, 6), sp("done", 6, None)], N)
    assert shape(out) == [("running", 0, 6, False, ""), ("done", 6, None, False, "")]


def test_tidy_does_not_join_when_exactness_or_pill_or_contiguity_differ() -> None:
    assert len(_tidy([sp("running", 0, 3), sp("running", 3, 6, exact=True)], N)) == 2
    assert len(_tidy([sp("done", 0, 3), sp("done", 3, 6, pill="cancelled")], N)) == 2
    assert len(_tidy([sp("running", 0, 3), sp("running", 4, 6)], N)) == 2  # a gap between them


def test_tidy_drops_empty_spans_and_runs_the_last_to_now() -> None:
    out = _tidy([sp("proposed", 2, 2), sp("waiting", 3, 1), sp("running", 2, 200)], N)
    assert shape(out) == [("running", 2, None, False, "")]  # end past now: open-ended


def test_tidy_sorts_by_start() -> None:
    out = _tidy([sp("done", 5, None), sp("running", 0, 5)], N)
    assert [s.column for s in out] == ["running", "done"]


# -- _event_spans: the pre-dispatch stretch ----------------------------------------------------


def test_event_spans_a_dependency_met_after_dispatch_leaves_no_proposed_time() -> None:
    out = _event_spans([_Mark(at(5), "running")], at(0), True, at(10))
    assert shape(out) == [
        ("waiting", 0, 5, False, ""),  # waiting stops at the dispatch, not at ready
        ("proposed", 5, 5, False, ""),  # empty: _tidy drops it
        ("running", 5, None, False, ""),
    ]
    assert [s.column for s in _tidy(out, N)] == ["waiting", "running"]


def test_event_spans_a_dependency_met_before_dispatch_waits_then_proposes() -> None:
    out = _event_spans([_Mark(at(9), "running")], at(0), True, at(4))
    assert shape(out)[:2] == [("waiting", 0, 4, False, ""), ("proposed", 4, 9, False, "")]


def test_event_spans_a_dependency_met_before_the_sighting_never_waits() -> None:
    out = _event_spans([_Mark(at(9), "running")], at(2), True, at(1))
    assert shape(out)[0] == ("proposed", 2, 9, False, "")


def test_event_spans_a_dependency_never_met_waits_until_dispatch_or_forever() -> None:
    dispatched = _event_spans([_Mark(at(5), "running")], at(0), True, None)
    assert shape(dispatched)[:2] == [("waiting", 0, 5, False, ""), ("proposed", 5, 5, False, "")]
    forever = _event_spans([], at(0), True, None)
    assert shape(forever) == [("waiting", 0, None, False, "")]


def test_an_after_naming_an_unknown_batch_does_not_make_the_batch_wait() -> None:
    f, jd = world([batch("a", [1], after=["ghost"], events=[dispatch("a", 5)])])
    assert cols(spans(f, jd, snaps=[(at(0), take_snapshot(f, jd, acceptance=None))])) == [
        "proposed",
        "running",
    ]


# -- the contract of batch_spans ---------------------------------------------------------------


def test_every_batch_has_sorted_contiguous_spans_and_only_the_last_runs_to_now() -> None:
    """The contract: sorted by start, each span begins where the one before ends (no gap, no
    overlap, no empty span) and only the last has end None. A ledger that begins after the
    batch's first sighting keeps this too; one that begins *before* it opens the board with the
    ledger's first interval, so there is still no gap."""
    merged = pr(10, "feat/batch-m", state="MERGED", created_at=iso(1), merged_at=iso(5))
    closed = pr(11, "feat/batch-x", state="CLOSED", created_at=iso(2))
    f, jd = world(
        [
            batch("m", [1], events=[dispatch("m", 0), post_merge(9), closeout(12)]),
            batch("o", [2]),
            batch("a", [3], after=["m", "o"], events=[dispatch("a", 20), cancel(30)]),
            batch("c", [4], events=[dispatch("c", 3), cancel(4), dispatch("c", 6)]),
            batch("x", [5], events=[dispatch("x", 1)]),
            batch("n", [6]),
            batch("l", [7], events=[dispatch("l", 4)]),
        ],
        issues=[
            issue(1, state="closed", prs=[merged]),
            issue(2, state="closed"),
            issue(3),
            issue(4),
            issue(5, prs=[closed]),
            issue(6),
            issue(7),
        ],
    )
    snap = take_snapshot(f, jd, acceptance=None)
    ledger = Ledger(
        batches={
            "l": entry(
                "needs-reviewer",
                9,
                intervals=(interval("running", 2, 6), interval("pr-open", 6, 9)),
            ),
            "c": entry("done", 20, intervals=(interval("running", 3, 8, first=True),)),
        }
    )
    for b in jd.batches:
        out = spans(f, jd, b.id, ledger=ledger, snaps=[(at(1.5), snap)])
        assert out, b.id
        assert list(out) == sorted(out, key=lambda s: s.start), b.id
        for prev, nxt in zip(out, out[1:]):
            assert prev.end == nxt.start, (b.id, prev, nxt)
        assert all(s.end is not None and s.end > s.start for s in out[:-1]), b.id
        assert out[-1].end is None, b.id


# -- replay_data (R5, R8) ---------------------------------------------------------------------


def test_snapshots_given_out_of_order_are_sorted_and_the_panel_gets_the_earlier_as_previous() -> (
    None
):
    f, jd = world([batch("a", [1], events=[dispatch("a", 5)])])
    early = take_snapshot(f, jd, acceptance=None)
    late = take_snapshot(f, jd, acceptance=None)
    assert early is not late
    seen: list[tuple[Snapshot, Snapshot | None]] = []

    def panel(s: Snapshot, previous: Snapshot | None) -> str:
        seen.append((s, previous))
        return "p"

    data = replay_data(f, jd, Ledger(), [(at(3), late), (at(2), early)], NOW, panel=panel)
    assert [x["at"] for x in data["snapshots"]] == [
        iso(2).replace("+00:00", "Z"),
        iso(3).replace("+00:00", "Z"),
    ]
    assert seen[0][0] is early and seen[0][1] is None
    assert seen[1][0] is late and seen[1][1] is early


def test_a_batch_with_no_event_and_no_sighting_appears_at_now() -> None:
    f, jd = world(
        [batch("a", [1], events=[dispatch("a", 5)]), batch("b", [2])],
    )
    data = replay_data(f, jd, Ledger(), [], NOW)
    by_id = {b["id"]: b for b in data["batches"]}
    now_iso = NOW.isoformat().replace("+00:00", "Z")
    assert by_id["b"]["spans"] == [["proposed", now_iso, now_iso, False, ""]]
    assert by_id["b"]["dispatch"] is None
    assert data["start"] == iso(5).replace("+00:00", "Z")  # b did not pull the start forward
