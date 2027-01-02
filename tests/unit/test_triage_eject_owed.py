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


def test_the_handback_owed_schema_remains_readable() -> None:
    assert 15 in JUDGEMENTS_READS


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
    assert load_judgements(tmp_path / "judgements.yaml").schema_ == JUDGEMENTS_SCHEMA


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
    assert len(_lines(out, "eject-handback")) == 1 and "retried later" in out, out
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


class _StopDriveError(Exception):
    """Ends a loop-mode drive from its sleep: the output so far is the evidence."""


def _owing_b1(tmp_path: Path, world: World, reason: str = "red", extra: str = "") -> None:
    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1])
    owed = (
        "      - {kind: handback_owed, at: '2026-10-01T10:30:00Z', pr: 101, head: sha-101, "
        f"reason: {reason}, detail: 'eject b1: combination {reason}', checks: [ci-ok], "
        f"decision: handback{extra}}}\n"
    )
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + owed))
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text("utf-8").replace("schema: 3\n", "schema: 15\n"), "utf-8")


def test_a_retry_says_one_cause_once_and_a_new_cause_again(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Lens review l-errors-r2: one driver, four passes. The owed hand-back's line while the
    session works is said once, however many passes repeat it; when the cause changes (the
    session is now blocked) the new line is said too."""
    from fr.triage.model import QueueBlock
    from fr.triage.wave_driver import WaveDriver

    _owing_b1(tmp_path, world)
    monkeypatch.setattr(WaveDriver, "_queue_block", staticmethod(lambda facts, repo: QueueBlock()))
    messenger.status[BATCH_ITEM_B1] = "working"
    sleeps: list[float] = []

    def _sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 3:
            messenger.status[BATCH_ITEM_B1] = "blocked"
        if len(sleeps) == 4:
            raise _StopDriveError

    monkeypatch.setattr(triage_batch_cmd, "_sleep", _sleep)
    _, out = _drive(tmp_path, "--yes", "--interval", "5")
    assert len(sleeps) == 4, out
    said = _lines(out, "eject-handback")  # super-fr#2254: a silent pass prints no detail either
    assert [("working" in x, "blocked" in x) for x in said] == [(True, False), (False, True)], out
    assert messenger.messages == []


def test_the_handback_owed_need_names_the_sessions_status_when_known() -> None:
    """l-errors-r2: the Need says what is in the way when the pass read the session."""
    facts, jd = _busy_owing(31)
    (need,) = [
        n for n in needs_you(facts, jd, sessions={"c-red": "working"}) if n.kind == "handback-owed"
    ]
    assert need.text.endswith("(red); its session is working")
    (bare,) = [n for n in needs_you(facts, jd) if n.kind == "handback-owed"]
    assert bare.text.endswith("(red)")


# ------------------------------------------------- a real eject, owe to hand-back (R8, R9)


def test_a_real_red_eject_owes_then_ejects_then_hands_back_and_the_next_pass_owes_nothing(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner
) -> None:
    """Lens review l-tests-r1: the driver's own `QueuePorts` (the writer, `owe` and the
    hand-back, all real) under the real `QueueExecutor._eject`, for a red eject whose
    session is idle. The calls run owe, eject, hand-back, each one's write lands in the
    state file, and the next pass has no owed hand-back to retry."""
    from dataclasses import replace

    from fr.triage.model import QueueOpenEvent
    from fr.triage.queue_exec import QueueExecutor

    ports = _pass_then_ports(tmp_path, world)
    messenger.status[BATCH_ITEM_B1] = "idle"
    ports.record(QueueOpenEvent(kind="queue_open", at=T0), base="m0" * 20)
    order: list[str] = []

    def spy(name: str, real: Any) -> Any:
        def call(arg: Any, *args: Any, **kw: Any) -> Any:
            order.append(name if name != "record" else f"record:{arg.kind}")
            return real(arg, *args, **kw)

        return call

    spied = replace(
        ports, owe=spy("owe", ports.owe), record=spy("record", ports.record),
        hand_back=spy("hand_back", ports.hand_back),
    )  # fmt: skip
    (record,) = load_judgements(tmp_path / "judgements.yaml").queues
    line = QueueExecutor(spied)._eject(_eject("b1"), record)

    assert order == ["owe", "record:queue_eject", "hand_back"], line
    assert "handed back" in line or "handed-back" in line, line
    kinds = [e.kind for e in _b1_events(tmp_path)]
    assert kinds[kinds.index("handback_owed") :] == ["handback_owed", "red_handback"]
    (red,) = [e for e in _b1_events(tmp_path) if e.kind == "red_handback"]
    assert (red.pr, red.head, red.delivered) == (101, "sha-101", "session")
    (queued,) = load_judgements(tmp_path / "judgements.yaml").queues
    assert [e.kind for e in queued.events] == ["queue_open", "queue_eject"]
    ((target, text),) = messenger.messages
    assert target == BATCH_ITEM_B1 and "ci-ok" in text

    code, out = _drive(tmp_path, "--once", "--yes")
    assert _lines(out, "eject-handback") == [], out
    batch = next(b for b in load_judgements(tmp_path / "judgements.yaml").batches if b.id == "b1")
    assert owed_handback(batch, "sha-101") is None
    assert len(messenger.messages) == 1


def test_an_owed_conflict_handback_is_retried_with_the_conflict_brief_onto_its_slot(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner
) -> None:
    """Lens review l-tests-r2: an owed hand-back whose reason is `conflict` (its base, slot
    and paths recorded) is retried to the idle session as the conflict brief, naming the
    commit to merge and the slot ref to fetch it from; its `conflict` event at the owed head
    discharges it, so the next pass plans nothing."""
    from fr.triage.model import load_facts
    from fr.triage.queue_handback import slot_name
    from fr.triage.scope_config import scope_id

    base = "c0" * 20
    _owing_b1(tmp_path, world, "conflict", f", base: '{base}', slots: [2], paths: [src/a.py]")
    messenger.status[BATCH_ITEM_B1] = "idle"

    code, out = _drive(tmp_path, "--once", "--yes")

    ((target, text),) = messenger.messages
    assert target == BATCH_ITEM_B1, out
    scope = scope_id(load_facts(tmp_path / "facts.json").scope)
    assert base in text and slot_name(scope, 2) in text and "src/a.py" in text, text
    (event,) = [e for e in _b1_events(tmp_path) if e.kind == "conflict"]
    assert (event.head, event.paths, event.delivered) == ("sha-101", ["src/a.py"], "session")
    assert event.onto == base

    code, out = _drive(tmp_path, "--once", "--yes")
    assert _lines(out, "eject-handback") == [], out
    assert len(messenger.messages) == 1


def test_the_handback_owed_need_names_an_unread_test_policy_not_the_session() -> None:
    """handback-test-policy l-errors-r4: a configuration fault holds it, and the session, idle
    and healthy, is not what is in the way. Another repo's fault is not named."""
    from fr.triage.board_reads import BoardReads

    from tests.unit.triage_board_fixtures import REPO as BOARD_REPO

    facts, jd = _busy_owing(31)

    def text(unread: dict[str, str]) -> str:
        reads = BoardReads(policy_unread=unread)
        needs = needs_you(facts, jd, sessions={"c-red": "idle"}, reads=reads)
        (need,) = [n for n in needs if n.kind == "handback-owed"]
        return need.text

    held = text({BOARD_REPO: "tests: 'nope'"})
    assert held.endswith("; held, its repo's test policy cannot be read: tests: 'nope'")
    assert "its session is" not in held
    assert text({"example-org/other": "tests: 'nope'"}).endswith("its session is idle")


def test_the_backlog_page_carries_the_session_status_into_the_need() -> None:
    from fr.triage.render import render_overview

    facts, jd = _busy_owing(31)
    assert "its session is working" in render_overview(facts, jd, sessions={"c-red": "working"})
    assert "its session is" not in render_overview(facts, jd)
