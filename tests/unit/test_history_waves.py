"""The finished-waves table's figures (spec 2026-11-30-history-page-ux R2, R5a)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fr.triage.history_waves import batch_end, batch_wall, wave_rows
from fr.triage.model import Batch, Facts, Judgements
from fr.triage.views import batch_stages, cancelled_waves, finished_waves
from fr.triage.wave_report import PrReport, WaveReport

from tests.unit.triage_board_fixtures import batch, facts, issue, j, judgements, pr

T = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
MERGED_AT = "2026-10-01T12:00:00Z"


def _at(hours: float) -> str:
    return (T + timedelta(hours=hours)).isoformat()


def _dispatch(bid: str, hours: float = 0) -> dict[str, Any]:
    return {
        "kind": "dispatch",
        "at": _at(hours),
        "runner": "fake",
        "handle": "h",
        "branch": f"feat/batch-{bid}",
    }


def _cancel(hours: float) -> dict[str, Any]:
    return {"kind": "cancel", "at": _at(hours), "reason": "no"}


def _post_merge(hours: float) -> dict[str, Any]:
    return {"kind": "post_merge", "at": _at(hours)}


def _world(batches: list[dict[str, Any]], **kw: Any) -> tuple[Facts, Judgements]:
    n = len(batches)
    f = facts(kw.pop("issues", [issue(i + 1) for i in range(n)]), **kw)
    return f, judgements({f"widgets#{i + 1}": j() for i in range(n)}, batches)


def _the(jd: Judgements, bid: str) -> Batch:
    return next(b for b in jd.batches if b.id == bid)


def _merged_world(events: list[dict[str, Any]], merged_at: str | None = MERGED_AT):  # type: ignore[no-untyped-def]
    merged = pr(
        10, "feat/batch-a", state="MERGED", **({"merged_at": merged_at} if merged_at else {})
    )
    return _world(
        [batch("a", [1], wave=1, events=events)],
        issues=[issue(1, state="closed", prs=[merged])],
    )


def test_the_module_imports_and_a_judgement_with_no_batches_has_no_rows() -> None:
    assert wave_rows(facts([]), judgements({}, []), reports=(), finished=frozenset()) == []


def test_batch_end_of_a_merged_batch_is_its_pr_merged_at() -> None:
    f, jd = _merged_world([_dispatch("a"), _post_merge(9)])
    end = batch_end(_the(jd, "a"), f)
    assert end is not None and not end.approximate
    assert end.at == datetime(2026, 10, 1, 12, 0, tzinfo=UTC)


def test_batch_end_falls_back_to_post_merge() -> None:
    f, jd = _merged_world([_dispatch("a"), _post_merge(5)], merged_at=None)
    end = batch_end(_the(jd, "a"), f)
    assert end is not None and not end.approximate and end.at == T + timedelta(hours=5)


def test_batch_end_of_a_cancelled_batch_is_its_cancel() -> None:
    f, jd = _world([batch("a", [1], wave=1, events=[_dispatch("a"), _cancel(3)])])
    end = batch_end(_the(jd, "a"), f)
    assert end is not None and not end.approximate and end.at == T + timedelta(hours=3)


def test_batch_end_of_abandoned_obsolete_and_left_scope_is_the_last_event_approximate() -> None:
    closed = pr(10, "feat/batch-a", state="CLOSED")
    f, jd = _world(
        [batch("a", [1], wave=1, events=[_dispatch("a"), _post_merge(4)])],
        issues=[issue(1, prs=[closed])],
    )
    assert batch_stages(f, jd)["a"] == "abandoned"
    end = batch_end(_the(jd, "a"), f)
    assert end is not None and end.approximate and end.at == T + timedelta(hours=4)
    # left scope: the batch's repo is not among the facts' repos
    f2 = f.model_copy(update={"repos": ["other/repo"]})
    left = batch_end(_the(jd, "a"), f2)
    assert batch_stages(f2, jd)["a"] == "left-scope"
    assert left is not None and left.approximate
    # obsolete: no events, every member closed
    f3, jd3 = _world([batch("o", [1], wave=1)], issues=[issue(1, state="closed")])
    assert batch_stages(f3, jd3)["o"] == "obsolete"
    assert batch_end(_the(jd3, "o"), f3) is None


def test_a_batch_with_no_end_has_none() -> None:
    f, jd = _world([batch("a", [1], wave=1, events=[_dispatch("a")])])
    assert batch_end(_the(jd, "a"), f) is None


def test_batch_wall_runs_from_first_dispatch_to_the_earlier_of_at_and_end() -> None:
    f, jd = _world([batch("a", [1], wave=1, events=[_dispatch("a", 1), _cancel(5)])])
    b = _the(jd, "a")
    assert batch_wall(b, f, T + timedelta(hours=3)) == (timedelta(hours=2), False)
    assert batch_wall(b, f, T + timedelta(hours=9)) == (timedelta(hours=4), False)


def test_batch_wall_before_dispatch_is_none() -> None:
    f, jd = _world([batch("a", [1], wave=1, events=[_dispatch("a", 2)])])
    assert batch_wall(_the(jd, "a"), f, T) is None
    f2, jd2 = _world([batch("p", [1], wave=1)])
    assert batch_wall(_the(jd2, "p"), f2, T) is None


def _report(*prs: tuple[str, int]) -> WaveReport:
    """A queue report: a record names no wave (gates-and-queue R34), so a wave's CI cycles
    are those of the PRs that are its member batches."""
    return WaveReport(
        "example-org/widgets", None, tuple(PrReport(k, "landed", cycles=c) for k, c in prs)
    )


def _two_waves() -> tuple[Facts, Judgements]:
    merged = pr(10, "feat/batch-m", state="MERGED", merged_at=MERGED_AT)
    partial = pr(11, "feat/batch-p", state="MERGED", merged_at="2026-10-01T14:00:00Z")
    f = facts(
        [
            issue(1, state="closed", prs=[merged]),
            issue(2, prs=[partial]),
            issue(3),
            issue(4),
            issue(5),
        ]
    )
    jd = judgements(
        {f"widgets#{n}": j() for n in range(1, 6)},
        [
            batch("m", [1], wave=1, events=[_dispatch("m"), _post_merge(2)]),
            batch("p", [2], wave=1, events=[_dispatch("p", 1)]),
            batch("c", [3], wave=2, events=[_dispatch("c", 1), _cancel(4)]),
            batch("d", [4], wave=2, events=[_dispatch("d", 2), _cancel(3)]),
            batch("live", [5], wave=3, events=[_dispatch("live")]),
        ],
    )
    return f, jd


def test_wave_rows_counts_merged_partial_cancelled_and_other_and_sums_cycles() -> None:
    f, jd = _two_waves()
    stages = batch_stages(f, jd)
    assert stages["m"] == "merged" and stages["p"] == "partial" and stages["c"] == "cancelled"
    # waves 1 is not terminal in the events sense: finish it by the caller's say-so
    report = _report(("m", 2), ("p", 3), ("live", 7))  # one record, two waves' PRs
    rows = wave_rows(f, jd, [report], finished=frozenset({"1", "2"}))
    assert [r.wave for r in rows] == ["1", "2"]
    one, two = rows
    assert (one.merged, one.cancelled_count, one.other) == (2, 0, 0)
    assert one.cycles == 5 and two.cycles is None
    assert (two.merged, two.cancelled_count, two.other) == (0, 2, 0)
    assert one.first_dispatch == T and two.first_dispatch == T + timedelta(hours=1)
    assert two.end is not None and two.end.at == T + timedelta(hours=4)
    assert two.cancelled and not one.cancelled
    assert "2" in cancelled_waves(jd.batches, stages)
    assert "3" not in {r.wave for r in rows}
    assert finished_waves(jd.batches, stages) == frozenset({"2"})


def test_the_longest_batch_ignores_a_batch_with_no_end() -> None:
    f, jd = _two_waves()
    f = f.model_copy(update={"repos": [*f.repos]})
    jd2 = judgements(
        {f"widgets#{n}": j() for n in range(1, 6)},
        [
            batch("x", [3], wave=2, events=[_dispatch("x"), _cancel(1)]),
            batch("y", [4], wave=2, events=[_dispatch("y", 0.5), _cancel(4)]),
            batch("open", [5], wave=2, events=[_dispatch("open")]),
        ],
    )
    (row,) = wave_rows(f, jd2, (), finished=frozenset({"2"}))
    assert row.longest == ("y", timedelta(hours=3.5), False)


def test_an_approximate_end_marks_the_row() -> None:
    closed = pr(10, "feat/batch-a", state="CLOSED")
    f, jd = _world(
        [batch("a", [1], wave=1, events=[_dispatch("a"), _post_merge(4)])],
        issues=[issue(1, prs=[closed])],
    )
    (row,) = wave_rows(f, jd, (), finished=frozenset({"1"}))
    assert row.other == 1 and row.end is not None and row.end.approximate
    assert row.longest == ("a", timedelta(hours=4), True)


def test_wave_rows_longest_is_batch_wall_at_the_batch_end() -> None:
    """One definition of wall time (R5a): the waves table's longest batch is `batch_wall`
    evaluated at that batch's end."""
    import inspect

    import fr.triage.history_waves as hw

    assert "batch_wall(" in inspect.getsource(hw._wave_row)
