# ruff: noqa: F811 - pytest fixtures imported from the sibling test modules
"""The copy `--publish` hands out (spec 2027-01-batch-wave-operations R20, R25): a second board
and render that is never given a source a session fills, so none of their values reaches it,
the file handed to the command is still `batches.html`, and nothing is rendered twice without
a `publish` command. Every caller hands over the same function.
"""

from __future__ import annotations

import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
import pytest
import yaml
from fr.commands import triage_kanban_cmd
from fr.commands.triage_kanban_cmd import Written, publish, write_board
from fr.triage import activity, drive_limits, dwell, operations_render
from fr.triage.drive_log import DriveLog
from fr.triage.kanban import build_board
from fr.triage.model import Scope
from fr.triage.operations_render import render_operations
from fr_dispatch.protocols import SessionObservation

from tests.unit.test_claude_cloud_status import SCOPE_OF, _one_dispatched
from tests.unit.test_triage_activity_pages import B1, Observing
from tests.unit.test_triage_batch_drive_cmd import REPO
from tests.unit.triage_kanban_fixtures import world

NOW = datetime(2026, 10, 2, 12, 0, tzinfo=UTC)
MARK = "planted-marker"


class _Everything(Observing):
    """A runner whose every answer carries the marker: a blocked session's place and command,
    its handle and its note."""

    def session_notes(self, items: Any) -> dict[str, str]:
        return {i.id: f"note {MARK}-note" for i in items}


def _plant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A marker in every source a session fills: the runner's reads and notes, the activity
    record, the dwell ledger, the last driver's limits record and the driver's log."""
    seen = SessionObservation(
        status="blocked", reason="question", changed_at=NOW - timedelta(minutes=7),
        handle=f"{MARK}-handle", where=f"{MARK}-tab", reach=f"hc attach {MARK}-reach",
        background=True,
    )  # fmt: skip
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: _Everything({B1: seen}))
    flight = activity.Flight(
        batch="b1", repo=REPO, issues=(f"{REPO}#1",), forge=activity.Forge(read_at=NOW),
        items=(activity.Item(id=B1, runner=f"{MARK}-runner", repo=REPO),),
    )  # fmt: skip
    record, _ = activity.observe(
        activity.Record(orchestrator=f"{MARK}-orchestrator"),
        activity.Published((flight,), frozenset({REPO})),
        {B1: activity.Seen(**vars(seen))}, NOW - timedelta(minutes=5),
    )  # fmt: skip
    activity.save(tmp_path, record)
    drive_limits.save_record(
        tmp_path,
        drive_limits.Record(
            at=NOW, max_inflight=1, max_workers=1, outstanding={"b1": "working"},
            workers={f"{MARK}-worker": "working"}, watched=(f"{MARK}-watched",),
        ),
    )  # fmt: skip
    DriveLog(tmp_path).append("wait", f"wait: b1 tab {MARK}-log", NOW - timedelta(hours=1))


def test_the_copy_holds_nothing_a_session_fills(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _one_dispatched(tmp_path)
    facts, _ = _one_dispatched(tmp_path)
    _plant(tmp_path, monkeypatch)
    written = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=True)
    page = written.path.read_text(encoding="utf-8")
    assert (tmp_path / dwell.DWELL_FILE).is_file()
    for planted in ("tab", "reach", "note", "log"):
        assert f"{MARK}-{planted}" in page, planted  # the page shows each source
    copy = written.copy()
    assert MARK not in copy
    for gone in ('class="pill status-', 'class="pill wait-', 'class="jump"', 'class="dwell"',
                 'id="wave-time"', 'id="activity"', "<h4>Session</h4>", 'data-inspect="',
                 "<template", "Limits", 'class="card-inspect"'):  # fmt: skip
        assert gone not in copy, gone
    for kept in ('id="flow"', 'class="stage-words"', 'id="kanban"', 'class="card',
                 'href="https://github.com/'):  # fmt: skip
        assert kept in copy, kept
    party = re.search(r'<td class="party" data-label="waits for">([^<]*)</td>', copy)
    assert party and party.group(1) == "not shown"
    assert '<td class="for" data-label="for">not shown</td>' in copy


def test_the_copy_keeps_stages_pr_ci_queue_gates_and_the_merge_time() -> None:
    """R20: a gate's party is you, with the PR's merge time the only age; a lane is you; a
    delivered PR whose checks run waits for CI; every other party is `not shown`."""
    f, jd, _, _ = world()
    board = build_board(f, jd)  # type: ignore[arg-type]
    copy = render_operations(
        board, scope_args=[], rendered_at=NOW, refresh=0, notes=[], published=True
    )
    parties = re.findall(r'<td class="party" data-label="waits for">([^<]*)</td>', copy)
    assert parties and set(parties) <= {
        "not shown", "you · reviewer", "you · developer", "you · devops", "you · tester",
        "other batches: p-queued", "CI", "the merge queue", "CI, then you · reviewer",
    }  # fmt: skip
    ages = re.findall(r'<td class="for" data-label="for">([^<]*)</td>', copy)
    assert ages and all(a == "not shown" for a in ages)
    assert "1 passed, 2 failed, 0 running" in copy  # o-red's PR CI
    assert 'data-inspect="' not in copy and "<template" not in copy


def test_a_gate_after_the_merge_dates_from_the_merge_alone() -> None:
    from dataclasses import replace

    from fr.triage.kanban import Gates
    from fr.triage.lanes import LaneVerdict

    f, jd, _, _ = world()
    board = build_board(f, jd)  # type: ignore[arg-type]
    card = board.card("c-none")
    gated = replace(card, gates=Gates(LaneVerdict("needs-tester", "gate"), ("tester",), ()))
    flow = operations_render.build_flow(
        replace(board, columns=(replace(board.columns[0], cards=(gated,)),)), None, None, NOW,
        published=True,
    )  # fmt: skip
    (row,) = flow.waves[0].rows
    assert row.owner.words == "you · tester"
    assert operations_render.since_words(row.owner.since, NOW) != "not shown"


def test_nothing_is_rendered_twice_without_a_publish_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, _ = _one_dispatched(tmp_path)
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: Observing({}))
    renders: list[bool] = []
    real = triage_kanban_cmd.render_operations

    def counted(*a: Any, **kw: Any) -> str:
        renders.append(bool(kw.get("published")))
        return real(*a, **kw)

    monkeypatch.setattr(triage_kanban_cmd, "render_operations", counted)
    monkeypatch.setattr("fr.triage.operations_copy.render_operations", counted)
    written = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    assert renders == [False]
    scope = Scope(kind="repo", target=REPO)
    assert publish(scope, tmp_path, written.copy, set())
    assert renders == [False], "no publish command: no copy"
    out = tmp_path / "published.txt"
    code = "import pathlib, sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2])"
    cfg = {"publish": [sys.executable, "-c", code, str(out), "{board}"]}
    (tmp_path / "scope.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert publish(scope, tmp_path, written.copy, set())
    assert renders == [False, True]
    assert Path(out.read_text()).name == "batches.html", "the name it is published under holds"


def test_the_watch_and_the_drivers_port_hand_publish_what_write_board_returned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The drive loop's supervisor is `test_triage_batch_supervise_cmd`'s."""
    from types import SimpleNamespace

    from fr.commands import triage_batch_cmd
    from fr.triage.wave_driver import WaveDriver

    from tests.unit.test_triage_kanban_cmd import _board, _setup, _Watch

    _Watch(tmp_path, monkeypatch, stop=2)
    _setup(tmp_path)
    returned: list[Any] = []
    handed: list[Any] = []
    wrapped = triage_kanban_cmd.write_board

    def write(*a: Any, **kw: Any) -> Written:
        written = wrapped(*a, **kw)
        returned.append(written.copy)
        return written

    monkeypatch.setattr(triage_kanban_cmd, "write_board", write)
    monkeypatch.setattr(triage_kanban_cmd, "publish", lambda s, t, c, f: handed.append(c) or True)
    code, said = _board(tmp_path, "--watch", "--publish", "--interval", "7")
    assert code == 0, said
    assert returned and handed == returned, "the watch"
    returned.clear()
    handed.clear()
    driver = SimpleNamespace(
        scope=SCOPE_OF(_one_dispatched(tmp_path)[0]), target=tmp_path, scope_args=[],
        workspace_prefix="p", adapter=SimpleNamespace(kind="host"), runner=None, _ci={},
        checkout_paths={}, board_failures=set(), publish_failures=set(),
        ports=triage_batch_cmd.command_ports(), _rerun_memo=None, _told=None,
    )  # fmt: skip
    assert WaveDriver._write_board(driver)  # type: ignore[arg-type]
    assert returned and handed == returned, "the driver's port"
