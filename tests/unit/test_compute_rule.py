"""Who gets how many CPUs now, and why the others wait (spec 2026-12-batch-compute-admission
R5-R8, R10). Pure: the clock, the memory reading and the limits are passed in."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fr.capacity.compute import (
    ComputeLimits,
    compute_queue,
    decide_compute,
    leave,
)
from fr.capacity.compute_config import Budget
from fr.capacity.model import ComputeAsk, ComputeLedger, Unread

T0 = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
CONFIG = Path("/cfg/fr/compute.yaml")
NO_RUNTIME = Unread(reason="docker is not installed")
_ids = iter(f"cpu-{n:016x}" for n in range(1, 10**6))


def _limits(budget: int = 9, share: int = 5, container: int | Unread = NO_RUNTIME) -> ComputeLimits:
    return ComputeLimits(
        budget=Budget(
            budget=budget,
            per_command=share,
            budget_source="test",
            per_command_source="test",
            path=CONFIG,
        ),
        container=container,
    )


def _ask(asked: int, **kw: object) -> ComputeAsk:
    fields: dict[str, object] = {
        "id": next(_ids),
        "command": "pytest",
        "tool": "pytest",
        "directory": "/work/a",
        "key": f"k{asked}",
        "asked": asked,
        "lowerable": True,
        "workers": asked,
    }
    fields.update(kw)
    return ComputeAsk.model_validate(fields)


class Host:
    """A ledger and a clock that the rule is run against."""

    def __init__(self, limits: ComputeLimits | None = None, memory: float | Unread = 0.6) -> None:
        self.ledger = ComputeLedger()
        self.limits = limits or _limits()
        self.memory = memory
        self.now = T0

    def ask(self, ask: ComputeAsk):  # noqa: ANN201
        admission, self.ledger = decide_compute(
            self.ledger, ask, self.limits, self.memory, self.now
        )
        return admission

    def end(self, hold_id: str) -> None:
        self.ledger = self.ledger.model_copy(
            update={"holds": tuple(h for h in self.ledger.holds if h.id != hold_id)}
        )

    def tick(self, **delta: float) -> None:
        self.now += timedelta(**delta)


# -- the host's budget and the share of one command (R5) ------------------------------------


def test_eight_gets_five_then_four_gets_four_then_a_third_waits_for_the_budget() -> None:
    host = Host()
    first = host.ask(_ask(8))
    assert first.state == "granted" and first.hold is not None
    assert (first.hold.asked, first.hold.least, first.hold.granted) == (8, 3, 5)
    second = host.ask(_ask(4))
    assert second.state == "granted" and second.hold is not None and second.hold.granted == 4
    third = host.ask(_ask(4))
    assert third.state == "wait" and third.cause == "budget"
    assert "0 of 9 CPUs are free" in third.reason
    assert sum(h.granted for h in host.ledger.holds) == 9


def test_a_lowerable_count_needs_half_of_what_it_asks_after_the_cut_to_the_share() -> None:
    host = Host()
    host.ask(_ask(5))  # 5 held, 4 free
    assert host.ask(_ask(8)).hold.granted == 4  # type: ignore[union-attr]
    host = Host()
    host.ask(_ask(5))
    host.ask(_ask(2))  # 2 free
    waits = host.ask(_ask(8))  # cut to 5, needs 3
    assert waits.state == "wait" and "needs 3" in waits.reason
    host = Host()
    host.ask(_ask(5))
    host.ask(_ask(2))
    assert host.ask(_ask(3)).hold.granted == 2  # type: ignore[union-attr]


def test_a_fixed_count_is_whole_or_waits() -> None:
    host = Host()
    host.ask(_ask(5))
    host.ask(_ask(1, lowerable=False))
    assert host.ask(_ask(3, lowerable=False)).hold.granted == 3  # type: ignore[union-attr]
    host = Host()
    host.ask(_ask(5))
    host.ask(_ask(1, lowerable=False))
    waits = host.ask(_ask(4, lowerable=False, tool=None, command="mytool"))
    assert waits.state == "wait" and waits.cause == "budget"


def test_min_max_is_set_by_the_caller() -> None:
    host = Host()
    host.ask(_ask(5))
    got = host.ask(_ask(8, least=2))
    assert got.hold is not None and (got.hold.least, got.hold.granted) == (2, 4)


@pytest.mark.parametrize(
    ("ask", "limit", "key"),
    [
        (_ask(6, lowerable=False), "5", "per_command"),
        (_ask(8, least=6), "5", "per_command"),
        (
            _ask(4, lowerable=False, outer_cpus=3, chain=("cpu-00000000000000ff",)),
            "3",
            "FR_COMPUTE_CPUS",
        ),
        (_ask(4, lowerable=False, container=True), "2", "docker info"),
    ],
)
def test_a_least_above_what_a_command_can_ever_get_is_refused_at_once(
    ask: ComputeAsk, limit: str, key: str
) -> None:
    host = Host(_limits(container=2))
    got = host.ask(ask)
    assert got.state == "refused" and got.hold is None
    assert limit in got.reason and key in got.reason
    assert host.ledger == ComputeLedger()


def test_a_lowerable_count_above_the_outer_grant_is_cut_to_it() -> None:
    got = Host().ask(_ask(8, outer_cpus=2, chain=("cpu-00000000000000ff",)))
    assert got.hold is not None and got.hold.granted == 2 and got.hold.parent is None


# -- the queue (R6) ---------------------------------------------------------------------------


def test_the_older_waiter_goes_first_although_a_younger_one_would_fit() -> None:
    host = Host()
    host.ask(_ask(5))
    host.ask(_ask(3))  # 1 free
    old = _ask(4, lowerable=False)
    assert host.ask(old).cause == "budget"
    host.tick(seconds=5)
    young = host.ask(_ask(1))
    assert young.state == "wait" and young.cause == "earlier"
    assert old.id in young.reason
    [(_, cause, _), (_, cause2, _)] = compute_queue(host.ledger, host.limits, host.memory)
    assert (cause, cause2) == ("budget", "earlier")


def test_a_waiter_only_the_container_runtime_holds_back_blocks_no_other() -> None:
    host = Host(_limits(container=2))
    host.ask(_ask(2, container=True))
    boxed = host.ask(_ask(2, container=True))
    assert boxed.cause == "container" and "container runtime" in boxed.reason
    host.tick(seconds=5)
    assert host.ask(_ask(2)).state == "granted"


def test_a_gone_waiter_blocks_nobody_and_its_place_is_taken_back_once_within_10_minutes() -> None:
    host = Host()
    host.ask(_ask(5))
    host.ask(_ask(4))
    gone = _ask(4, key="same")
    host.ask(gone)
    host.tick(minutes=1)
    other = _ask(1)
    assert host.ask(other).cause == "earlier"
    host.ledger = leave(host.ledger, {gone.id}, host.now)
    assert [w.id for w in host.ledger.waiters] == [other.id]
    host.tick(minutes=1)
    assert host.ask(other).cause == "budget"  # the gone one no longer blocks it
    back = _ask(4, key="same")
    host.ask(back)
    assert [w.id for w in host.ledger.waiters] == [back.id, other.id]
    assert host.ledger.waiters[0].since == T0 and host.ledger.left == ()
    # once: leaving again and asking again after 11 minutes starts at the end
    host.ledger = leave(host.ledger, {back.id}, host.now)
    host.tick(minutes=11)
    again = _ask(4, key="same")
    host.ask(again)
    assert [w.id for w in host.ledger.waiters] == [other.id, again.id]
    assert host.ledger.left == ()


# -- memory (R7) ------------------------------------------------------------------------------


def test_low_memory_waits_only_while_another_hold_exists() -> None:
    host = Host(memory=0.1)
    assert host.ask(_ask(2)).state == "granted"
    waits = host.ask(_ask(2))
    assert waits.cause == "memory" and "10%" in waits.reason
    host.ledger = ComputeLedger()
    assert host.ask(_ask(2)).state == "granted"


def test_an_unreadable_memory_holds_nothing_back_and_is_named() -> None:
    host = Host(memory=Unread(reason="sysctl failed"))
    host.ask(_ask(2))
    got = host.ask(_ask(2))
    assert got.state == "granted" and any("sysctl failed" in n for n in got.notes)


# -- nested commands (R8) ---------------------------------------------------------------------


def test_a_nested_request_takes_from_its_outer_grant_and_never_grows_the_host_total() -> None:
    host = Host(memory=0.05)
    outer = host.ask(_ask(4, tool="make", command="make", workers=None)).hold
    assert outer is not None and outer.jobs == 4
    other = _ask(5)
    assert host.ask(other).cause == "memory"  # the outer holds
    host.memory = 0.6
    assert host.ask(other).state == "granted"  # 5 + 4 = 9 held
    inner = host.ask(_ask(8, chain=(outer.id,), outer_cpus=4))
    assert inner.hold is not None and inner.hold.parent == outer.id
    assert inner.hold.granted == 1  # make's own 4 jobs fill the grant: 4 - 4 + 1
    top = [h for h in host.ledger.holds if h.parent is None]
    assert sum(h.granted for h in top) == 9


def test_inside_a_grant_a_lowerable_count_needs_one_and_waits_there_when_none_is_free() -> None:
    host = Host(memory=0.05)
    outer = host.ask(_ask(4, lowerable=False, tool=None, command="sh", workers=1)).hold
    assert outer is not None and outer.jobs == 1
    a = host.ask(_ask(3, chain=(outer.id,)))
    assert a.hold is not None and a.hold.granted == 3
    b = host.ask(_ask(3, chain=(outer.id,)))
    assert b.hold is not None and b.hold.granted == 1  # needs only 1 inside a grant
    c = host.ask(_ask(1, chain=(outer.id,)))
    assert c.state == "wait" and c.cause == "outer" and outer.id in c.reason
    fixed = host.ask(_ask(5, lowerable=False, chain=(outer.id,)))
    assert fixed.state == "refused" and "4" in fixed.reason


def test_the_last_id_of_the_chain_in_the_file_is_the_outer_hold() -> None:
    host = Host()
    outer = host.ask(_ask(4, lowerable=False, workers=1)).hold
    assert outer is not None
    got = host.ask(_ask(2, chain=("cpu-00000000000000aa", outer.id, "cpu-00000000000000bb")))
    assert got.hold is not None and got.hold.parent == outer.id


def test_an_own_claim_of_the_same_tool_takes_the_whole_grant_a_second_live_one_does_not() -> None:
    host = Host()
    outer = host.ask(_ask(5)).hold  # pytest -n 5: 5 jobs
    assert outer is not None and outer.jobs == 5
    own = host.ask(_ask(5, chain=(outer.id,), own=True))
    assert own.hold is not None and own.hold.granted == 5 and own.hold.own
    second = host.ask(_ask(5, chain=(outer.id,), own=True))
    assert second.state == "wait" and second.cause == "outer"
    # a pytest that one of its tests starts is nested in the own claim, whose 5 workers count
    inner = host.ask(_ask(8, chain=(outer.id, own.hold.id)))
    assert inner.hold is not None and inner.hold.granted == 1


def test_an_own_claim_of_another_tool_counts_the_outer_jobs() -> None:
    host = Host()
    outer = host.ask(_ask(4, tool="make", command="make")).hold
    assert outer is not None
    got = host.ask(_ask(4, chain=(outer.id,), own=True))
    assert got.hold is not None and got.hold.granted == 1


# -- what holds always: a property over random sequences --------------------------------------


def _check(ledger: ComputeLedger, budget: int) -> None:
    top = [h for h in ledger.holds if h.parent is None]
    assert sum(h.granted for h in top) <= budget
    by_id = {h.id: h for h in ledger.holds}
    for parent in ledger.holds:
        children = [h for h in ledger.holds if h.parent == parent.id]
        assert sum(c.granted for c in children) <= parent.granted
    for h in ledger.holds:
        assert h.parent is None or h.parent in by_id


@pytest.mark.parametrize("seed", range(40))
def test_random_asks_and_ends_never_exceed_a_budget_and_every_waiter_is_granted_in_the_end(
    seed: int,
) -> None:
    rnd = random.Random(seed)
    host = Host(_limits(budget=rnd.randint(1, 12), share=1))
    host.limits = _limits(
        budget=host.limits.budget.budget,
        share=rnd.randint(1, host.limits.budget.budget),
        container=rnd.choice([NO_RUNTIME, 3]),
    )
    waiting: list[ComputeAsk] = []
    for _ in range(60):
        host.tick(seconds=rnd.randint(1, 30))
        roll = rnd.random()
        holds = host.ledger.holds
        if roll < 0.45:
            parent = rnd.choice(holds) if holds and rnd.random() < 0.4 else None
            chain = (parent.id,) if parent else ()
            fixed = rnd.random() < 0.3
            ask = _ask(
                rnd.randint(1, 10),
                lowerable=not fixed,
                chain=chain,
                outer_cpus=parent.granted if parent else None,
                container=rnd.random() < 0.2,
                own=rnd.random() < 0.2,
                workers=rnd.choice([1, None, 4]),
                key=f"k{rnd.randint(0, 5)}",
            )
            if host.ask(ask).state == "wait":
                waiting.append(ask)
        elif roll < 0.75 and waiting:
            ask = rnd.choice(waiting)
            if host.ask(ask).state != "wait":
                waiting.remove(ask)
        elif holds:
            leaf = [h for h in holds if not any(c.parent == h.id for c in holds)]
            host.end(rnd.choice(leaf).id)
        _check(host.ledger, host.limits.budget.budget)
    # every holder ends: each waiter is granted in the end, asking in turn
    for _ in range(len(waiting) * 4 + 4):
        for hold in list(host.ledger.holds):
            if not any(c.parent == hold.id for c in host.ledger.holds):
                host.end(hold.id)
        for ask in list(waiting):
            got = host.ask(ask)
            if got.state != "wait":
                waiting.remove(ask)
            _check(host.ledger, host.limits.budget.budget)
    assert waiting == []
