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
from typing import Any

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
import pytest
from fr.commands import triage_kanban_cmd
from fr.commands.triage_cmd import write_backlog
from fr.commands.triage_kanban_cmd import write_board
from fr.triage import activity
from fr.triage.views import needs_you
from fr_dispatch.protocols import SessionObservation

from tests.unit.test_claude_cloud_status import SCOPE_OF, _one_dispatched
from tests.unit.test_triage_batch_drive_cmd import REPO, World, world_fixture  # noqa: F401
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
    out, _ = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    line = _card_line(out.read_text())
    assert line.endswith("· waits for your answer (question) 7m"), line
    assert line.count("waits for") == 1 and line.startswith("in "), line


def test_a_card_with_no_activity_keeps_its_dwell_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, judgements = _one_dispatched(tmp_path)
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: _Inspector({}))
    out, _ = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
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
    board, _ = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    backlog = write_backlog(SCOPE_OF(facts), tmp_path, now=NOW).path.read_text()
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
    backlog = html.unescape(write_backlog(SCOPE_OF(facts), tmp_path, now=NOW).path.read_text())
    assert f"{ROW.split(';')[0]}, last seen 11:55 UTC" in backlog
    assert "the driver's record of 5m ago" in backlog


def test_the_backlog_lists_a_wait_the_page_reads_though_no_driver_kept_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, judgements = _one_dispatched(tmp_path)
    monkeypatch.setattr(
        triage_kanban_cmd, "load_runner", lambda name: Observing({B1: _observation(ASKS)})
    )
    backlog = html.unescape(write_backlog(SCOPE_OF(facts), tmp_path, now=NOW).path.read_text())
    assert ROW in backlog
    assert not (tmp_path / activity.ACTIVITY_FILE).exists()
