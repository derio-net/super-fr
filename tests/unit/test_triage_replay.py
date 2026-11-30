"""The board replay's data (spec 2026-11-30-history-page-ux R4, R5, R5a, R7, R8, §C)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fr.triage.dwell import Entry, Interval, Ledger
from fr.triage.model import Facts, Judgements
from fr.triage.replay import Span, batch_spans, replay_data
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
