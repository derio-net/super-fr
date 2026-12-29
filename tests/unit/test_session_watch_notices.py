"""The session watch's notices to the orchestrator: at 0, 5 and 15 minutes from a wait's age,
in one message for every wait due at once, an intent saved before each send, a notice that did
not arrive tried again, and the alert command (spec 2026-12-batch-operator-wait-alerts R9-R17).

The clock, the runner reader, the orchestrator and the alert command are the watch's
arguments: every test passes fakes, and no runner, hc or forge is reached.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterable, Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.triage import activity as act
from fr.triage.session_watch import SessionWatch

from tests.unit.test_session_watch import (
    ITEM_A,
    REPO,
    T0,
    Clock,
    Runner,
    Said,
    _access,
    _asks,
    _flight,
    _until,
)

SCOPE = "s-1a2b3c4d"
ITEM_B = f"{REPO}/run/batch-b"
HC = Path(__file__).resolve().parent.parent / "fixtures" / "hc"
DELIVERED = act.Delivery("delivered", terminal="t5")


class Orchestrator:
    """The alerter: each text it was given, and the outcomes it answers in turn (the last one
    repeats)."""

    def __init__(self, *outcomes: act.Delivery | BaseException) -> None:
        self.outcomes = list(outcomes) or [DELIVERED]
        self.texts: list[str] = []

    def __call__(self, scope_id: str, text: str) -> act.Delivery:
        assert scope_id == SCOPE
        self.texts.append(text)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class AlertCommand:
    """The scope's `alert` command: each run's level, count and text, and its answer."""

    def __init__(self, fails: str | None = None) -> None:
        self.runs: list[tuple[str, int, str]] = []
        self.fails = fails

    def __call__(self, level: act.Level, count: int, text: str) -> str | None:
        self.runs.append((level, count, text))
        return self.fails


def _watch(
    tmp_path: Path,
    hc: Runner,
    orch: Orchestrator,
    clock: Clock | None = None,
    alert: AlertCommand | None = None,
    **kw: Any,
) -> tuple[SessionWatch, Clock, Said]:
    clock, said = clock or Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, clock.sleep, _access(hc, orch), said, scope_id=SCOPE,
        alert_command=lambda: alert, **kw,
    )  # fmt: skip
    return watch, clock, said


def _both() -> act.Published:
    return act.Published((_flight("a"), _flight("b")), frozenset({REPO}))


def _b_asks(at: Any = T0) -> act.Seen:
    return act.Seen(
        status="blocked", reason="permission", changed_at=at, handle="t2",
        where="drive-wave-3 / batch-b", reach="hc attach t2",
    )  # fmt: skip


def _at(clock: Clock, minutes: float) -> None:
    clock.now = T0 + timedelta(minutes=minutes)


def _levels(watch: SessionWatch) -> dict[str, act.Level | None]:
    return {
        b: w.level for b, e in watch.record.batches.items() for w in act.open_waits(e)
    }  # fmt: skip


# ------------------------------------------------------------------ the deadlines (R9, R10)


def test_notices_come_at_0_5_and_15_minutes_of_the_waits_age(tmp_path: Path) -> None:
    hc, orch = Runner({ITEM_A: _asks(T0 - timedelta(minutes=1))}), Orchestrator()
    watch, clock, said = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    for minutes, sent in [(0, 1), (3, 1), (3.99, 1), (4, 2), (13.99, 2), (14, 3), (60, 3)]:
        _at(clock, minutes)
        assert watch.tick()
        assert len(orch.texts) == sent, minutes
    assert ["new", "reminder", "escalation"] == [
        line.rsplit("; ", 1)[1].split()[0] for line in said.kinds("wait")
    ]
    assert "escalation at 15m" in orch.texts[1] and "question, 5m" in orch.texts[1]


def test_two_waits_due_together_are_one_message_naming_both(tmp_path: Path) -> None:
    hc = Runner({ITEM_A: _asks(T0 - timedelta(minutes=2)), ITEM_B: _b_asks()})
    orch = Orchestrator()
    watch, _, said = _watch(tmp_path, hc, orch)
    watch.publish(_both())
    watch.tick()
    (text,) = orch.texts
    assert text.splitlines()[0] == f"fr driver (scope {SCOPE}): 2 workers wait for the operator."
    assert (
        f'- a ({REPO}#1): question, 2m, reminder at 5m. Tab: "drive-wave-3 / batch-a". '
        "Reach it: hc attach t1"
    ) in text
    assert f"- b ({REPO}#1): permission, 0m, reminder at 5m." in text
    assert text.splitlines()[-1] == (
        "Tell the operator now. Do not answer, dismiss or type into these sessions yourself."
    )
    assert len(said.kinds("wait")) == 2  # a line each, the line of the opened wait


def test_a_wait_whose_level_comes_due_with_anothers_keeps_its_own(tmp_path: Path) -> None:
    """Coalescing loses no wait due in the same tick, and gives none a notice another earned."""
    hc = Runner({ITEM_A: _asks(T0 - timedelta(minutes=1))})
    orch = Orchestrator()
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(_both())
    watch.tick()
    _at(clock, 4)
    hc.answers[ITEM_B] = _b_asks(clock.now)
    watch.tick()
    assert len(orch.texts) == 2
    assert "- a (" in orch.texts[1] and "- b (" in orch.texts[1]
    assert _levels(watch) == {"a": "reminder", "b": "new"}


def test_a_wait_first_seen_after_17_hours_is_one_escalation(tmp_path: Path) -> None:
    hc, orch, alert = (
        Runner({ITEM_A: _asks(T0 - timedelta(hours=17))}),
        Orchestrator(),
        AlertCommand(),
    )
    watch, clock, _ = _watch(tmp_path, hc, orch, alert=alert)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    _at(clock, 1)
    watch.tick()
    assert len(orch.texts) == 1 and "question, 17h 0m, escalation." in orch.texts[0]
    assert [run[:2] for run in alert.runs] == [("escalation", 1)]


@pytest.mark.parametrize(
    ("minutes", "sent"),
    [(4.98, 1), (5.02, 2), (14.98, 2), (15.02, 3)],
)
def test_a_restart_just_before_or_after_a_deadline_gives_each_notice_once(
    tmp_path: Path, minutes: float, sent: int
) -> None:
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator()
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    if minutes > 15:  # the reminder was given before the restart
        _at(clock, 5)
        watch.tick()
    _at(clock, minutes)
    for _ in range(2):  # a restart, then another
        again, _, _ = _watch(tmp_path, hc, orch, clock=clock)
        assert again.tick()
    assert len(orch.texts) == sent


def test_a_restart_after_a_gap_gives_one_message_at_the_highest_level(tmp_path: Path) -> None:
    hc = Runner({ITEM_A: _asks(), ITEM_B: _b_asks()})
    orch = Orchestrator()
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(_both())
    watch.tick()
    _at(clock, 40)
    again, _, _ = _watch(tmp_path, hc, orch, clock=clock)
    again.tick()
    assert len(orch.texts) == 2 and orch.texts[1].count("escalation.") == 2
    assert _levels(again) == {"a": "escalation", "b": "escalation"}


# ------------------------------------------------------------------ the intent (R14)


def test_a_kill_between_the_intent_and_the_send_is_unsure_and_never_sent_again(
    tmp_path: Path,
) -> None:
    hc, alert = Runner({ITEM_A: _asks()}), AlertCommand()
    dying = Orchestrator(KeyboardInterrupt())
    watch, clock, _ = _watch(tmp_path, hc, dying, alert=alert)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    with pytest.raises(KeyboardInterrupt):
        watch.tick()
    saved = json.loads((tmp_path / act.ACTIVITY_FILE).read_text())
    assert saved["batches"]["a"]["waits"][0]["sending"] == "new"  # the intent was saved first
    orch = Orchestrator()
    again, _, said = _watch(tmp_path, hc, orch, clock=clock, alert=alert)
    (line,) = said.kinds("wait")
    assert "new notice unsure" in line and "not sent again" in line
    _at(clock, 1)
    again.tick()
    again.tick()
    assert orch.texts == []
    assert [run[:2] for run in alert.runs] == [("new", 1)]  # once for the unsure notice
    _at(clock, 5)
    again.tick()
    assert len(orch.texts) == 1 and "reminder at" not in orch.texts[0]


# ------------------------------------------------------------------ undelivered (R14)


def test_an_undelivered_notice_is_tried_each_tick_and_said_once_per_reason(
    tmp_path: Path,
) -> None:
    draft = act.Delivery("undelivered", "a draft is in the input box of terminal t5", "t5")
    form = act.Delivery("undelivered", "terminal t5 is blocked (question): nothing is typed", "t5")
    hc, alert = Runner({ITEM_A: _asks()}), AlertCommand()
    orch = Orchestrator(draft, draft, draft, form, DELIVERED)
    watch, clock, said = _watch(tmp_path, hc, orch, alert=alert)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    for _ in range(5):
        watch.tick()
        clock.sleep(15)
    assert len(orch.texts) == 5
    lines = said.kinds("wait")
    assert len(lines) == 3, lines
    assert lines[0].startswith("wait: a") and "new notice undelivered: a draft" in lines[0]
    assert "new notice undelivered: terminal t5 is blocked" in lines[1]
    assert "new notice delivered to t5" in lines[2]
    assert [run[:2] for run in alert.runs] == [("new", 1)]  # once per wait and level
    assert watch.record.batches["a"].waits[0].delivery == "delivered"


def test_an_undelivered_notice_is_replaced_by_a_higher_level_and_dropped_when_it_ends(
    tmp_path: Path,
) -> None:
    lost = act.Delivery("undelivered", "no live terminal is labelled", None)
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator(lost)
    watch, clock, said = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    _at(clock, 5)
    watch.tick()
    assert "reminder at" not in orch.texts[-1] and "escalation at 15m" in orch.texts[-1]
    assert _levels(watch) == {"a": "reminder"}
    hc.answers[ITEM_A] = act.Seen(status="working", changed_at=clock.now)
    tried = len(orch.texts)
    for _ in range(3):
        clock.sleep(15)
        watch.tick()
    assert len(orch.texts) == tried
    assert said.kinds("wait")[-1].startswith("wait ended: a")


def test_no_runner_that_reaches_an_orchestrator_is_an_undelivered_notice(tmp_path: Path) -> None:
    clock, said = Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, clock.sleep,
        _access(Runner({ITEM_A: _asks()}), "runner `hc` cannot reach an orchestrator"), said,
        scope_id=SCOPE,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    (line,) = said.kinds("wait")
    assert "new notice undelivered: runner `hc` cannot reach an orchestrator" in line


# ------------------------------------------------------------------ the waits' lives


def test_an_answer_ends_the_reminders_of_that_wait_only(tmp_path: Path) -> None:
    hc, orch = Runner({ITEM_A: _asks(), ITEM_B: _b_asks()}), Orchestrator()
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(_both())
    watch.tick()
    _at(clock, 2)
    hc.answers[ITEM_A] = act.Seen(status="working", changed_at=clock.now)
    watch.tick()
    _at(clock, 5)
    watch.tick()
    assert len(orch.texts) == 2
    assert "- b (" in orch.texts[1] and "- a (" not in orch.texts[1]


def test_a_second_question_starts_at_the_first_level(tmp_path: Path) -> None:
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator()
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    _at(clock, 6)
    watch.tick()  # the reminder
    hc.answers[ITEM_A] = _asks(clock.now)  # answered, and at once asked again
    watch.tick()
    assert len(orch.texts) == 3 and "question, 0m, reminder at 5m." in orch.texts[2]


def test_duplicate_reads_and_a_wait_that_comes_back_give_nothing_new(tmp_path: Path) -> None:
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator()
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    for _ in range(3):
        watch.tick()
        clock.sleep(15)
    asks = hc.answers.pop(ITEM_A)
    hc.answers[ITEM_A] = act.Seen(status="absent")
    watch.tick()
    hc.answers[ITEM_A] = asks
    clock.sleep(15)
    watch.tick()
    assert len(orch.texts) == 1


def test_an_unread_session_keeps_its_deadlines_and_says_when_it_was_confirmed(
    tmp_path: Path,
) -> None:
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator()
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    hc.fail = RuntimeError("hc is not on PATH")
    _at(clock, 5)
    watch.tick()
    assert len(orch.texts) == 2
    assert "question, 5m, escalation at 15m, last confirmed 10:00 UTC." in orch.texts[1]


def test_a_wait_outside_the_counted_set_gets_notices(tmp_path: Path) -> None:
    closing = _flight().model_copy(update={"counted": False})
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator()
    watch, _, _ = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((closing,), frozenset({REPO})))
    watch.tick()
    assert len(orch.texts) == 1


def test_without_write_or_a_scope_id_no_notice_is_given(tmp_path: Path) -> None:
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator()
    plan, _, plan_said = _watch(tmp_path, hc, orch, write=False)
    plan.publish(act.Published((_flight(),), frozenset({REPO})))
    plan.tick()
    clock, said = Clock(), Said()
    bare = SessionWatch(tmp_path, clock, clock.sleep, _access(hc, orch), said)
    bare.publish(act.Published((_flight(),), frozenset({REPO})))
    bare.tick()
    assert orch.texts == []
    assert said.kinds("wait")[0].startswith("wait: a") and plan_said.kinds("wait")


# ------------------------------------------------------------------ the alert command (R15)


def test_the_alert_command_runs_for_an_escalation_and_a_failure_is_one_warning(
    tmp_path: Path,
) -> None:
    hc = Runner({ITEM_A: _asks(), ITEM_B: _b_asks()})
    alert = AlertCommand(fails="exit 3: no notifier")
    watch, clock, said = _watch(tmp_path, hc, Orchestrator(), alert=alert)
    watch.publish(_both())
    watch.tick()
    _at(clock, 5)
    watch.tick()
    assert alert.runs == []  # delivered, below escalation
    _at(clock, 15)
    watch.tick()
    _at(clock, 16)
    watch.tick()
    ((level, count, text),) = alert.runs
    assert (level, count) == ("escalation", 2) and "2 workers wait" in text
    assert said.kinds("transient") == [
        "session watch: the alert command failed for a (escalation), b (escalation): "
        "exit 3: no notifier"
    ]


def test_an_unsure_notice_runs_the_alert_command_once(tmp_path: Path) -> None:
    unsure = act.Delivery("uncertain", "hc send to terminal t5 gave no answer in time", "t5")
    hc, alert = Runner({ITEM_A: _asks()}), AlertCommand()
    watch, clock, said = _watch(tmp_path, hc, Orchestrator(unsure), alert=alert)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    for _ in range(3):
        watch.tick()
        clock.sleep(15)
    assert [run[:2] for run in alert.runs] == [("new", 1)]
    assert (
        "new notice unsure: hc send to terminal t5 gave no answer in time" in said.kinds("wait")[0]
    )


# ------------------------------------------------------------------ no text (R17)


def test_no_notice_line_or_file_holds_the_question_text(tmp_path: Path) -> None:
    from fr.commands.triage_kanban_cmd import seen_of
    from fr_herdr.hc_runner import observation_of

    info = json.loads((HC / "omp-blocked-question.json").read_text())
    question = info["status"]["msg"]
    seen = seen_of(observation_of(info))
    hc, orch = Runner({ITEM_A: seen}), Orchestrator()
    alert = AlertCommand()
    watch, clock, said = _watch(tmp_path, hc, orch, alert=alert)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    assert seen.changed_at is not None
    for minutes in (0, 5, 15):  # from the time the capture's form opened
        clock.now = seen.changed_at + timedelta(minutes=minutes)
        watch.tick()
    record = act.load(tmp_path)[0]
    shown = [
        *orch.texts, *(line for _, line in said), *(r[2] for r in alert.runs),
        (tmp_path / act.ACTIVITY_FILE).read_text(),
        *(row.text for row in act.wait_rows(record, clock.now)),
        *act.card_lines(record, clock.now).values(), *act.status_lines(record, clock.now),
    ]  # fmt: skip
    assert len(orch.texts) == 3
    assert all(question not in text for text in shown)


# ------------------------------------------------------------------ a send that hangs


def test_a_send_that_hangs_stops_no_observation_nor_outlives_the_stop(tmp_path: Path) -> None:
    entered, release = threading.Event(), threading.Event()

    class Hangs(Orchestrator):
        def __call__(self, scope_id: str, text: str) -> act.Delivery:
            self.texts.append(text)
            entered.set()
            release.wait(5)
            return DELIVERED

    reads: list[int] = []
    answers = {ITEM_A: _asks()}

    def reader(items: Iterable[act.Item]) -> Mapping[str, act.Seen]:
        reads.append(1)
        return {i.id: answers[i.id] for i in items if i.id in answers}

    clock, said = Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, None, _access(reader, Hangs()), said, scope_id=SCOPE,
        interval=0.01, stop_limit=0.2,
    )  # fmt: skip
    watch.publish(_both())
    watch.start()
    assert entered.wait(5)
    answers[ITEM_B] = _b_asks()  # a second wait while the first notice hangs
    assert _until(lambda: "b" in _levels_or_none(tmp_path))
    assert watch.stop() is False
    assert "a notice is still being sent" in said.kinds("transient")[-1]
    saved = (tmp_path / act.ACTIVITY_FILE).read_text()
    release.set()
    threading.Event().wait(0.1)
    assert (tmp_path / act.ACTIVITY_FILE).read_text() == saved  # nothing given or saved after
    assert all("delivered to" not in line for line in said.kinds("wait"))


def _levels_or_none(tmp_path: Path) -> dict[str, Any]:
    record, _ = act.load(tmp_path)
    return {
        b: [w.sending for w in act.open_waits(e)]
        for b, e in record.batches.items()
        if act.open_waits(e)
    }


def test_once_the_sent_notice_finishes_in_the_thread_its_result_is_saved(tmp_path: Path) -> None:
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator()
    clock, said = Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, None, _access(hc, orch), said, scope_id=SCOPE, interval=0.01,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()

    def delivered() -> bool:
        entry = act.load(tmp_path)[0].batches.get("a")
        return entry is not None and entry.waits[0].delivery == "delivered"

    assert _until(delivered)
    assert watch.stop()
    assert len(orch.texts) == 1 and "new notice delivered to t5" in said.kinds("wait")[0]


def test_a_stop_that_cannot_save_the_last_outcome_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r12: the save's own warning may have been said already, and it says that no
    notice went out; the stop names the outcome that is lost."""
    entered, release = threading.Event(), threading.Event()

    class Holds(Orchestrator):
        def __call__(self, scope_id: str, text: str) -> act.Delivery:
            entered.set()
            release.wait(5)
            return DELIVERED

    hc, clock, said = Runner({ITEM_A: _asks()}), Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, None, _access(hc, Holds()), said, scope_id=SCOPE, interval=0.01,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()
    assert entered.wait(5)

    def full(*args: Any) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(act, "save", full)
    assert _until(lambda: any("could not be saved" in line for line in said.kinds("transient")))
    stopping = threading.Thread(target=watch.stop)
    stopping.start()
    release.set()
    stopping.join(5)
    assert "the outcome of the last notice was not saved" in said.kinds("transient")[-1]


@pytest.mark.parametrize("saved", [False, True], ids=["still full", "room again"])
def test_a_stop_with_no_thread_settles_an_outcome_that_was_not_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, saved: bool
) -> None:
    """l-errors-r14: `--once --yes`, the disk full between the send and its outcome's save."""
    real, saves, room = act.save, [0], [False]

    def save(state_dir: Path, record: act.Record) -> None:
        saves[0] += 1
        if saves[0] > 1 and not room[0]:
            raise OSError(28, "No space left on device")
        real(state_dir, record)

    monkeypatch.setattr(act, "save", save)
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator()
    watch, _, said = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    assert len(orch.texts) == 1 and said.kinds("wait") == []
    room[0] = saved
    assert watch.stop()
    warned = "the outcome of the last notice was not saved" in said.kinds("transient")[-1]
    assert warned is not saved
    wait = act.load(tmp_path)[0].batches["a"].waits[0]
    assert (wait.delivery, wait.sending) == (("delivered", None) if saved else (None, "new"))


def test_a_notice_that_arrives_while_the_stop_waits_is_saved_as_delivered(tmp_path: Path) -> None:
    """The watcher's thread has ended: the stop itself records the outcome, so the next start
    neither calls it unsure nor runs the alert command for it."""
    entered, release = threading.Event(), threading.Event()

    class Holds(Orchestrator):
        def __call__(self, scope_id: str, text: str) -> act.Delivery:
            entered.set()
            release.wait(5)
            return DELIVERED

    def looking() -> set[threading.Thread]:
        return {t for t in threading.enumerate() if t.name == "fr-session-watch"}

    others = looking()
    hc, clock, said, alert = Runner({ITEM_A: _asks()}), Clock(), Said(), AlertCommand()
    watch = SessionWatch(
        tmp_path, clock, None, _access(hc, Holds()), said, scope_id=SCOPE, interval=0.01,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()
    assert entered.wait(5)
    stopped: list[bool] = []
    stopping = threading.Thread(target=lambda: stopped.append(watch.stop()))
    stopping.start()
    assert _until(lambda: not looking() - others)
    release.set()
    stopping.join(5)
    assert stopped == [True]
    assert act.load(tmp_path)[0].batches["a"].waits[0].delivery == "delivered"
    assert "new notice delivered to t5" in said.kinds("wait")[0]
    orch = Orchestrator()
    again, _, later = _watch(tmp_path, hc, orch, clock=clock, alert=alert)
    again.tick()
    assert (later, orch.texts, alert.runs) == ([], [], [])


def test_an_alerter_that_raises_may_have_typed_and_is_never_asked_again(tmp_path: Path) -> None:
    hc, orch, alert = Runner({ITEM_A: _asks()}), Orchestrator(RuntimeError("boom")), AlertCommand()
    watch, clock, said = _watch(tmp_path, hc, orch, alert=alert)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    for _ in range(3):
        assert watch.tick()
        clock.sleep(15)
    assert len(orch.texts) == 1
    assert act.load(tmp_path)[0].batches["a"].waits[0].delivery == "uncertain"
    (line,) = said.kinds("wait")
    assert "new notice unsure: the notice failed (RuntimeError)" in line
    assert [run[0] for run in alert.runs] == ["new"]


def test_an_alert_command_that_raises_may_have_run_and_is_not_run_again(tmp_path: Path) -> None:
    class Raises(AlertCommand):
        def __call__(self, level: act.Level, count: int, text: str) -> str | None:
            super().__call__(level, count, text)
            raise RuntimeError("boom")

    lost = act.Delivery("undelivered", "no live terminal is labelled", None)
    hc, alert = Runner({ITEM_A: _asks()}), Raises()
    watch, clock, said = _watch(tmp_path, hc, Orchestrator(lost), alert=alert)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    for _ in range(3):
        assert watch.tick()
        clock.sleep(15)
    assert len(alert.runs) == 1
    assert said.kinds("transient") == [
        "session watch: the alert command failed for a (new): RuntimeError"
    ]


# ------------------------------------------------------------------ two runners (R11)


@pytest.mark.parametrize("asks", [("new",), ("old", "new")], ids=["the second", "both"])
def test_a_batch_on_two_runners_is_told_through_the_one_that_reaches_the_orchestrator(
    tmp_path: Path, asks: tuple[str, ...]
) -> None:
    """A batch dispatched on a runner with no orchestrator, its conflict session on one that
    has one: the notice goes through the waiting session's runner that can give it."""
    items = tuple(act.Item(id=f"{REPO}/run/{r}", runner=r, repo=REPO) for r in ("old", "new"))
    flight = _flight().model_copy(update={"items": items})
    hc, orch, said = Runner({f"{REPO}/run/{r}": _asks() for r in asks}), Orchestrator(), Said()
    loads = {"old": _access(hc, "runner `old` cannot reach one"), "new": _access(hc, orch)}
    clock = Clock()
    watch = SessionWatch(
        tmp_path, clock, clock.sleep, lambda name: loads[name](name), said, scope_id=SCOPE,
    )  # fmt: skip
    watch.publish(act.Published((flight,), frozenset({REPO})))
    assert watch.tick()
    assert len(orch.texts) == 1 and orch.texts[0].count("- a (") == len(asks)
    assert all("new notice delivered to t5" in line for line in said.kinds("wait"))
    assert len(said.kinds("wait")) == len(asks)


# ------------------------------------------------------------------ where it shows (R14)


def test_the_row_the_card_and_drive_status_show_the_notice_and_the_orchestrator(
    tmp_path: Path,
) -> None:
    lost = act.Delivery("undelivered", "no live terminal is labelled fr_orchestrator=s-1a2b3c4d")
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator(lost, DELIVERED)
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    record = act.load(tmp_path)[0]
    state = "new notice undelivered: no live terminal is labelled fr_orchestrator=s-1a2b3c4d"
    (row,) = act.wait_rows(record, clock.now)
    assert row.text.endswith(f"; {state}")
    assert act.card_lines(record, clock.now)["a"].endswith(f"; {state}")
    lines = act.status_lines(record, clock.now)
    assert (
        lines[1] == "orchestrator: none (no live terminal is labelled fr_orchestrator=s-1a2b3c4d)"
    )
    assert lines[-1].endswith(f"; {state}")
    clock.sleep(15)
    watch.tick()
    record = act.load(tmp_path)[0]
    assert act.status_lines(record, clock.now)[1] == "orchestrator: terminal t5"
    assert act.wait_rows(record, clock.now)[0].text.endswith("; new notice delivered to t5")


def test_a_notice_that_goes_another_way_owes_the_pages_again(tmp_path: Path) -> None:
    """The wait itself does not change: with quiet passes only, the page would go on saying
    undelivered."""
    lost = act.Delivery("undelivered", "no live terminal is labelled", None)
    hc, orch = Runner({ITEM_A: _asks()}), Orchestrator(lost, DELIVERED)
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    assert watch.take_pages_owed()
    clock.sleep(15)
    watch.tick()
    assert watch.record.batches["a"].waits[0].delivery == "delivered"
    assert watch.take_pages_owed()
    clock.sleep(15)
    watch.tick()
    assert not watch.take_pages_owed()


def test_two_labelled_orchestrators_are_said_with_each_notice(tmp_path: Path) -> None:
    note = "2 terminals are labelled fr_orchestrator=s-1a2b3c4d (t5, t6): the label does not decide"
    hc = Runner({ITEM_A: _asks()})
    orch = Orchestrator(act.Delivery("delivered", terminal="t7", note=note))
    watch, clock, said = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    _at(clock, 5)
    watch.tick()
    assert all(line.endswith(f"delivered to t7 ({note})") for line in said.kinds("wait"))
    assert act.status_lines(watch.record, clock.now)[1] == f"orchestrator: terminal t7 ({note})"


# ------------------------------------------------------------------ review p2-r1 .. p2-r13


def test_an_undelivered_notice_is_tried_again_only_an_interval_later_in_the_thread(
    tmp_path: Path,
) -> None:
    """p2-r1: the sender's wake settles the outcome, but the retry waits `interval`."""
    from datetime import UTC, datetime

    lost = act.Delivery("undelivered", "a draft is in the input box of terminal t5", "t5")
    orch = Orchestrator(lost)
    said = Said()
    watch = SessionWatch(
        tmp_path, lambda: datetime.now(UTC), None, _access(Runner({ITEM_A: _asks()}), orch),
        said, scope_id=SCOPE, interval=0.3,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()
    threading.Event().wait(1.2)
    assert watch.stop()
    assert 2 <= len(orch.texts) <= 6, len(orch.texts)  # about one try each 0.3 s, not thousands
    (row,) = act.wait_rows(act.load(tmp_path)[0], datetime.now(UTC))
    assert "notice undelivered: a draft" in row.text  # never "being sent" in between


def test_a_kill_during_the_alert_command_keeps_the_undelivered_notice_and_runs_it_once(
    tmp_path: Path,
) -> None:
    """p2-r3: the delivery is saved, then the alert's intent, then the command runs."""
    lost = act.Delivery("undelivered", "a draft is in the input box of terminal t5", "t5")

    class Dies(AlertCommand):
        def __call__(self, level: act.Level, count: int, text: str) -> str | None:
            super().__call__(level, count, text)
            raise KeyboardInterrupt

    hc, dies = Runner({ITEM_A: _asks(T0 - timedelta(minutes=16))}), Dies()
    watch, clock, _ = _watch(tmp_path, hc, Orchestrator(lost), alert=dies)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    with pytest.raises(KeyboardInterrupt):
        watch.tick()
    (wait,) = act.load(tmp_path)[0].batches["a"].waits
    assert (wait.delivery, wait.level, wait.alerting) == ("undelivered", "escalation", "escalation")
    alert, orch = AlertCommand(), Orchestrator()
    again, _, said = _watch(tmp_path, hc, orch, clock=clock, alert=alert)
    assert [x for x in said.kinds("wait") if "cut at the last stop" in x] != []
    clock.sleep(15)
    again.tick()
    again.tick()
    assert len(orch.texts) == 1  # the undelivered notice is tried again and arrives
    assert alert.runs == [] and len(dies.runs) == 1  # the alert command never runs twice
    assert len([x for x in said.kinds("wait") if "cut at the last stop" in x]) == 1


def test_a_wait_that_ends_during_its_first_send_is_said_open_before_it_ends(
    tmp_path: Path,
) -> None:
    """p2-r5."""
    entered, release = threading.Event(), threading.Event()

    class Holds(Orchestrator):
        def __call__(self, scope_id: str, text: str) -> act.Delivery:
            entered.set()
            release.wait(5)
            return DELIVERED

    hc = Runner({ITEM_A: _asks()})
    clock, said = Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, None, _access(hc, Holds()), said, scope_id=SCOPE, interval=0.01,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()
    assert entered.wait(5)
    hc.answers[ITEM_A] = act.Seen(status="working", changed_at=T0)
    assert _until(lambda: any("wait ended" in x for x in said.kinds("wait")))
    release.set()
    assert _until(lambda: any("delivered to t5" in x for x in said.kinds("wait")))
    assert watch.stop()
    lines = said.kinds("wait")
    assert lines[0].startswith("wait: a") and lines[1].startswith("wait ended: a"), lines
    assert lines[2].startswith("notice for a wait that ended: a"), lines


def test_a_sender_thread_that_cannot_start_is_an_undelivered_notice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r10: nothing is pending forever, and the stop does not raise."""
    real = threading.Thread.start

    def start(self: threading.Thread) -> None:
        if self.name == "fr-session-notice" and not getattr(start, "done", False):
            start.done = True  # type: ignore[attr-defined]
            raise RuntimeError("can't start new thread")
        real(self)

    monkeypatch.setattr(threading.Thread, "start", start)
    from datetime import UTC, datetime

    orch, said = Orchestrator(), Said()
    watch = SessionWatch(
        tmp_path, lambda: datetime.now(UTC), None, _access(Runner({ITEM_A: _asks()}), orch),
        said, scope_id=SCOPE, interval=0.05,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()
    assert _until(lambda: len(orch.texts) == 1)  # tried again, in a thread that started
    assert watch.stop()
    assert "its thread did not start" in said.kinds("wait")[0]


def test_an_alert_command_whose_thread_cannot_start_did_not_run_and_runs_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r18: the clock stands, so the thread after the send's is the command's."""
    real, notices = threading.Thread.start, [0]

    def start(self: threading.Thread) -> None:
        if self.name == "fr-session-notice":
            notices[0] += 1
            if notices[0] == 2:
                raise RuntimeError("can't start new thread")
        real(self)

    monkeypatch.setattr(threading.Thread, "start", start)
    lost = act.Delivery("undelivered", "no live terminal is labelled", None)
    hc, orch, alert = Runner({ITEM_A: _asks()}), Orchestrator(lost), AlertCommand()
    said = Said()
    watch = SessionWatch(
        tmp_path, Clock(), None, _access(hc, orch), said, scope_id=SCOPE, interval=0.01,
        alert_command=lambda: alert,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()

    def alerted() -> bool:
        entry = act.load(tmp_path)[0].batches.get("a")
        return entry is not None and entry.waits[0].alerted == "new"

    assert _until(alerted)
    assert watch.stop()
    assert [run[0] for run in alert.runs] == ["new"], "owed again, and run once"
    (line,) = said.kinds("transient")
    assert "the alert command did not run: its thread did not start" in line


def test_a_clock_behind_a_waits_start_gives_the_first_level(tmp_path: Path) -> None:
    """p2-r11."""
    hc, orch = Runner({ITEM_A: _asks(T0 + timedelta(seconds=6))}), Orchestrator()
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    assert watch.tick()
    assert "question, 0m, reminder at 5m." in orch.texts[0]
    wait = watch.record.batches["a"].waits[0]
    assert act.reached(wait, wait.start - timedelta(seconds=6)) == "new"


def test_no_notice_starts_once_the_stop_was_asked_for(tmp_path: Path) -> None:
    """p2-r12: a stop during a tick's read gives nothing more; the next start gives it."""
    orch = Orchestrator()
    holder: list[SessionWatch] = []

    def reads(items: Iterable[act.Item]) -> Mapping[str, act.Seen]:
        holder[0].stop()
        return {ITEM_A: _asks()}

    clock = Clock()
    watch = SessionWatch(
        tmp_path, clock, clock.sleep, _access(reads, orch), Said(), scope_id=SCOPE,
    )  # fmt: skip
    holder.append(watch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    assert watch.tick()
    assert orch.texts == []


def test_with_no_alert_command_no_level_counts_as_alerted_and_a_later_one_runs(
    tmp_path: Path,
) -> None:
    """p2-r13: the command is read for each notice; a broken one is one warning."""
    lost = act.Delivery("undelivered", "no live terminal is labelled fr_orchestrator", None)
    hc, alert = Runner({ITEM_A: _asks(T0 - timedelta(minutes=16))}), AlertCommand()
    command: list[Any] = [None]

    def loader() -> Any:
        if isinstance(command[0], Exception):
            raise command[0]
        return command[0]

    clock, said = Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, clock.sleep, _access(hc, Orchestrator(lost)), said, scope_id=SCOPE,
        alert_command=loader,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    assert watch.record.batches["a"].waits[0].alerted is None
    command[0] = RuntimeError("/state/scope.yaml is not usable")
    for _ in range(2):
        clock.sleep(15)
        watch.tick()
    assert said.kinds("transient") == [
        "session watch: the alert command was not read: /state/scope.yaml is not usable"
    ]
    command[0] = alert
    clock.sleep(15)
    watch.tick()
    assert [run[:2] for run in alert.runs] == [("escalation", 1)]


# ------------------------------------------------------------------ review p2-r15, p2-r16


@pytest.mark.parametrize("how", ["answered", "left"])
def test_a_late_undelivered_outcome_of_an_ended_wait_says_it_ended_and_no_retry(
    tmp_path: Path, how: str
) -> None:
    """p2-r15: the wait ended while its notice was held; nothing is tried again."""
    entered, release = threading.Event(), threading.Event()
    refused = act.Delivery("undelivered", "hc refused the send to terminal t5 (blocked)", "t5")

    class Holds(Orchestrator):
        def __call__(self, scope_id: str, text: str) -> act.Delivery:
            self.texts.append(text)
            entered.set()
            release.wait(5)
            return refused

    hc, orch = Runner({ITEM_A: _asks()}), Holds()
    clock, said = Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, None, _access(hc, orch), said, scope_id=SCOPE, interval=0.01,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()
    assert entered.wait(5)
    if how == "answered":
        hc.answers[ITEM_A] = act.Seen(status="working", changed_at=T0)
    else:
        watch.publish(act.Published((), frozenset({REPO})))  # the batch left flight
    assert _until(lambda: any("wait ended" in x for x in said.kinds("wait")))
    release.set()
    assert _until(lambda: any("undelivered" in x for x in said.kinds("wait")))
    assert watch.stop()
    (late,) = [x for x in said.kinds("wait") if "undelivered" in x]
    assert late.startswith("notice for a wait that ended: a"), late
    assert "fr tries again" not in late
    assert len(orch.texts) == 1


def test_a_clock_that_steps_back_does_not_hold_a_retry_back(tmp_path: Path) -> None:
    """p2-r16."""
    draft = act.Delivery("undelivered", "a draft is in the input box of terminal t5", "t5")
    hc, orch = Runner({ITEM_A: _asks(T0 - timedelta(minutes=20))}), Orchestrator(draft)
    watch, clock, _ = _watch(tmp_path, hc, orch)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    clock.now = T0 - timedelta(minutes=10)  # the host's clock is corrected back
    watch.tick()
    assert len(orch.texts) == 2


# ------------------------------------------------------------------ the failures (l-errors)


def test_a_cut_notice_whose_first_save_fails_silences_no_later_notice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r1: the state folder is full at the driver's start, for one write."""
    hc = Runner({ITEM_A: _asks()})
    watch, clock, _ = _watch(tmp_path, hc, Orchestrator(KeyboardInterrupt()))
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    with pytest.raises(KeyboardInterrupt):
        watch.tick()

    def full(state_dir: Path, record: act.Record) -> None:
        raise OSError(28, "No space left on device")

    orch, alert = Orchestrator(), AlertCommand()
    with monkeypatch.context() as m:
        m.setattr(act, "save", full)
        again, _, said = _watch(tmp_path, hc, orch, clock=clock, alert=alert)
    assert "No space left on device" in said.kinds("transient")[0]
    _at(clock, 1)
    assert again.tick()
    assert act.load(tmp_path)[0].batches["a"].waits[0].delivery == "uncertain"
    assert orch.texts == [] and [run[0] for run in alert.runs] == ["new"]
    for minutes in (6, 16):
        _at(clock, minutes)
        again.tick()
    assert len(orch.texts) == 2 and _levels(again) == {"a": "escalation"}


def test_a_wait_that_ends_while_saves_fail_is_still_said_open_before_it_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-simplicity-r1: what a tick could not save it says once it can, in the same order."""
    entered, release, full = threading.Event(), threading.Event(), threading.Event()
    failed = threading.Event()
    real = act.save

    class Holds(Orchestrator):
        def __call__(self, scope_id: str, text: str) -> act.Delivery:
            entered.set()
            release.wait(5)
            return DELIVERED

    def save(state_dir: Path, record: act.Record) -> None:
        if full.is_set():
            failed.set()
            raise OSError(28, "No space left on device")
        real(state_dir, record)

    monkeypatch.setattr(act, "save", save)
    hc, clock, said = Runner({ITEM_A: _asks()}), Clock(), Said()
    watch = SessionWatch(
        tmp_path, clock, None, _access(hc, Holds()), said, scope_id=SCOPE, interval=0.01,
    )  # fmt: skip
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.start()
    assert entered.wait(5)
    full.set()
    hc.answers[ITEM_A] = act.Seen(status="working", changed_at=T0)
    asked = len(hc.asked)
    assert _until(lambda: len(hc.asked) >= asked + 3) and failed.is_set()
    assert said.kinds("wait") == []
    full.clear()
    assert _until(lambda: len(said.kinds("wait")) == 2)
    release.set()
    assert watch.stop()
    lines = said.kinds("wait")
    assert lines[0].startswith("wait: a") and lines[1].startswith("wait ended: a"), lines


def test_each_levels_alert_failure_is_said_and_shown_in_drive_status(tmp_path: Path) -> None:
    """l-errors-r5: a webhook that fails for every level is said for every level."""
    lost = act.Delivery("undelivered", "no live terminal is labelled", None)
    hc, alert = Runner({ITEM_A: _asks()}), AlertCommand(fails="curl exited 22")
    watch, clock, said = _watch(tmp_path, hc, Orchestrator(lost), alert=alert)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    for minutes in (0, 1, 5, 6, 15, 16):
        _at(clock, minutes)
        watch.tick()
        status = act.status_lines(act.load(tmp_path)[0], clock.now)[-1]
        assert status.endswith("; the alert command failed: curl exited 22"), status
    assert said.kinds("transient") == [
        f"session watch: the alert command failed for a ({level}): curl exited 22"
        for level in act.LEVELS
    ]
    assert all("alert command" not in line for line in said.kinds("wait"))


def test_an_alert_command_that_works_again_leaves_no_failure_shown(tmp_path: Path) -> None:
    lost = act.Delivery("undelivered", "no live terminal is labelled", None)
    hc, alert = Runner({ITEM_A: _asks()}), AlertCommand(fails="curl exited 22")
    watch, clock, _ = _watch(tmp_path, hc, Orchestrator(lost), alert=alert)
    watch.publish(act.Published((_flight(),), frozenset({REPO})))
    watch.tick()
    alert.fails = None
    _at(clock, 5)
    watch.tick()
    assert "alert command" not in act.status_lines(watch.record, clock.now)[-1]
