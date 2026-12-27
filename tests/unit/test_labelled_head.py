"""`fr.triage.labelled_head.first_head`: every reason it refuses to record an approval, by
name (spec 2026-12-07-gates-and-queue R33; lens l-tests-r4), and the two it records."""

from __future__ import annotations

from typing import Any

import pytest
from fr.ghclient import HeadChange
from fr.triage.labelled_head import MOVED_WHY, RELABEL, Labelled, Refused, first_head

LABEL = "approved-fr"
AT = "2026-12-01T10:00:00Z"
EVENTS = [{"event": "labeled", "label": LABEL, "actor": "op", "created_at": AT}]
A, B = "a" * 40, "b" * 40


def _push(at: str, before: str, after: str, forced: bool = False) -> HeadChange:
    return HeadChange(at, before, after, forced)


class Reader:
    """The settle functions' patch-id reader: an id per head, and the succession verdict."""

    def __init__(self, ids: dict[str, str | None], clean: bool | None = True) -> None:
        self.ids, self.clean = ids, clean

    def __call__(self, pr: int, head: str) -> str | None:
        return self.ids.get(head)

    def clean_since(self, pr: int, approved: str, head: str) -> bool | None:
        return self.clean


BEFORE = _push("2026-12-01T09:00:00Z", "", A)
MOVED = _push("2026-12-01T11:00:00Z", A, B)


def _first(
    changes: list[HeadChange] | None = None,
    *,
    events: list[dict[str, Any]] | None = None,
    live: str = B,
    live_id: str | None = "p",
    reader: Any = None,
) -> Labelled | Refused:
    changes = [BEFORE, MOVED] if changes is None else changes
    return first_head(EVENTS if events is None else events, changes, LABEL, live, live_id,
                      reader, 7)  # fmt: skip


@pytest.mark.parametrize(
    ("got", "why"),
    [
        (lambda: first_head(EVENTS, None, LABEL, A, "p", None, 7), "keeps no push record"),
        (lambda: _first(events=[{**EVENTS[0], "created_at": "not a time"}]),
         "the time the label was added could not be read ('not a time')"),
        (lambda: _first(events=[{**EVENTS[0], "created_at": "2026-12-01T10:00:00"}]),
         "the time the label was added could not be read"),  # naive: no zone
        (lambda: _first([_push("yesterday", "", A)], live=A),
         "a push time could not be read ('yesterday')"),
        (lambda: _first([_push(AT, "", A)], live=A), "a push and the label share the time"),
        (lambda: _first([MOVED]), "no push before the label is recorded"),
        (lambda: _first([BEFORE], live=B), "does not end at the live head"),
        (lambda: _first(reader=None), f"{MOVED_WHY}, and no patch-id reader is available"),
        (lambda: _first([BEFORE, MOVED._replace(forced=True)], reader=Reader({A: "p"})),
         f"{MOVED_WHY}: it was force-pushed; {RELABEL}"),
        (lambda: _first(reader=Reader({A: None})), f"the patch-id of {A[:12]} could not be read"),
        (lambda: _first(live_id=None, reader=Reader({A: "p"})),
         f"the patch-id of {B[:12]} could not be read"),
        (lambda: _first(reader=Reader({A: "other"})), f"{MOVED_WHY}: the diff changed"),
        (lambda: _first(reader=Reader({A: "p"}, clean=None)),
         f"git could not tell how {B[:12]} follows {A[:12]}"),
        (lambda: _first(reader=Reader({A: "p"}, clean=False)),
         f"{MOVED_WHY}: it is not a clean succession"),
    ],
)  # fmt: skip
def test_each_refusal_names_its_reason(got: Any, why: str) -> None:
    verdict = got()
    assert isinstance(verdict, Refused), verdict
    assert why in verdict.why


def test_a_refusal_says_whether_the_diff_changed_or_cannot_be_told() -> None:
    ids = Reader({A: "p"})
    changed = [
        _first(reader=Reader({A: "other"})),
        _first([BEFORE, MOVED._replace(forced=True)], reader=ids),
        _first(reader=Reader({A: "p"}, clean=False)),
    ]
    untold = [
        first_head(EVENTS, None, LABEL, A, "p", None, 7),
        _first([_push(AT, "", A)], live=A),
        _first([MOVED]),
        _first([BEFORE], live=B),
        _first(reader=None),
        _first(reader=Reader({A: None})),
        _first(live_id=None, reader=ids),
        _first(reader=Reader({A: "p"}, clean=None)),
    ]
    assert [r.moved for r in changed if isinstance(r, Refused)] == [True] * 3
    assert [r.moved for r in untold if isinstance(r, Refused)] == [False] * 8


def test_the_labelled_head_is_recorded_when_the_order_is_told() -> None:
    assert _first([BEFORE], live=A) == Labelled(A, "p")
    assert _first(reader=Reader({A: "p"})) == Labelled(A, "p")  # a clean move since
