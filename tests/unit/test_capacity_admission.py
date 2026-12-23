"""Who gets a slot now, and why the others wait (spec 2026-12-batch-host-capacity R2, R4-R8)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fr.capacity.admission import container_limit, decide, queue
from fr.capacity.model import (
    Container,
    Holder,
    Ledger,
    Request,
    Sample,
    SessionRef,
    Slots,
    Unread,
    Waiter,
)
from pydantic import ValidationError

T0 = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
GIB = 1024**3
CALM = Sample(load=0.2, memory=0.6, container=Container(cpus=8, memory=16 * GIB))


def _slots(n: int) -> Slots:
    return Slots(count=n, source="test")


def _req(item: str, *, container: bool = False) -> Request:
    return Request(
        session=SessionRef(runner="herdr", item=item), container=container, owner="t", place=None
    )


def _holder(item: str, *, container: bool = False) -> Holder:
    return Holder(
        session=SessionRef(runner="herdr", item=item),
        container=container,
        owner="t",
        place=None,
        token=f"tok-{item}",
        reserved_at=T0,
    )


def _waiter(item: str, since: datetime, *, container: bool = False) -> Waiter:
    return Waiter(
        session=SessionRef(runner="herdr", item=item),
        container=container,
        owner="t",
        since=since,
        renewed_at=since,
    )


def test_one_free_slot_reserves_with_a_fresh_token() -> None:
    adm, ledger = decide(Ledger(), _req("a"), _slots(1), CALM, T0)
    assert adm.state == "reserved"
    assert adm.holder is not None and ledger.holders == (adm.holder,)
    assert adm.holder.reserved_at == T0 and adm.holder.launched_at is None
    again, _ = decide(Ledger(), _req("a"), _slots(1), CALM, T0)
    assert again.holder is not None and again.holder.token != adm.holder.token


def test_the_same_session_again_is_held_and_changes_nothing() -> None:
    _, ledger = decide(Ledger(), _req("a"), _slots(2), CALM, T0)
    adm, after = decide(ledger, _req("a"), _slots(2), CALM, T0 + timedelta(minutes=1))
    assert adm.state == "held"
    assert after == ledger
    assert adm.holder == ledger.holders[0]


def test_no_free_slot_waits_and_keeps_the_first_since() -> None:
    ledger = Ledger(holders=(_holder("a"),))
    adm, ledger = decide(ledger, _req("b"), _slots(1), CALM, T0)
    assert adm.state == "wait" and adm.cause == "slots"
    adm, ledger = decide(ledger, _req("b"), _slots(1), CALM, T0 + timedelta(minutes=5))
    assert adm.state == "wait"
    (waiter,) = ledger.waiters
    assert waiter.since == T0 and waiter.renewed_at == T0 + timedelta(minutes=5)


def test_the_older_waiter_goes_first_and_the_younger_names_it() -> None:
    ledger = Ledger(waiters=(_waiter("old", T0), _waiter("young", T0 + timedelta(minutes=1))))
    now = T0 + timedelta(minutes=2)
    adm, ledger = decide(ledger, _req("young"), _slots(1), CALM, now)
    assert adm.state == "wait" and "old" in adm.reason
    adm, ledger = decide(ledger, _req("old"), _slots(1), CALM, now)
    assert adm.state == "reserved"
    assert [w.session.item for w in ledger.waiters] == ["young"]


def test_two_free_slots_serve_both_whoever_asks_first() -> None:
    ledger = Ledger(waiters=(_waiter("old", T0), _waiter("young", T0 + timedelta(minutes=1))))
    now = T0 + timedelta(minutes=2)
    adm, ledger = decide(ledger, _req("young"), _slots(2), CALM, now)
    assert adm.state == "reserved"
    adm, ledger = decide(ledger, _req("old"), _slots(2), CALM, now)
    assert adm.state == "reserved"
    assert ledger.waiters == ()


@pytest.mark.parametrize(("minutes", "blocks"), [(14, True), (15, False)])
def test_a_waiter_not_renewed_for_15_minutes_has_left(minutes: int, blocks: bool) -> None:
    ledger = Ledger(waiters=(_waiter("old", T0),))
    adm, after = decide(ledger, _req("new"), _slots(1), CALM, T0 + timedelta(minutes=minutes))
    assert (adm.state == "wait") is blocks
    assert any(w.session.item == "old" for w in after.waiters) is blocks


def test_a_waiter_that_left_and_asks_again_joins_at_the_back() -> None:
    now = T0 + timedelta(minutes=20)
    ledger = Ledger(waiters=(_waiter("left", T0), _waiter("stayed", now - timedelta(minutes=5))))
    adm, after = decide(ledger, _req("left"), _slots(1), CALM, now)
    assert adm.state == "wait" and "stayed" in adm.reason
    assert [(w.session.item, w.since) for w in after.waiters][-1] == ("left", now)


def test_a_container_waiter_held_by_the_container_limit_does_not_block_others() -> None:
    small = Sample(load=0.2, memory=0.6, container=Container(cpus=1, memory=GIB))
    ledger = Ledger(
        holders=(_holder("c1", container=True),), waiters=(_waiter("c2", T0, container=True),)
    )
    now = T0 + timedelta(minutes=1)
    adm, ledger = decide(ledger, _req("plain"), _slots(3), small, now)
    assert adm.state == "reserved"
    # the container place frees: the older container waiter is ahead of a younger one
    ledger = ledger.model_copy(update={"holders": ledger.holders[1:]})
    adm, ledger = decide(ledger, _req("c3", container=True), _slots(3), small, now)
    assert adm.state == "wait" and "c2" in adm.reason
    adm, _ = decide(ledger, _req("c2", container=True), _slots(3), small, now)
    assert adm.state == "reserved"


def test_a_container_request_over_the_container_limit_waits_for_it() -> None:
    small = Sample(load=0.2, memory=0.6, container=Container(cpus=1, memory=GIB))
    ledger = Ledger(holders=(_holder("c1", container=True),))
    adm, _ = decide(ledger, _req("c2", container=True), _slots(3), small, T0)
    assert adm.state == "wait" and adm.cause == "container" and "container" in adm.reason


@pytest.mark.parametrize(("load", "state"), [(1.5, "reserved"), (1.51, "wait")])
def test_load_at_one_and_a_half_per_cpu_admits(load: float, state: str) -> None:
    sample = Sample(load=load, memory=0.6, container=Unread(reason="x"))
    adm, _ = decide(Ledger(), _req("a"), _slots(1), sample, T0)
    assert adm.state == state
    if state == "wait":
        assert adm.cause == "busy" and "load" in adm.reason


@pytest.mark.parametrize(("memory", "state"), [(0.15, "reserved"), (0.149, "wait")])
def test_fifteen_percent_memory_available_admits(memory: float, state: str) -> None:
    sample = Sample(load=0.1, memory=memory, container=Unread(reason="x"))
    adm, _ = decide(Ledger(), _req("a"), _slots(1), sample, T0)
    assert adm.state == state
    if state == "wait":
        assert adm.cause == "busy" and "memory" in adm.reason


def test_busy_lets_nobody_through_whatever_is_free() -> None:
    busy = Sample(load=3.0, memory=0.6, container=Unread(reason="x"))
    ledger = Ledger(waiters=(_waiter("old", T0),))
    adm, ledger = decide(ledger, _req("old"), _slots(8), busy, T0)
    assert adm.state == "wait" and adm.cause == "busy"
    assert ledger.holders == ()
    assert all("load" in reason for _, reason in queue(ledger, _slots(8), busy, T0))


def test_a_missing_sample_limits_nothing_and_is_named() -> None:
    blind = Sample(
        load=Unread(reason="no loadavg"),
        memory=Unread(reason="sysctl failed"),
        container=Unread(reason="docker is not installed"),
    )
    adm, _ = decide(Ledger(), _req("a", container=True), _slots(1), blind, T0)
    assert adm.state == "reserved"
    joined = " ".join(adm.notes)
    assert "no loadavg" in joined and "sysctl failed" in joined
    assert "docker is not installed" in joined
    waits, _ = decide(Ledger(holders=(_holder("h"),)), _req("a"), _slots(1), blind, T0)
    assert waits.state == "wait" and waits.notes == adm.notes


@pytest.mark.parametrize(
    ("cpus", "memory", "limit"),
    [(2, 2055487488, 1), (8, 16 * GIB, 8), (1, 512 * 1024**2, 1)],
)
def test_container_limit(cpus: int, memory: int, limit: int) -> None:
    assert container_limit(Container(cpus=cpus, memory=memory)) == limit


def test_queue_and_decide_agree() -> None:
    ledger = Ledger(
        holders=(_holder("h"),),
        waiters=(_waiter("old", T0), _waiter("young", T0 + timedelta(minutes=1))),
    )
    now = T0 + timedelta(minutes=2)
    reasons = dict((w.session.item, r) for w, r in queue(ledger, _slots(2), CALM, now))
    assert "free" in reasons["old"]
    assert "old" in reasons["young"]
    adm, _ = decide(ledger, _req("young"), _slots(2), CALM, now)
    assert adm.reason == reasons["young"]


def test_timestamps_are_utc_and_unknown_fields_refused() -> None:
    with pytest.raises(ValidationError):
        Waiter(
            session=SessionRef(runner="r", item="i"),
            container=False,
            owner="o",
            since=datetime(2026, 1, 1),  # naive
            renewed_at=T0,
        )
    with pytest.raises(ValidationError):
        Ledger.model_validate({"version": 1, "holders": [], "waiters": [], "extra": 1})
    with pytest.raises(ValidationError):
        Ledger.model_validate({"version": 2})
    later = Holder.model_validate(
        _holder("a").model_dump() | {"reserved_at": "2026-12-22T11:00:00+02:00"}
    )
    assert later.reserved_at == T0 and later.reserved_at.utcoffset() == timedelta(0)
