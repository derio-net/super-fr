"""A close-out ended with no PR whose session opened one later (spec
2026-12-01-restart-fresh-sessions R7-R9): adopted when it is the only close-out of its
batches, a Need naming both when another one is open or merged. Pure: the tests hand-build
the `Snapshot`."""

from __future__ import annotations

from dataclasses import replace

from fr.triage.closeout_revive import revived_actions

from tests.unit.test_triage_batch_drive import REPO
from tests.unit.test_triage_collected_closeout_drive import (
    DAY,
    FIRST,
    ITEM,
    _landed,
    _marker,
    _shared,
)

SECOND = f"chore/closeout-{DAY}-2"
ITEM2 = f"{REPO}/run/closeout-{DAY}-2"


def _late() -> object:
    """The PR the abandoned close-out's session opened later, on its own branch."""
    return replace(_shared(), number=901)


def _revived(**kw: object) -> object:
    return _marker(planned=["a"], closed=True, **kw)


def test_a_revived_closeout_alone_is_adopted_and_its_repo_starts_nothing() -> None:
    snap = _landed("a", closeouts=(_revived(),), collected_revived={ITEM: _late()})
    actions, repos = revived_actions(snap)
    (adopt,) = actions
    assert adopt.kind == "closeout-adopt" and adopt.key == ITEM and adopt.pr == 901
    assert "#901" in adopt.detail and FIRST in adopt.detail
    assert f"fr triage batch closeout --branch {FIRST} --yes" in adopt.detail
    assert repos == frozenset({REPO})


def test_a_revived_closeout_sharing_a_batch_with_an_open_one_is_a_duplicate_need() -> None:
    other = _marker(planned=["a"]).model_copy(update={"item": ITEM2, "branch": SECOND})
    snap = _landed("a", closeouts=(_revived(), other), collected_revived={ITEM: _late()})
    actions, repos = revived_actions(snap)
    (dup,) = actions
    assert dup.kind == "closeout-duplicate" and dup.pr == 901
    assert FIRST in dup.detail and SECOND in dup.detail
    assert ITEM in dup.detail and ITEM2 in dup.detail
    assert repos == frozenset()
    # said once: the same duplicate already warned plans nothing
    again = _landed(
        "a", closeouts=(_revived(), other), collected_revived={ITEM: _late()},
        warned=frozenset({dup.head}),
    )  # fmt: skip
    assert revived_actions(again) == ([], frozenset())


def test_a_merged_closeout_of_the_same_batch_makes_it_a_duplicate_too() -> None:
    merged = _marker(planned=["a"], pr=900, merged=True).model_copy(
        update={"item": ITEM2, "branch": SECOND}
    )
    snap = _landed("a", closeouts=(_revived(), merged), collected_revived={ITEM: _late()})
    ((dup,), _) = revived_actions(snap)
    assert dup.kind == "closeout-duplicate"


def test_a_closed_closeout_of_the_same_batch_does_not_make_it_a_duplicate() -> None:
    ended = _marker(planned=["a"], pr=899, closed=True).model_copy(
        update={"item": ITEM2, "branch": SECOND}
    )
    snap = _landed("a", closeouts=(_revived(), ended), collected_revived={ITEM: _late()})
    ((adopt,), _) = revived_actions(snap)
    assert adopt.kind == "closeout-adopt"


def test_no_revived_marker_plans_nothing() -> None:
    assert revived_actions(_landed("a", closeouts=(_revived(),))) == ([], frozenset())
