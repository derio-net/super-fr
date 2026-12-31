"""The record of confirmed CI timeouts in the merge queue (spec 2026-12-batch-ci-reliability
R11, R12, R15, R19): `replay` folds `queue_timeout` into retries per entry and head (per
version and base for a release) and holds, from the events alone."""

from __future__ import annotations

from typing import Any

import pytest
from fr.triage.wave_queue import replay

from tests.unit.test_wave_queue_planner import AT, MAIN, _built, _land, _record

LATER = "2026-11-20T10:30:00Z"
LATEST = "2026-11-20T11:00:00Z"


def _open(*bids: str, base: str = MAIN, at: str = AT) -> dict[str, Any]:
    return {"kind": "train_open", "at": at, "base": base,
            "members": [{"batch": b} for b in bids]}  # fmt: skip


def _end(at: str = AT, **kw: Any) -> dict[str, Any]:
    return {"kind": "train_end", "at": at, **kw}


def timeout(bid: str, run: int, attempt: int, *, head: str = "", held: bool = False,
            sha: str = "s1", at: str = AT) -> dict[str, Any]:  # fmt: skip
    return {"kind": "queue_timeout", "at": at, "sha": sha, "entry": {"batch": bid},
            "head": head or f"head-{bid}", "held": held,
            "runs": [{"run": run, "attempt": attempt, "jobs": ["test (3)"]}]}  # fmt: skip


def release_timeout(run: int, attempt: int, *, version: str = "9.6.0", base: str = MAIN,
                    held: bool = False, at: str = AT) -> dict[str, Any]:  # fmt: skip
    return {
        "kind": "queue_timeout",
        "at": at,
        "sha": "r1",
        "version": version,
        "base": base,
        "held": held,
        "runs": [{"run": run, "attempt": attempt, "jobs": ["test (4)"]}],
    }


def _rec(*events: dict[str, Any]) -> Any:
    return replay(_record(*events, wave=None))


def test_retries_are_counted_per_entry_and_head_with_when_each_was_recorded() -> None:
    rep = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1),
               timeout("a", 7, 2, at=LATER))  # fmt: skip
    got = rep.timeouts.retries[("a", "head-a")]
    assert sorted(got) == [(7, 1), (7, 2)]
    assert got[(7, 1)].isoformat().startswith("2026-11-20T10:00")


def test_the_same_run_and_attempt_is_counted_once() -> None:
    rep = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1), timeout("a", 7, 1, at=LATER))
    got = rep.timeouts.retries[("a", "head-a")]
    assert list(got) == [(7, 1)]
    assert got[(7, 1)].isoformat().startswith("2026-11-20T10:00")  # the first record stands


@pytest.mark.parametrize(
    "between",
    [
        [_open("a", at=LATER)],  # a new train
        [_built(1, "s1b", "a", at=LATER)],  # a rebuild
        [{"kind": "queue_slot_lost", "at": LATER, "slot": 1, "sha": "s1", "found": None}],
        [_end(at=LATER), _open("a", base="m2", at=LATER)],  # main moved
    ],
)
def test_the_count_survives_a_new_train_a_rebuild_and_a_lost_slot(between: list[Any]) -> None:
    rep = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1), *between)
    assert list(rep.timeouts.retries[("a", "head-a")]) == [(7, 1)]


def test_a_new_head_starts_at_zero() -> None:
    rep = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1))
    assert ("a", "head-a2") not in rep.timeouts.retries


def test_queue_retry_clears_counts_and_holds() -> None:
    retry = {"kind": "queue_retry", "at": LATEST, "detail": "operator"}
    rep = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1), timeout("a", 7, 2),
               timeout("a", 7, 3, held=True, at=LATER), _end(at=LATER),
               release_timeout(9, 1, held=True, at=LATER), retry)  # fmt: skip
    t = rep.timeouts
    assert (t.retries, t.held, t.releases, t.held_releases) == ({}, {}, {}, {})


def test_a_held_entry_leaves_the_order_and_its_hold_counts_its_attempts() -> None:
    rep = _rec(_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
               timeout("b", 7, 1, sha="s2"), timeout("b", 7, 2, sha="s2"),
               timeout("b", 7, 3, held=True, sha="s2", at=LATER))  # fmt: skip
    hold = rep.timeouts.held["b"]
    assert (hold.event.head, hold.event.sha, hold.attempts) == ("head-b", "s2", 3)
    assert "b" not in rep.order and "a" in rep.order
    assert "b" not in rep.ejected  # a hold is no ejection: no hand-back is owed


def test_a_held_entry_built_again_at_a_new_head_is_no_longer_held() -> None:
    rep = _rec(_open("b"), _built(1, "s1", "b"), timeout("b", 7, 1, held=True), _end(),
               _open("b", at=LATER), _built(1, "s9", "b", head="head-b2", at=LATER))  # fmt: skip
    assert "b" not in rep.timeouts.held


def test_a_release_is_counted_and_held_by_version_and_base() -> None:
    rep = _rec(release_timeout(9, 1), release_timeout(9, 2, at=LATER),
               release_timeout(9, 3, held=True, at=LATER),
               release_timeout(5, 1, version="9.7.0", base="m2" * 20, at=LATEST))  # fmt: skip
    t = rep.timeouts
    assert sorted(t.releases[("9.6.0", MAIN)]) == [(9, 1), (9, 2)]
    assert t.held_releases[("9.6.0", MAIN)].attempts == 3
    assert list(t.releases[("9.7.0", "m2" * 20)]) == [(5, 1)]
    assert ("9.7.0", "m2" * 20) not in t.held_releases


def test_a_train_that_ends_on_a_hold_leaves_the_fault_streak_as_it_was() -> None:
    fault = _end(release_fault="9.6.0", checks=["test"])
    rel = {"kind": "release_train", "at": LATER, "base": MAIN, "slot": 1,
           "release": {"sha": "r1", "kind": "final", "version": "9.6.0"}}  # fmt: skip
    rep = _rec(_open("a"), _built(1, "s1", "a"), fault, rel,
               release_timeout(9, 1, held=True, at=LATER), _end(at=LATER))  # fmt: skip
    assert rep.faults == 1
    clean = _rec(_open("a"), _built(1, "s1", "a"), fault, _open("a", at=LATER),
                 _built(1, "s2", "a", at=LATER), _land("s2", "a", at=LATER),
                 _end(at=LATER))  # fmt: skip
    assert clean.faults == 0  # a clean end still clears it
