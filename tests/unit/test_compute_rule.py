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
    parent_of,
)
from fr.capacity.compute_config import Budget
from fr.capacity.model import ComputeAsk, ComputeLedger, ComputeWaiter, Hold, Unread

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
        self.asked_at: dict[str, datetime] = {}
        self.chains: dict[str, tuple[str, ...]] = {}

    def ask(self, ask: ComputeAsk):  # noqa: ANN201
        admission, self.ledger = decide_compute(
            self.ledger, ask, self.limits, self.memory, self.now
        )
        if admission.hold is not None:
            self.chains[ask.id] = ask.chain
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


def test_a_waiter_that_can_no_longer_be_granted_is_refused_and_leaves_the_queue() -> None:
    host = Host()
    host.ask(_ask(5))
    waiter = _ask(5, lowerable=False)
    assert host.ask(waiter).state == "wait"
    host.limits = _limits(share=4)  # the operator lowered `per_command`
    assert host.ask(waiter).state == "refused"
    assert host.ledger.waiters == ()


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
    # still its own just before the 10 minutes are over
    host.ledger = leave(host.ledger, {back.id}, host.now)
    host.tick(minutes=9, seconds=59)
    back = _ask(4, key="same")
    host.ask(back)
    assert host.ledger.waiters[0].id == back.id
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


def test_low_memory_lets_only_the_oldest_waiter_start_once_no_hold_is_left() -> None:
    host = Host(memory=0.1)
    first = host.ask(_ask(2)).hold
    assert first is not None
    older = _ask(2)
    assert host.ask(older).cause == "memory"
    host.end(first.id)
    host.tick(seconds=5)
    assert host.ask(_ask(2)).cause == "memory"  # the older one starts, and then holds CPUs
    assert host.ask(older).state == "granted"


def test_an_unreadable_container_runtime_is_named_to_a_container_command_alone() -> None:
    host = Host()
    assert any("docker is not installed" in n for n in host.ask(_ask(2, container=True)).notes)
    assert host.ask(_ask(2)).notes == ()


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


def test_an_outer_command_whose_count_was_lowered_runs_as_many_workers_as_it_was_granted() -> None:
    """l-tests-r3: `pytest -n 8` lowered to 5 leaves the CPU of the worker it runs in."""
    host = Host()
    outer = host.ask(_ask(8)).hold
    assert outer is not None and (outer.granted, outer.jobs) == (5, 5)
    inner = host.ask(_ask(1, lowerable=False, tool="make", chain=(outer.id,)))
    assert inner.hold is not None and inner.hold.granted == 1, inner.reason


def _queued(host: Host, *asks: ComputeAsk) -> list[object]:
    """What holds each of *asks* back when they wait together, in this order; None: nothing."""
    waiters = [
        ComputeWaiter(**a.model_dump(), since=host.now + timedelta(seconds=n))
        for n, a in enumerate(asks)
    ]
    ledger = host.ledger.model_copy(update={"waiters": tuple(waiters)})
    return [cause for _, cause, _ in compute_queue(ledger, host.limits, host.memory)]


def test_waiters_granted_together_inside_one_make_each_count_the_worker_they_run_in() -> None:
    host = Host()
    make = host.ask(_ask(4, tool="make", command="make", workers=None)).hold
    assert make is not None
    inner = [_ask(1, lowerable=False, chain=(make.id,)) for _ in range(5)]
    assert _queued(host, *inner) == [None] * 4 + ["outer"]


def test_a_waiter_behind_an_own_claim_sees_that_it_took_the_outer_workers() -> None:
    host = Host()
    outer = host.ask(_ask(5)).hold
    assert outer is not None
    own = _ask(2, chain=(outer.id,), own=True)
    beside = _ask(3, lowerable=False, tool="make", chain=(outer.id,))
    assert _queued(host, own, beside) == [None, None]  # 2 and 3 of the 5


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
    inner = host.ask(_ask(8, chain=(outer.id, own.hold.id), own=True))
    assert inner.hold is not None and inner.hold.granted == 1


def test_a_pytest_started_by_a_test_never_takes_the_workers_of_a_suite_that_claims_for_itself() -> (
    None
):
    """A bare `pytest -n 4` whose conftest claims is on the host's budget: its workers are its
    own, so the claiming pytest that one of its tests starts gets the 1 CPU of that test."""
    host = Host()
    suite = host.ask(_ask(4, own=True, workers=None)).hold
    assert suite is not None and suite.granted == suite.jobs == 4 and suite.parent is None
    inner = host.ask(_ask(4, chain=(suite.id,), own=True))
    assert inner.hold is not None and inner.hold.granted == 1


def test_an_own_claim_of_another_tool_counts_the_outer_jobs() -> None:
    host = Host()
    outer = host.ask(_ask(4, tool="make", command="make")).hold
    assert outer is not None
    got = host.ask(_ask(4, chain=(outer.id,), own=True))
    assert got.hold is not None and got.hold.granted == 1


# -- what holds always: a property over random sequences --------------------------------------


def _outermost(host: Host) -> list[Hold]:
    """The holds no live hold of their whole chain runs around."""
    live = {h.id for h in host.ledger.holds}
    return [h for h in host.ledger.holds if not live & set(host.chains.get(h.id, ()))]


def _check(host: Host, budget: int) -> None:
    """All live CPUs, counted at the outermost live hold, never pass the budget, and the
    commands inside one grant never hold more than it together."""
    ledger = host.ledger
    assert sum(h.granted for h in _outermost(host)) <= budget
    assert all(h.jobs <= h.granted for h in ledger.holds)
    for parent in ledger.holds:
        children = [h for h in ledger.holds if h.parent == parent.id]
        assert sum(c.granted for c in children) <= parent.granted


def _check_order(host: Host, granted: ComputeAsk) -> None:
    """No later waiter passes an earlier one of its kind in its pool: one that needs no
    container may pass one that only the runtime holds back, nothing else may."""
    me = next(h for h in host.ledger.holds if h.id == granted.id)
    queue = {
        w.id: (cause, why) for w, cause, why in compute_queue(host.ledger, host.limits, host.memory)
    }
    for older in host.ledger.waiters:
        cause, why = queue[older.id]
        mine = parent_of(older, host.ledger.holds)
        if (mine is not None and mine.id == me.parent or (mine is None and me.parent is None)) and (
            older.container or not granted.container
        ):
            if not granted.container and (cause == "container" or "container runtime" in why):
                continue
            if cause is None or why.startswith("needs "):  # granted too, or never grantable
                continue
            since = granted_since(host, granted)
            assert older.since >= since, f"{granted.id} passed {older.id} ({cause}: {why})"


def granted_since(host: Host, ask: ComputeAsk) -> datetime:
    return host.asked_at.get(ask.id, host.now)


def _check_siblings(host: Host) -> None:
    """R8: the k commands running inside a grant with J jobs of its own may hold the grant
    less J plus k together: a nested waiter of 1 waits for its outer grant only when that is
    used up."""
    taken: set[str | None] = set()  # pools where an earlier waiter takes CPUs on its next ask
    for waiter, cause, _ in compute_queue(host.ledger, host.limits, host.memory):
        parent = parent_of(waiter, host.ledger.holds)
        pool = None if parent is None else parent.id
        if cause is None:
            taken.add(pool)
        if cause != "outer" or parent is None or waiter.least or not waiter.lowerable:
            continue
        if pool in taken:
            continue
        children = [h for h in host.ledger.holds if h.parent == parent.id]
        if any(c.own for c in children):
            continue
        room = min(parent.granted, parent.granted - parent.jobs + len(children) + 1)
        assert sum(c.granted for c in children) >= room, (waiter.id, parent, children)


@pytest.mark.parametrize("seed", range(60))
def test_random_asks_and_ends_never_exceed_a_budget_and_every_waiter_is_granted_in_the_end(
    seed: int,
) -> None:
    rnd = random.Random(seed)
    budget = rnd.randint(1, 12)
    host = Host(
        _limits(
            budget=budget,
            share=rnd.randint(1, budget),
            container=rnd.choice([NO_RUNTIME, 3, 4]),
        )
    )
    waiting: list[ComputeAsk] = []

    def ask(one: ComputeAsk) -> None:
        host.asked_at.setdefault(one.id, host.now)
        got = host.ask(one)
        if got.state == "granted":
            _check_order(host, one)
        if got.state == "wait" and one not in waiting:
            waiting.append(one)
        elif got.state != "wait" and one in waiting:
            waiting.remove(one)

    for _ in range(80):
        host.tick(seconds=rnd.randint(1, 30))
        roll = rnd.random()
        holds = host.ledger.holds
        if roll < 0.45:
            parent = rnd.choice(holds) if holds and rnd.random() < 0.5 else None
            ask(
                _ask(
                    rnd.randint(1, 10),
                    lowerable=rnd.random() >= 0.3,
                    chain=(*host.chains.get(parent.id, ()), parent.id) if parent else (),
                    outer_cpus=parent.granted if parent else None,
                    container=rnd.random() < 0.3,
                    own=rnd.random() < 0.2,
                    workers=rnd.choice([1, None, 4]),
                    tool=rnd.choice(["pytest", "make"]),
                    key=f"k{rnd.randint(0, 5)}",
                )
            )
        elif roll < 0.75 and waiting:
            ask(rnd.choice(waiting))
        elif holds:
            host.end(rnd.choice(holds).id)  # an outer one may leave before what runs inside it
        _check(host, budget)
        _check_siblings(host)
    for _ in range(len(waiting) * 4 + 4):
        for hold in list(host.ledger.holds):
            host.end(hold.id)
        for one in list(waiting):
            ask(one)
            _check(host, budget)
    assert waiting == []


def test_a_hold_whose_outer_hold_left_counts_against_the_budget() -> None:
    host = Host()
    outer = host.ask(_ask(5, lowerable=False, workers=1)).hold
    assert outer is not None
    inner = host.ask(_ask(5, lowerable=False, chain=(outer.id,))).hold
    assert inner is not None
    host.end(outer.id)  # its command returned while the inner one runs
    got = host.ask(_ask(5, lowerable=False))
    assert got.state == "wait" and "4 of 9 CPUs are free" in got.reason


def test_a_younger_container_command_does_not_pass_an_older_one() -> None:
    host = Host(_limits(container=4))
    host.ask(_ask(2, lowerable=False, container=True))
    old = host.ask(_ask(4, lowerable=False, container=True))
    assert old.cause == "container"
    host.tick(seconds=5)
    young = host.ask(_ask(2, lowerable=False, container=True))
    assert young.state == "wait" and young.cause == "earlier"
    host.tick(seconds=5)
    assert host.ask(_ask(2, lowerable=False)).state == "granted"  # one with no container may


def test_commands_inside_one_make_run_side_by_side() -> None:
    host = Host()
    make = host.ask(_ask(4, tool="make", command="make", workers=None)).hold
    assert make is not None and make.jobs == 4
    inner = [host.ask(_ask(1, lowerable=False, chain=(make.id,))) for _ in range(4)]
    assert [i.state for i in inner] == ["granted"] * 4
    fifth = host.ask(_ask(1, lowerable=False, chain=(make.id,)))
    assert fifth.state == "wait" and fifth.cause == "outer"
    big = host.ask(_ask(8, chain=(make.id,)))
    assert big.state == "wait"


def test_one_inner_command_still_gets_the_grant_less_the_other_jobs() -> None:
    host = Host()
    make = host.ask(_ask(4, tool="make", command="make", workers=None)).hold
    assert make is not None
    got = host.ask(_ask(8, chain=(make.id,)))
    assert got.hold is not None and got.hold.granted == 1


def test_a_nested_container_command_counts_against_the_runtime() -> None:
    host = Host(_limits(container=2))
    plain = host.ask(_ask(4, lowerable=False, workers=1)).hold
    assert plain is not None
    got = host.ask(_ask(4, lowerable=False, container=True, chain=(plain.id,)))
    assert got.state == "refused" and "docker info" in got.reason
    boxed = host.ask(_ask(2, lowerable=False, container=True, workers=1)).hold
    assert boxed is not None
    inside = host.ask(_ask(2, lowerable=False, container=True, chain=(boxed.id,)))
    assert inside.state == "granted", "inside a container command its runtime is counted once"


@pytest.mark.parametrize("between", [False, True])
def test_a_container_command_inside_another_is_counted_once_against_the_runtime(
    between: bool,
) -> None:
    """l-tests-r6: also with a plain command between the two."""
    host = Host(_limits(container=4))
    outer = host.ask(_ask(2, lowerable=False, container=True, workers=1)).hold
    assert outer is not None
    chain = (outer.id,)
    if between:
        plain = host.ask(_ask(2, lowerable=False, workers=1, chain=chain)).hold
        assert plain is not None
        chain = (outer.id, plain.id)
    inner = host.ask(_ask(2, lowerable=False, container=True, chain=chain))
    assert inner.state == "granted", inner.reason
    beside = host.ask(_ask(2, lowerable=False, container=True))  # 2 of the runtime's 4 are free
    assert beside.state == "granted", beside.reason


def test_min_max_cuts_max_to_the_share_and_keeps_min() -> None:
    """R5 as amended (review p1-r20): MAX is cut to the most one command gets; a MIN the
    caller set is kept, and refused at once when it can never be granted."""
    host = Host()
    got = host.ask(_ask(8, least=2))
    assert got.hold is not None and (got.hold.least, got.hold.granted) == (2, 5)
    refused = Host().ask(_ask(8, least=6))
    assert refused.state == "refused" and "per_command" in refused.reason
