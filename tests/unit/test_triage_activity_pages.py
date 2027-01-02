# ruff: noqa: F811 - pytest fixtures imported from the sibling test modules
"""What each batch in flight does, on the pages (spec 2026-12-batch-operator-wait-alerts R1,
R8, R19): "Needs you now", the batch's card, and the record observed in memory by a page.

The state is `test_triage_batch_drive_cmd`'s world with one dispatched batch; its runner
observes the session this file sets. No page writes `activity.json`.
"""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
import pytest
from fr.commands import triage_kanban_cmd
from fr.commands.triage_cmd import write_overview
from fr.commands.triage_kanban_cmd import write_board
from fr.triage import activity
from fr.triage.model import load_facts
from fr.triage.views import needs_you
from fr_dispatch.protocols import SessionObservation
from fr_herdr.hc_runner import HerdrCoreRunner

from tests.unit.test_claude_cloud_status import SCOPE_OF, _one_dispatched
from tests.unit.test_hc_runner import (  # noqa: F401 - fixtures
    FakeApp,
    FakeHc,
    _fixture,
    _put,
    app,
    hc,
)
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401
    REPO,
    World,
    _batch,
    _dispatch_event,
    _state,
    world_fixture,
)
from tests.unit.test_triage_kanban_cmd import _Inspector

B1 = f"{REPO}/run/batch-b1"
NOW = datetime(2026, 10, 2, 12, 0, tzinfo=UTC)
ASKS = activity.Seen(
    status="blocked",
    reason="question",
    changed_at=NOW - timedelta(minutes=7),
    handle="t12",
    where="drive-wave-1 / batch-b1",
    reach="hc attach t12",
)
ROW = (
    f"batch b1 ({REPO}#1) waits for your answer (question) 7m; "
    'tab "drive-wave-1 / batch-b1"; reach it: hc attach t12'
)


def _record(seen: activity.Seen | None = ASKS, at: datetime = NOW) -> activity.Record:
    flight = activity.Flight(
        batch="b1",
        repo=REPO,
        issues=(f"{REPO}#1",),
        forge=activity.Forge(read_at=at),
        items=(activity.Item(id=B1, runner="fake", repo=REPO),),
    )
    record, _ = activity.observe(
        activity.Record(), activity.Published((flight,), frozenset({REPO})),
        {B1: seen} if seen is not None else {}, at,
    )  # fmt: skip
    return record


class Observing(_Inspector):
    def __init__(self, seen: dict[str, SessionObservation]) -> None:
        super().__init__({k: v.status for k, v in seen.items()})
        self.seen = seen

    def observe_sessions(self, items: Any) -> dict[str, SessionObservation]:
        return {i.id: self.seen[i.id] for i in items if i.id in self.seen}


def _observation(seen: activity.Seen) -> SessionObservation:
    return SessionObservation(**seen.model_dump())


# ------------------------------------------------------------------ Needs you now


def test_one_operator_wait_row_per_open_wait_and_no_blocked_row_for_its_session(
    tmp_path: Path,
) -> None:
    facts, judgements = _one_dispatched(tmp_path)
    rows = activity.wait_rows(_record(), NOW)
    needs = needs_you(facts, judgements, session_notes={B1: "question"}, waits=rows)
    (wait,) = [n for n in needs if n.kind == "operator-wait"]
    assert (wait.ref, wait.text, wait.href) == ("b1", ROW, "#batch-b1")
    assert [n for n in needs if n.kind == "session-blocked"] == []


@pytest.mark.parametrize(
    ("note", "added"),
    [
        ("question", ""),
        ("question; hidden, in no Herdr tab", "; hidden, in no Herdr tab"),
        ("error: crashed; hidden, in no Herdr tab", ""),  # read after the wait was: not its own
    ],
)
def test_a_waits_row_adds_its_sessions_note_after_the_kind(
    tmp_path: Path, note: str, added: str
) -> None:
    facts, judgements = _one_dispatched(tmp_path)
    rows = activity.wait_rows(_record(), NOW)
    needs = needs_you(facts, judgements, session_notes={B1: note}, waits=rows)
    (wait,) = [n for n in needs if n.kind in ("operator-wait", "session-blocked")]
    assert wait.text == ROW + added


@pytest.mark.parametrize("window", ["tab", "no tab", "closed"])
def test_a_waiting_herdr_core_worker_says_its_age_and_whether_a_tab_shows_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hc: FakeHc, app: FakeApp, window: str
) -> None:
    """Both features on the pages, through the real runner: one row with the wait's age and,
    only when no tab shows the worker or fr cannot tell, the hidden note; the card's hint too;
    and the question's text nowhere."""
    facts, _ = _one_dispatched(tmp_path)
    asked = int((NOW - timedelta(minutes=7)).timestamp() * 1000)
    worker = SimpleNamespace(id=B1)
    address = _put(hc, worker, "omp-blocked-question.json", status_ms=asked)
    if window == "tab":
        app.show(address, hc.terminals[address]["name"])
    app.closed = window == "closed"
    monkeypatch.setattr("shutil.which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: HerdrCoreRunner())

    backlog = html.unescape(write_overview(SCOPE_OF(facts), tmp_path, now=NOW).path.read_text())
    board, _, _ = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    card = html.unescape(board.read_text())

    hidden = {
        "tab": None,
        "no tab": "hidden, in no Herdr tab; reach it with `hc attach",
        "closed": "fr cannot tell whether a Herdr tab shows it",
    }[window]
    row = f"batch b1 ({REPO}#1) waits for your answer (question) 7m; "
    (line,) = [x for x in backlog.splitlines() if row in x]
    assert "session is blocked" not in backlog
    assert f"reach it: hc attach {address}" in line
    if hidden is None:
        assert "Herdr tab" not in backlog + card
    else:
        assert hidden in line and f"session blocked: question; {hidden}" in card
    text = _fixture("omp-blocked-question.json")["status"]["msg"]
    assert text not in backlog + card


def test_a_cloud_sessions_blocked_row_is_unchanged(tmp_path: Path) -> None:
    facts, judgements = _one_dispatched(tmp_path)
    needs = needs_you(facts, judgements, session_notes={B1: "approve the push"}, waits=())
    (row,) = [n for n in needs if n.kind in ("session-blocked", "operator-wait")]
    assert (row.kind, row.text) == (
        "session-blocked",
        "batch b1's session is blocked: approve the push",
    )


# ------------------------------------------------------------------ the pages


def _card_line(page: str) -> str:
    """The dwell line of b1's card."""
    found = re.search(r'id="card-b1".*?<span class="dwell">(.*?)</span>', page, re.S)
    assert found is not None
    return html.unescape(found.group(1))


def test_the_card_shows_one_age_per_fact_and_no_second_waits_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, judgements = _one_dispatched(tmp_path)
    monkeypatch.setattr(
        triage_kanban_cmd, "load_runner", lambda name: Observing({B1: _observation(ASKS)})
    )
    out, _, _ = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    line = _card_line(out.read_text())
    assert line.endswith("· waits for your answer (question) 7m"), line
    assert line.count("waits for") == 1 and line.startswith("in "), line


def test_a_card_with_no_activity_keeps_its_dwell_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, judgements = _one_dispatched(tmp_path)
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: _Inspector({}))
    out, _, _ = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    assert "session gone" in _card_line(out.read_text())  # the runner holds none: a fact


def test_a_page_observes_the_record_with_its_own_reads_and_leaves_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R19: the page shows what the sessions do now; `activity.json` is the watcher's alone."""
    facts, judgements = _one_dispatched(tmp_path)
    activity.save(tmp_path, _record(at=NOW - timedelta(minutes=5)))
    before = (tmp_path / activity.ACTIVITY_FILE).read_bytes()
    answered = SessionObservation(status="working", changed_at=NOW, handle="t12")
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: Observing({B1: answered}))
    board, _, _ = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    backlog = write_overview(SCOPE_OF(facts), tmp_path, now=NOW).path.read_text()
    assert "working" in _card_line(board.read_text())
    assert "waits for your answer" not in html.unescape(backlog)
    assert (tmp_path / activity.ACTIVITY_FILE).read_bytes() == before


def test_with_no_session_read_the_page_shows_the_record_with_its_age(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, judgements = _one_dispatched(tmp_path)
    activity.save(tmp_path, _record(at=NOW - timedelta(minutes=5)))

    def broken(name: str) -> Any:
        raise RuntimeError("no such runner here")

    monkeypatch.setattr(triage_kanban_cmd, "load_runner", broken)
    backlog = html.unescape(write_overview(SCOPE_OF(facts), tmp_path, now=NOW).path.read_text())
    assert f"{ROW.split(';')[0]}, last seen 11:55 UTC" in backlog
    assert "it shows the driver's record, last read 5m ago" in backlog


@pytest.mark.parametrize("recorded", [False, True])
def test_the_backlog_says_why_no_session_could_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, recorded: bool
) -> None:
    """l-errors-r13: with hc down and no record, an empty list is not "nothing waits"."""
    facts, judgements = _one_dispatched(tmp_path)
    if recorded:
        activity.save(tmp_path, _record(at=NOW - timedelta(minutes=5)))

    class Down(Observing):
        def observe_sessions(self, items: Any) -> dict[str, SessionObservation]:
            raise RuntimeError("hc is not on PATH")

    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: Down({}))
    backlog = html.unescape(write_overview(SCOPE_OF(facts), tmp_path, now=NOW).path.read_text())
    assert "failed to report sessions; it said: “hc is not on PATH”" in backlog
    assert ("it shows the driver's record, last read 5m ago" in backlog) is recorded


@pytest.mark.parametrize(
    ("hours", "said"), [(0, ""), (10, ", step read 10h 0m ago")], ids=["as read", "old"]
)
def test_a_card_says_a_steps_age_as_drive_status_does(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hours: int, said: str
) -> None:
    """l-errors-r18: a page reads no step, so it judges the step by the driver's last read."""
    facts, judgements = _one_dispatched(tmp_path)
    works = SessionObservation(status="working", changed_at=NOW - timedelta(minutes=7))
    record = _record(activity.Seen(**vars(works)))
    read = NOW if hours else NOW - timedelta(minutes=20)  # quiet passes since
    forge = activity.Forge(
        read_at=read, step="implement-phase", step_read_at=read - timedelta(hours=hours)
    )
    entry = record.batches["b1"]
    flight = entry.flight.model_copy(update={"forge": forge})
    entry = entry.model_copy(update={"flight": flight})
    record = record.model_copy(update={"batches": {"b1": entry}})
    activity.save(tmp_path, record)
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: Observing({B1: works}))
    out, _, _ = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    line = f"working: implementing 7m{said}"
    assert _card_line(out.read_text()).endswith(f" · {line}")
    assert activity.status_lines(record, NOW)[-1] == f"    {line}"


def test_with_no_record_the_card_has_the_pages_own_forge_facts_and_no_ages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r8: no driver keeps a record here (a cloud-driven scope, another host): the card's
    facts come from the page's own facts, and none has an age it cannot know."""
    world = World()
    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1])
    world.all_checks[101] = {"pass": 0, "fail": 0, "pending": 1}
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")))
    facts = load_facts(tmp_path / "facts.json")
    idle = SessionObservation(status="idle", handle="t12")  # a runner that gives no time
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: Observing({B1: idle}))
    out, _, _ = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    column, facts_part = _card_line(out.read_text()).split(" · ", 1)
    assert column.startswith("in ")  # the dwell line's column part, as before
    assert facts_part == "CI running, age unknown"


def test_a_runner_the_backlog_does_not_ask_adds_no_unread_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r16: classic herdr gives no notes and no observations, so the Backlog asks it
    nothing; that is no failed read."""
    facts, judgements = _one_dispatched(tmp_path)
    activity.save(tmp_path, _record(at=NOW - timedelta(minutes=5)))
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: _Inspector({}))
    backlog = html.unescape(write_overview(SCOPE_OF(facts), tmp_path, now=NOW).path.read_text())
    assert "could not be read here" not in backlog


def test_the_backlog_lists_a_wait_the_page_reads_though_no_driver_kept_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, judgements = _one_dispatched(tmp_path)
    monkeypatch.setattr(
        triage_kanban_cmd, "load_runner", lambda name: Observing({B1: _observation(ASKS)})
    )
    backlog = html.unescape(write_overview(SCOPE_OF(facts), tmp_path, now=NOW).path.read_text())
    assert ROW in backlog
    assert not (tmp_path / activity.ACTIVITY_FILE).exists()
