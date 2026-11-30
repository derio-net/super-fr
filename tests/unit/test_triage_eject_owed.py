"""The `handback_owed` event and judgements schema 15, the queue's owed eject hand-back
(spec 2026-11-30-batch-driver-truth R8-R11)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
from fr.triage.batch_drive import drive_pass
from fr.triage.handback_plan import owed_actions
from fr.triage.handback_rules import owed_handback
from fr.triage.model import (
    JUDGEMENTS_READS,
    JUDGEMENTS_SCHEMA,
    Batch,
    HandbackOwedEvent,
    Judgements,
    load_judgements,
)
from fr.triage.views import HANDBACK_OWED_AFTER, needs_you
from fr.triage.wave_queue import QueueAction
from pydantic import ValidationError

from tests.unit.test_triage_batch_drive import _dispatched, _live, _snap
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    BATCH_ITEM_B1,
    DriveCheckout,
    MessengerRunner,
    RecordingQueue,
    World,
    _batch,
    _dispatch_event,
    _drive,
    _lines,
    _state,
    checkout_fixture,
    world_fixture,
)
from tests.unit.triage_board_fixtures import busy

SHA = "a" * 40


def _owed(**over: Any) -> dict[str, Any]:
    return {
        "kind": "handback_owed",
        "at": "2026-11-30T10:00:00Z",
        "pr": 7,
        "head": SHA,
        "reason": "red",
        "detail": "ci-ok failed",
        "checks": ["ci-ok"],
        "paths": [],
        "base": "",
        "slots": [],
        "decision": "handback",
        **over,
    }


def _doc(schema: int, *events: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": schema,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {"super-fr#1": {"tier": 1}},
        "batches": [
            {"id": "b", "title": "t", "ids": ["super-fr#1"], "wave": 1, "events": list(events)}
        ],  # fmt: skip
    }


def test_judgements_schema_is_15_and_reads_1_to_15() -> None:
    assert JUDGEMENTS_SCHEMA == 15
    assert 15 in JUDGEMENTS_READS and JUDGEMENTS_READS == tuple(range(1, 16))


def test_a_handback_owed_event_loads_at_schema_15() -> None:
    judgements = Judgements.model_validate(_doc(15, _owed()))

    (event,) = judgements.batches[0].events
    assert isinstance(event, HandbackOwedEvent)
    assert event.reason == "red" and event.checks == ["ci-ok"] and event.decision == "handback"


def test_a_handback_owed_event_at_schema_14_is_refused_naming_the_kind() -> None:
    with pytest.raises(ValidationError, match="handback_owed.*schema 15"):
        Judgements.model_validate(_doc(14, _owed()))


# ------------------------------------------------- discharge (R9): `owed_handback`

H = SHA
T0 = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)


def _ev(kind: str, minute: int, head: str = H, **over: Any) -> dict[str, Any]:
    at = (T0 + timedelta(minutes=minute)).isoformat()
    if kind == "handback_owed":
        return _owed(at=at, head=head, **over)
    if kind == "red_handback":
        return {"kind": kind, "at": at, "pr": 7, "head": head, "delivered": "session", **over}
    return {
        "kind": "conflict", "at": at, "head": head, "paths": ["a.py"], "delivered": "session",
        **over,
    }  # fmt: skip


def _owing(*events: dict[str, Any]) -> Batch:
    disp = {"kind": "dispatch", "at": T0.isoformat(), "runner": "fake", "handle": "h",
            "branch": "feat/batch-b"}  # fmt: skip
    doc = _doc(15, disp, *events)
    return Judgements.model_validate(doc).batches[0]


def test_an_owed_handback_at_the_live_head_with_nothing_after_it_is_owed() -> None:
    batch = _owing(_ev("handback_owed", 1))
    owed = owed_handback(batch, H)
    assert owed is not None and owed.reason == "red" and owed.pr == 7


def test_a_moved_live_head_discharges_it() -> None:
    assert owed_handback(_owing(_ev("handback_owed", 1)), "b" * 40) is None


@pytest.mark.parametrize("delivered", ["session", "none", "fresh"])
def test_a_later_red_handback_at_that_head_discharges_a_red_one(delivered: str) -> None:
    kw = {"delivered": delivered} if delivered != "fresh" else {"delivered": "none"}
    batch = _owing(_ev("handback_owed", 1), _ev("red_handback", 2, **kw))
    assert owed_handback(batch, H) is None


def test_a_red_handback_does_not_discharge_an_owed_conflict_and_vice_versa() -> None:
    owed_conflict = _owing(_ev("handback_owed", 1, reason="conflict"), _ev("red_handback", 2))
    assert owed_handback(owed_conflict, H) is not None
    owed_red = _owing(_ev("handback_owed", 1), _ev("conflict", 2))
    assert owed_handback(owed_red, H) is not None
    assert (
        owed_handback(_owing(_ev("handback_owed", 1, reason="conflict"), _ev("conflict", 2)), H)
        is None
    )


def test_only_the_latest_owed_counts_an_older_one_is_stale() -> None:
    """R10's "latest owed": a red hand-back owed, then a conflict one at the same head that
    was delivered, owes nothing; the older red one is not re-delivered."""
    batch = _owing(
        _ev("handback_owed", 1),
        _ev("handback_owed", 2, reason="conflict"),
        _ev("conflict", 3),
    )
    assert owed_handback(batch, H) is None


def test_an_earlier_event_or_one_at_another_head_discharges_nothing() -> None:
    assert owed_handback(_owing(_ev("red_handback", 0), _ev("handback_owed", 1)), H) is not None
    other = _owing(_ev("handback_owed", 1), _ev("red_handback", 2, head="c" * 40))
    assert owed_handback(other, H) is not None


# ------------------------------------------------- the plan (R10): `owed_actions`


def _owed_batch(*later: dict[str, Any]) -> Batch:
    b = _dispatched("b1", 1)
    doc = {"events": [*(e.model_dump(mode="json") for e in b.events),
                      _ev("handback_owed", 1), *later]}  # fmt: skip
    return b.model_copy(
        update={"events": Batch.model_validate({**b.model_dump(mode="json"), **doc}).events}
    )


def test_owed_actions_plans_one_eject_handback_per_open_pr_and_counts_it_pending() -> None:
    b = _owed_batch()
    live = {"b1": _live(7, H, checks="green")}
    snap = _snap([b], {"b1": "pr-open"}, live=live)
    (a,) = owed_actions(snap)
    assert (a.kind, a.batch, a.pr, a.head) == ("eject-handback", "b1", 7, H)
    plan = drive_pass(snap)
    assert [x.kind for x in plan.actions].count("eject-handback") == 1
    assert plan.summary.pending >= 1 and not plan.summary.idle


def test_owed_actions_plans_nothing_once_discharged_or_when_the_head_moved() -> None:
    discharged = _owed_batch(_ev("red_handback", 2))
    live = {"b1": _live(7, H, checks="green")}
    assert owed_actions(_snap([discharged], {"b1": "pr-open"}, live=live)) == []
    moved = _snap([_owed_batch()], {"b1": "pr-open"}, live={"b1": _live(7, "d" * 40)})
    assert owed_actions(moved) == []
    closed = _snap([_owed_batch()], {"b1": "pr-open"}, live={"b1": _live(7, H, state="CLOSED")})
    assert owed_actions(closed) == []


# ------------------------------------------------- the Need (R10a)


def _busy_owing(minutes_old: int) -> Any:
    facts, jd = busy()
    red = next(b for b in jd.batches if b.id == "c-red")
    head = "sha-12"
    event = HandbackOwedEvent(
        kind="handback_owed", at=datetime(2026, 10, 2, 12, 0, tzinfo=UTC)
        - timedelta(minutes=minutes_old), pr=12, head=head, reason="red", checks=["ci-ok"],
    )  # fmt: skip
    owing = red.model_copy(update={"events": [*red.events, event]})
    return facts, jd.model_copy(
        update={"batches": [owing if b.id == "c-red" else b for b in jd.batches]}
    )


def test_a_handback_owed_need_appears_after_thirty_minutes_and_not_before() -> None:
    assert HANDBACK_OWED_AFTER == timedelta(minutes=30)
    facts, jd = _busy_owing(31)
    (need,) = [n for n in needs_you(facts, jd) if n.kind == "handback-owed"]
    assert need.ref == "c-red" and "PR #12" in need.text and "sha-12" in need.text
    assert "(red)" in need.text and "owed since" in need.text
    facts, jd = _busy_owing(5)
    assert not [n for n in needs_you(facts, jd) if n.kind == "handback-owed"]


# ------------------------------------------------- the driver's `owe` (R8)


@pytest.fixture
def messenger(monkeypatch: pytest.MonkeyPatch) -> MessengerRunner:
    fake = MessengerRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


def _eject(batch: str, **over: Any) -> QueueAction:
    return QueueAction(
        kind="queue-eject", repo="example-org/demo", detail=f"eject {batch}: x",
        entries=(batch,), slots=(2,), base="m" * 40, head="sha-101", reason="red",
        checks=("ci-ok",), decision="handback", batch=batch, **over,
    )  # fmt: skip


def _pass_then_ports(tmp_path: Path, world: World) -> Any:
    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1])
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")))
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code != 1, out
    assert RecordingQueue.ports is not None
    return RecordingQueue.ports


def _b1_events(tmp_path: Path) -> list[Any]:
    return next(
        b for b in load_judgements(tmp_path / "judgements.yaml").batches if b.id == "b1"
    ).events


def test_the_drivers_owe_appends_one_handback_owed_with_the_ejects_detail(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner
) -> None:
    ports = _pass_then_ports(tmp_path, world)
    ports.owe(_eject("b1"))
    (event,) = [e for e in _b1_events(tmp_path) if e.kind == "handback_owed"]
    assert (event.pr, event.head, event.reason, event.checks) == (101, "sha-101", "red", ["ci-ok"])
    assert (event.base, event.slots, event.decision) == ("m" * 40, [2], "handback")
    assert event.detail == "eject b1: x"
    assert load_judgements(tmp_path / "judgements.yaml").schema_ == 15


def test_the_drivers_owe_appends_nothing_for_a_non_batch_entry(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner
) -> None:
    ports = _pass_then_ports(tmp_path, world)
    before = (tmp_path / "judgements.yaml").read_text("utf-8")
    ports.owe(_eject("closeout#5"))
    assert (tmp_path / "judgements.yaml").read_text("utf-8") == before


# ------------------------------------------------- the retry, end to end (R9, R10)


def test_a_failed_messenger_leaves_the_owed_handback_planned_until_one_is_delivered(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """The PR itself is green (it was the combination that was red), so only the owed
    hand-back asks the session: a send that fails is retried, then discharged by its event."""
    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1])
    owed = (
        "      - {kind: handback_owed, at: '2026-10-01T10:30:00Z', pr: 101, head: sha-101, "
        "reason: red, detail: 'eject b1: combination red', checks: [ci-ok], decision: handback}\n"
    )
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + owed))
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text("utf-8").replace("schema: 3\n", "schema: 15\n"), "utf-8")
    messenger.status[BATCH_ITEM_B1] = "idle"
    real = messenger.message
    failures = [RuntimeError("herdr said no")]

    def flaky(item: Any, text: str) -> None:
        if failures:
            raise failures.pop()
        real(item, text)

    monkeypatch.setattr(messenger, "message", flaky)

    code, out = _drive(tmp_path, "--once", "--yes")
    assert len(_lines(out, "eject-handback")) == 1 and "retried next pass" in out, out
    assert messenger.messages == [] and not [
        e for e in _b1_events(tmp_path) if e.kind == "red_handback"
    ]

    code, out = _drive(tmp_path, "--once", "--yes")
    ((target, text),) = messenger.messages
    assert target == BATCH_ITEM_B1 and "ci-ok" in text, out
    (event,) = [e for e in _b1_events(tmp_path) if e.kind == "red_handback"]
    assert (event.pr, event.head, event.delivered) == (101, "sha-101", "session")

    code, out = _drive(tmp_path, "--once", "--yes")
    assert _lines(out, "eject-handback") == [] and len(messenger.messages) == 1, out


def test_a_retry_that_sends_nothing_is_no_action(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Review p3-r1: while the session is working the owed hand-back sends nothing, so a
    pass with nothing else to do has not acted (`--once` exits 3, a wait), and its line
    says the session is working, never that anything was handed over."""
    from fr.triage.model import QueueBlock
    from fr.triage.wave_driver import WaveDriver

    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1])
    owed = (
        "      - {kind: handback_owed, at: '2026-10-01T10:30:00Z', pr: 101, head: sha-101, "
        "reason: red, detail: 'eject b1: combination red', checks: [ci-ok], decision: handback}\n"
    )
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + owed))
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text("utf-8").replace("schema: 3\n", "schema: 15\n"), "utf-8")
    messenger.status[BATCH_ITEM_B1] = "working"
    _drive(tmp_path, "--once", "--yes")  # records the PR's approval: that pass acts
    # no `queue.ci`: the queue is held this pass, so the owed retry is the pass's only work
    monkeypatch.setattr(WaveDriver, "_queue_block", staticmethod(lambda facts, repo: QueueBlock()))
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 3, out
    (line,) = _lines(out, "eject-handback")
    assert line.count("combination red") == 1 and "its session is working" in line, out
    assert "handed" not in line and messenger.messages == [], out
    assert not [e for e in _b1_events(tmp_path) if e.kind == "red_handback"]
