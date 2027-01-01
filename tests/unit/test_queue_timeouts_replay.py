"""The record of confirmed CI timeouts in the merge queue (spec 2026-12-batch-ci-reliability
R11, R12, R15, R19): `replay` folds `queue_timeout` into retries per entry and head (per
version and base for a release), the first ask of each, and holds, from the events alone."""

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


def _runs(run: int, attempt: int, jobs: str, more: tuple[int, ...] = ()) -> list[dict[str, Any]]:
    return [{"run": r, "attempt": attempt, "jobs": [jobs]} for r in (run, *more)]


def _how(held: bool, asked: bool, cause: str, refused: str) -> dict[str, Any]:
    out: dict[str, Any] = {"held": held}
    if held:
        out["cause"] = cause or "spent"
    if asked:
        out["asked"] = True
    if refused:
        out["refused"] = refused
    return out


def timeout(bid: str, run: int, attempt: int, *, head: str = "", held: bool = False,
            asked: bool = False, cause: str = "", refused: str = "", sha: str = "s1",
            at: str = AT, more: tuple[int, ...] = ()) -> dict[str, Any]:  # fmt: skip
    """An entry's `queue_timeout`: a retry, its first ask (*asked*) or its hold (*held*);
    *more* are further runs of the same attempt."""
    return {"kind": "queue_timeout", "at": at, "sha": sha, "entry": {"batch": bid},
            "head": head or f"head-{bid}", "runs": _runs(run, attempt, "test (3)", more),
            **_how(held, asked, cause, refused)}  # fmt: skip


def release_timeout(run: int, attempt: int, *, version: str = "9.6.0", base: str = MAIN,
                    held: bool = False, asked: bool = False, cause: str = "",
                    refused: str = "", at: str = AT) -> dict[str, Any]:  # fmt: skip
    return {"kind": "queue_timeout", "at": at, "sha": "r1", "version": version, "base": base,
            "runs": _runs(run, attempt, "test (4)"),
            **_how(held, asked, cause, refused)}  # fmt: skip


def _rec(*events: dict[str, Any]) -> Any:
    return replay(_record(*events, wave=None))


def test_retries_are_counted_per_entry_and_head_with_when_each_was_recorded() -> None:
    rep = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1),
               timeout("a", 7, 2, at=LATER))  # fmt: skip
    got = rep.timeouts.retries[("a", "head-a")]
    assert got.retries == 2 and sorted(got.seen) == [(7, 1), (7, 2)]
    assert got.seen[(7, 1)].isoformat().startswith("2026-11-20T10:00")


def test_the_same_run_and_attempt_is_counted_once() -> None:
    rep = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1), timeout("a", 7, 1, at=LATER))
    got = rep.timeouts.retries[("a", "head-a")]
    assert got.retries == 1 and list(got.seen) == [(7, 1)]
    assert got.seen[(7, 1)].isoformat().startswith("2026-11-20T10:00")  # the first record stands


def test_one_retry_of_two_runs_counts_once() -> None:
    """p3-r7: the budget counts retries; the run and attempt pairs only recognise one."""
    rep = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1, more=(8,)))
    got = rep.timeouts.retries[("a", "head-a")]
    assert got.retries == 1 and sorted(got.seen) == [(7, 1), (8, 1)]


def test_an_ask_keeps_the_first_requests_time_and_the_latest_answer_and_counts_nothing() -> None:
    """l-errors-r2: the wait runs from the first request; the hold quotes the latest answer."""
    rep = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1),
               timeout("a", 7, 1, asked=True, refused="HTTP 502", at=LATER),
               timeout("a", 7, 1, asked=True, refused="HTTP 403", at=LATEST))  # fmt: skip
    got = rep.timeouts.retries[("a", "head-a")]
    assert got.retries == 1
    when, refused = got.asked[(7, 1)]
    assert when.isoformat().startswith("2026-11-20T10:30") and refused == "HTTP 403"
    accepted = _rec(_open("a"), _built(1, "s1", "a"), timeout("a", 7, 1),
                    timeout("a", 7, 1, asked=True, refused="HTTP 403", at=LATER),
                    timeout("a", 7, 1, asked=True, at=LATEST))  # fmt: skip
    assert accepted.timeouts.retries[("a", "head-a")].asked[(7, 1)][1] == ""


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
    assert rep.timeouts.retries[("a", "head-a")].retries == 1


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


def test_a_held_entry_leaves_the_order_and_its_hold_counts_the_runs_of_ci_it_had() -> None:
    rep = _rec(_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
               timeout("b", 7, 1, sha="s2"), timeout("b", 7, 2, sha="s2"),
               timeout("b", 7, 3, held=True, sha="s2", at=LATER))  # fmt: skip
    hold = rep.timeouts.held["b"]
    assert (hold.event.head, hold.event.sha, hold.attempts) == ("head-b", "s2", 3)
    assert hold.event.cause == "spent"
    assert "b" not in rep.order and "a" in rep.order
    assert "b" not in rep.ejected  # a hold is no ejection: no hand-back is owed


def test_a_spent_hold_counts_its_retries_plus_one_across_a_rebuild() -> None:
    """p3-r9: the attempts are the CI runs that timed out for the head since the last operator
    retry, whatever run or attempt number the rebuilt candidates carry."""
    rep = _rec(_open("b"), _built(1, "s1", "b"), timeout("b", 7, 1),
               _built(1, "s1b", "b", at=LATER), timeout("b", 8, 1, sha="s1b", at=LATER),
               timeout("b", 9, 1, sha="s1b", held=True, at=LATEST))  # fmt: skip
    assert rep.timeouts.held["b"].attempts == 3


def test_a_retry_of_two_runs_is_one_attempt_of_the_candidate() -> None:
    spent = _rec(_open("b"), _built(1, "s1", "b"), timeout("b", 7, 1, more=(8,)),
                 timeout("b", 7, 2, more=(8,)),
                 timeout("b", 7, 3, more=(8,), held=True, at=LATER))  # fmt: skip
    assert spent.timeouts.held["b"].attempts == 3
    unstarted = _rec(_open("b"), _built(1, "s1", "b"), timeout("b", 7, 1, more=(8,)),
                     timeout("b", 7, 1, more=(8,), asked=True),
                     timeout("b", 7, 1, more=(8,), held=True, cause="unstarted",
                             at=LATER))  # fmt: skip
    assert unstarted.timeouts.held["b"].attempts == 1  # the re-run never started


def test_the_count_starts_again_after_an_operator_retry() -> None:
    retry = {"kind": "queue_retry", "at": LATER, "detail": "operator"}
    rep = _rec(_open("b"), _built(1, "s1", "b"), timeout("b", 7, 1), timeout("b", 7, 2),
               retry, timeout("b", 9, 1, sha="s2", at=LATEST),
               timeout("b", 9, 2, sha="s2", held=True, at=LATEST))  # fmt: skip
    assert rep.timeouts.held["b"].attempts == 2


def test_a_held_entry_built_again_at_a_new_head_is_no_longer_held() -> None:
    rep = _rec(_open("b"), _built(1, "s1", "b"), timeout("b", 7, 1, held=True), _end(),
               _open("b", at=LATER), _built(1, "s9", "b", head="head-b2", at=LATER))  # fmt: skip
    assert "b" not in rep.timeouts.held


def test_a_release_is_counted_and_held_by_version_and_base() -> None:
    rep = _rec(release_timeout(9, 1), release_timeout(9, 2, at=LATER),
               release_timeout(9, 3, held=True, at=LATER),
               release_timeout(5, 1, version="9.7.0", base="m2" * 20, at=LATEST))  # fmt: skip
    t = rep.timeouts
    assert t.releases[("9.6.0", MAIN)].retries == 2
    assert t.held_releases[("9.6.0", MAIN)].attempts == 3
    assert t.releases[("9.7.0", "m2" * 20)].retries == 1
    assert ("9.7.0", "m2" * 20) not in t.held_releases


REL = {"kind": "release_train", "at": LATER, "base": MAIN, "slot": 1,
       "release": {"sha": "r1", "kind": "final", "version": "9.6.0"}}  # fmt: skip
FAULT = _end(release_fault="9.6.0", checks=["test"])


def test_a_release_only_train_that_ends_on_its_hold_leaves_the_fault_streak_as_it_was() -> None:
    rep = _rec(_open("a"), _built(1, "s1", "a"), FAULT, REL,
               release_timeout(9, 1, held=True, at=LATER), _end(at=LATER))  # fmt: skip
    assert rep.faults == 1


def test_a_pr_train_with_a_hold_keeps_todays_streak_rule() -> None:
    """p3-r4: only a release-only train ended by its held release is exempt (R19). A PR train
    that holds a PR and lands clears the streak; one at fault counts, also when the driver
    stopped between the hold and the train's end."""
    landed = _rec(_open("a"), _built(1, "s1", "a"), FAULT, _open("a", "b", at=LATER),
                  _built(1, "s2", "a", at=LATER), _built(2, "s3", "b", parent="s2", at=LATER),
                  _land("s2", "a", at=LATER), timeout("b", 7, 3, held=True, sha="s3", at=LATER),
                  _end(at=LATER))  # fmt: skip
    assert landed.faults == 0
    fault = _rec(_open("a"), _built(1, "s1", "a"), FAULT, _open("a", "b", at=LATER),
                 _built(1, "s2", "a", at=LATER), _built(2, "s3", "b", parent="s2", at=LATER),
                 timeout("b", 7, 3, held=True, sha="s3", at=LATER),
                 _end(at=LATEST, release_fault="9.6.0", checks=["test"]))  # fmt: skip
    assert fault.faults == 2


def test_a_release_hold_does_not_carry_into_a_later_train() -> None:
    """The exemption ends with the train its hold ended: a later fault still counts."""
    rep = _rec(REL, release_timeout(9, 3, held=True, at=LATER), _open("a", at=LATEST),
               _built(1, "s1", "a", at=LATEST), FAULT | {"at": LATEST})  # fmt: skip
    assert rep.faults == 1


def test_an_operator_retry_ends_a_held_releases_exemption() -> None:
    """p3-r10: a release held while its end was not recorded (landings paused), then the
    operator's retry: the train's later real fault counts, and a clean end clears."""
    retry = {"kind": "queue_retry", "at": LATER, "detail": "operator"}
    held = (FAULT, REL, release_timeout(9, 3, held=True, at=LATER), retry)
    assert _rec(*held, FAULT | {"at": LATEST}).faults == 2
    assert _rec(*held, _end(at=LATEST)).faults == 0


def test_a_clean_end_still_clears_the_streak() -> None:
    clean = _rec(_open("a"), _built(1, "s1", "a"), FAULT, _open("a", at=LATER),
                 _built(1, "s2", "a", at=LATER), _land("s2", "a", at=LATER),
                 _end(at=LATER))  # fmt: skip
    assert clean.faults == 0
