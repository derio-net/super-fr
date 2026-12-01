"""The leftovers gate (spec 2026-12-01-run-leftovers-phase, R1–R5)."""

from __future__ import annotations

import pytest

from fr.journal.model import (
    JournalEntry,
    effective_finding_states,
    leftover_ids,
    resolution_entry,
)


def test_an_empty_journal_folds_to_nothing() -> None:
    assert effective_finding_states([]) == {}


# --- R1: leftover_ids, the one definition ---------------------------------

_T = "2026-12-01T10:00:00Z"


def _finding(fid: str, scope_tag: str | None = None, *, state: str = "open") -> JournalEntry:
    return JournalEntry(
        kind="finding",
        scope="plan",
        id=fid,
        created=_T,
        phase=1,
        title=f"finding {fid}",
        state=state,  # type: ignore[arg-type]
        review_scope=scope_tag,  # type: ignore[arg-type]
    )


def _resolve(
    entries: list[JournalEntry], fid: str, state: str, *, operator: bool = False, **kw: str
) -> JournalEntry:
    target = next(e for e in entries if e.id == fid)
    return resolution_entry(
        target=target,
        scope="plan",
        taken={e.id for e in entries},
        created=_T,
        state=state,
        body="why",
        answered_by="operator" if operator else None,
        **kw,  # type: ignore[arg-type]
    )


def _journal(*specs: tuple[str, str | None, list[tuple[str, bool]]]) -> list[JournalEntry]:
    """Each spec: (id, review_scope tag, [(state, operator), ...] records)."""
    entries: list[JournalEntry] = []
    for fid, tag, records in specs:
        entries.append(_finding(fid, tag))
        for state, operator in records:
            extra = {"tracked_by": "#1"} if state == "deferred" else {}
            entries.append(_resolve(entries, fid, state, operator=operator, **extra))
    return entries


def test_a_reviewer_in_finding_moved_out_of_scope_without_the_operator_is_a_leftover() -> None:
    assert leftover_ids(_journal(("p1-r2", "in", [("out-of-scope", False)]))) == ["p1-r2"]


def test_the_operator_on_the_out_of_scope_record_lets_it_stand() -> None:
    assert leftover_ids(_journal(("p1-r2", "in", [("out-of-scope", True)]))) == []


def test_a_reviewer_out_finding_out_of_scope_is_not_a_leftover() -> None:
    assert leftover_ids(_journal(("p1-r3", "out", [("out-of-scope", False)]))) == []


@pytest.mark.parametrize("tag", [None, "in", "out"])
def test_a_run_authored_note_out_of_scope_is_a_leftover(tag: str | None) -> None:
    assert leftover_ids(_journal(("followup-x", tag, [("out-of-scope", False)]))) == [
        "followup-x"
    ]


@pytest.mark.parametrize("fid", ["d-r1", "s2", "l-tests-r1", "p3a-r1"])
def test_every_reviewer_grammar_tagged_out_is_not_a_leftover(fid: str) -> None:
    assert leftover_ids(_journal((fid, "out", [("out-of-scope", False)]))) == []


@pytest.mark.parametrize("later", ["fixed", "refuted", "deferred"])
def test_a_leftover_later_closed_another_way_is_not_one(later: str) -> None:
    operator = later == "fixed"  # a fix out of out-of-scope needs the operator anyway
    entries = _journal(
        ("p1-r2", "in", [("out-of-scope", False), (later, operator)]),
        ("followup-x", None, [("out-of-scope", False), (later, operator)]),
    )
    assert leftover_ids(entries) == []


def test_an_open_finding_is_not_a_leftover() -> None:
    assert leftover_ids(_journal(("p1-r2", "in", []), ("followup-x", None, []))) == []


def test_the_last_out_of_scope_record_decides() -> None:
    # operator once, then reopened and moved out again without the operator
    entries = _journal(
        ("p1-r2", "in", [("out-of-scope", True), ("open", False), ("out-of-scope", False)])
    )
    assert leftover_ids(entries) == ["p1-r2"]


def test_leftovers_come_in_first_appearance_order() -> None:
    entries = _journal(
        ("followup-b", None, []),
        ("p1-r2", "in", [("out-of-scope", False)]),
    )
    entries.append(_resolve(entries, "followup-b", "out-of-scope"))
    assert leftover_ids(entries) == ["followup-b", "p1-r2"]
