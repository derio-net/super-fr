# ruff: noqa: F811 - pytest fixtures imported from the sibling test modules
"""The copy `--publish` hands out (spec 2027-01-batch-wave-operations R20, R25): a second board
and render that is never given a source a session fills, so none of their values reaches it,
the file handed to the command is still `batches.html`, and nothing is rendered twice without
a `publish` command. Every caller hands over the same function.
"""

from __future__ import annotations

import html
import re
import sys
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
import pytest
import yaml
from fr.commands import triage_kanban_cmd
from fr.commands.triage_kanban_cmd import Written, publish, write_board
from fr.triage import (
    activity,
    drive_limits,
    driver_record,
    dwell,
    operations_copy,
    operations_render,
)
from fr.triage.drive_log import DriveLog
from fr.triage.kanban import (
    Board,
    ColumnView,
    GatedCard,
    Gates,
    QueueEntry,
    build_board,
    dependency_hint,
    lane_hint,
)
from fr.triage.lanes import LaneVerdict
from fr.triage.model import Scope
from fr.triage.operations import COPY_HINTS, PARTIES, Flow, PartyRow, copy_hint, row_of
from fr.triage.operations_render import flow_view, render_operations
from fr.triage.records import published_copy
from fr.triage.views import Need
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
    rows = re.findall(r'<tr data-batch="([^"]+)">.*?<td class="party" data-label="waits for">'
                      r"([^<]*)</td>", copy, re.S)  # fmt: skip
    assert dict(rows) == {
        "r-run": "not shown", "r-blocked": "not shown", "r-absent": "not shown",
        "o-draft": "not shown", "o-red": "not shown", "o-ready": "not shown",
        "p-queued": "not shown", "p-later": "not shown", "w-wait": "other batches: p-queued",
        "w-blocked": "not shown", "c-session": "not shown", "c-hand": "not shown",
        "c-none": "not shown", "d-partial": "not shown",
    }  # fmt: skip
    ages = re.findall(r'<td class="for" data-label="for">([^<]*)</td>', copy)
    assert ages and all(a == "not shown" for a in ages)
    assert "1 passed, 2 failed, 0 running" in copy  # o-red's PR CI
    assert 'data-inspect="' not in copy and "<template" not in copy


def _copy(board: Board) -> str:
    return published_copy(
        render_operations(
            board, scope_args=[], rendered_at=NOW, refresh=0, notes=[], published=True
        )  # fmt: skip
    )


def test_every_row_of_the_copys_party_table_names_its_own_party() -> None:
    """p2-r12, p2-r4, p2-r29: one batch for each row of `PARTIES` the copy names, so a row
    removed changes a party; the reviewer, CI and the merge queue only once the run
    delivered."""
    f, jd, _, _ = world()
    board = build_board(f, jd)  # type: ignore[arg-type]
    base = board.card("o-draft")
    assert base.pr is not None
    clear = replace(base, gates=None, lane=None, wait=None, after=(), queue=None, delivered=False,
                    no_ci=False, merge_stop=False, awaiting=False, readiness=None)  # fmt: skip
    running = replace(base.pr, checks={"pass": 1, "fail": 0, "pending": 2}, state="OPEN")
    green = replace(base.pr, checks={"pass": 3, "fail": 0, "pending": 0}, state="OPEN")
    verdict = base.readiness
    assert verdict is not None
    approved = replace(verdict, approved=True, mover="driver")
    need = Need("red-pr", "o-draft", "PR #20 is red and no session can take it", None)
    entry = QueueEntry("in train abc slot 2", slot=2, base="b" * 40, tip="c" * 40, built_at=NOW)
    wanted = {
        "gated": (replace(clear, gates=Gates(LaneVerdict("needs-tester", "g"), ("tester",), ())),
                  "you · tester"),
        "ci-then-you": (replace(clear, lane=LaneVerdict("needs-reviewer", "r"), pr=running,
                                delivered=True), "CI, then you · reviewer"),
        "finished": (replace(clear, stage="cancelled"), "no one"),
        "reviewer": (replace(clear, lane=LaneVerdict("needs-reviewer", "r"), pr=green,
                             delivered=True), "you · reviewer"),
        "stopped, not delivered": (replace(clear, lane=LaneVerdict("needs-reviewer", "r"),
                                           pr=green, merge_stop=True), "not shown"),
        "awaiting, not delivered": (replace(clear, pr=green, awaiting=True), "not shown"),
        "lane": (replace(clear, lane=LaneVerdict("needs-developer", "d")), "you · developer"),
        "after": (board.card("w-wait"), "other batches: p-queued"),
        "ci": (replace(clear, delivered=True, pr=running), "CI"),
        "queue": (replace(clear, delivered=True, pr=green, queue=entry, readiness=approved),
                  "the merge queue"),
        "needed": (replace(clear, delivered=True, pr=running, needs=(need,)), "not shown"),
        "not driven": (replace(clear, driven=False), "not shown"),
        "queued, not delivered": (replace(clear, pr=green, queue=entry), "not shown"),
        "else": (clear, "not shown"),
    }  # fmt: skip
    never = PartyRow._field_defaults["copied"]
    assert sum(row.copied is not never for row in PARTIES) == 8
    for name, (card, party) in wanted.items():
        assert row_of(card, None, None, NOW, published=True).owner.words == party, name
    red = replace(clear, lane=LaneVerdict("needs-reviewer", "r"),
                  pr=replace(base.pr, checks={"pass": 1, "fail": 1, "pending": 0}, state="OPEN"),
                  readiness=board.card("o-red").readiness)  # fmt: skip
    red_row = row_of(red, None, None, NOW, published=True)
    assert red_row.owner.words == "not shown", "p2-r17: a red PR is not the reviewer's"


def _seen_text(copy: str) -> str:
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", copy, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", body))


SESSION_WORDS = re.compile(r"[\w/.-]*\b(?:session|focus|hc|tab|worker)s?\b[\w/.-]*", re.I)
ALLOWED = {"c-session": 4, "feat/batch-c-session": 2}
"""Every session word the unit world's copy shows: the batch `c-session`'s id and its branch,
names from git."""


def test_the_copy_shows_no_session_word_command_or_status() -> None:
    """p2-r1, p2-r2, p2-r12: a PR whose run is at a step, a blocked, a gone and an unread
    session: the copy hands out no jump command, no "Whose move" and no session status."""
    f, jd, _, _ = world(at_step=True)
    copy = _copy(build_board(f, jd))  # type: ignore[arg-type]
    assert Counter(SESSION_WORDS.findall(_seen_text(copy))) == ALLOWED
    for gone in ("batch focus", "the session", "session running", "<dt>Whose move</dt>",
                 "<dt>Command</dt>", "held by the"):  # fmt: skip
        assert gone not in copy, gone
    card = re.search(r'id="card-o-step".*?</details>', copy, re.S)
    assert card and "run r2 is at implement-phase" in card.group(0)
    assert "<dt>Next action</dt><dd>not shown</dd>" in card.group(0)
    row = re.search(r'<tr data-batch="r-run">.*?</tr>', copy, re.S)
    assert row and '<ul class="now"><li>not shown</li></ul>' in row.group(0)


def test_the_copy_says_the_step_is_not_shown_and_counts_no_party_it_withholds() -> None:
    """p2-r22: the copy is never given the record that holds a run's step, and shows only some
    parties, so it says the step is not shown and its wave headers count no one for you."""
    f, jd, statuses, _ = world()
    copy = _copy(build_board(f, jd))  # type: ignore[arg-type]
    row = re.search(r'<tr data-batch="r-run">.*?</tr>', copy, re.S)
    assert row and "step not shown" in row.group(0) and "step not read" not in copy
    lines = re.findall(r'<span class="fold-line">([^<]*)</span>', copy)
    assert lines and not [line for line in lines if "for you" in line], lines
    page = render_operations(
        build_board(f, jd, statuses), scope_args=[], rendered_at=NOW, refresh=0, notes=[]
    )  # type: ignore[arg-type]
    assert "wait for you" in page and "step not read" in page, "the page keeps both"


def test_a_hint_of_a_kind_the_copy_does_not_list_is_not_printed() -> None:
    """p2-r1, p2-r2: the allow-list (`COPY_HINTS`) words a hint; every other one is left out."""
    f, jd, statuses, _ = world()
    board = build_board(f, jd, statuses)  # type: ignore[arg-type]
    card = board.card("r-run")
    for hint in ("session running, no PR yet", "needs you: session blocked", "dispatch next",
                 "held by the worker limit", "idle, dispatched 9 min ago, no PR as of now",
                 "red: handed back to its session"):  # fmt: skip
        assert copy_hint(replace(card, hint=hint)) == "", hint
    listed = {"queued": "queued", "CI failing": "CI failing",
              "needs you: merge stopped: red": "needs you: merge stopped"}  # fmt: skip
    for hint, said in listed.items():
        assert copy_hint(replace(card, hint=hint)) == said, hint
    lane = LaneVerdict("needs-tester", "run `fr gate pass`")
    assert copy_hint(replace(card, lane=lane, hint=lane_hint(lane))) == "needs you"
    assert len(COPY_HINTS) == 7


def test_the_copy_words_a_dependency_from_the_card_as_the_board_does() -> None:
    """p2-r23: a batch the board holds for its dependencies says so in the copy by what the
    board builds its words with (`dependency_hint`), whatever wording its hint has."""
    f, jd, statuses, _ = world()
    waiting = build_board(f, jd, statuses).card("w-wait")  # type: ignore[arg-type]
    assert waiting.wait is not None and waiting.wait.party == "dependency"
    for hint in (waiting.hint, "waits for p-queued (it is proposed)", ""):
        assert copy_hint(replace(waiting, hint=hint)) == dependency_hint(["p-queued"]), hint
    assert copy_hint(replace(waiting, wait=None, hint="waits on p-queued")) == ""
    row = re.search(r'<tr data-batch="w-wait">.*?</tr>', _copy(build_board(f, jd)), re.S)  # type: ignore[arg-type]
    assert row and "<li>waits on p-queued</li>" in row.group(0)


def test_a_stopped_driver_is_told_without_its_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r16: a refusal's message can quote a session's terminal. The copy says when the
    driver stopped and the cause's closed name; the page adds how to resume and where to read
    why; neither carries the message or the cause's detail."""
    facts, _ = _one_dispatched(tmp_path)
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: Observing({}))
    message = f"omp in t12 did not start a turn; its last lines: > {MARK}-terminal"
    driver_record.record_refusal(
        tmp_path, f"dispatch-failed:{MARK}-runner", message, "fr triage batch drive --yes",
        NOW - timedelta(minutes=30), "1.0",
    )  # fmt: skip
    written = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=False)
    page, copy = written.path.read_text(encoding="utf-8"), written.copy()
    said = "the driver stopped at 2026-10-02T11:30:00+00:00 (dispatch-failed)"
    assert said in copy and said in page
    assert f"{said}; resume: fr triage batch drive --yes; read why: fr triage drive log" in page
    assert MARK not in page and MARK not in copy
    assert "resume:" not in copy and "drive log" not in copy
    for cause, word in (("single-pass", "single-pass"), ("exit:_fail", "exit"),
                        ("runner-refused:herdr", "runner-refused"), ("Boom! <b>", "unknown"),
                        ("git:fetch origin", "git"), ("", "unknown")):  # fmt: skip
        assert driver_record.cause_word(cause) == word, cause


def test_the_copy_reads_no_forge_git_runner_or_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r21: the copy is made from the answers the page's render got: while `copy()` runs,
    every process, file, socket and runner read raises, and the typed obligations the page
    read once are replayed, never read again."""
    import builtins
    import io
    import socket
    import subprocess

    from fr.triage.gated_merged import GatedInputs

    facts, _ = _one_dispatched(tmp_path)
    _plant(tmp_path, monkeypatch)
    asked: list[tuple[str, int]] = []
    copying = False

    def typed(repo: str, number: int) -> list[str]:
        if copying:
            raise AssertionError("the copy read the forge")
        asked.append((repo, number))
        return []

    monkeypatch.setattr(triage_kanban_cmd, "board_gated", lambda f: GatedInputs(typed=typed))
    written = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=True)
    page_reads = list(asked)

    def refuse(*a: Any, **kw: Any) -> Any:
        raise AssertionError("the copy read something")

    for where, name in ((subprocess, "Popen"), (builtins, "open"), (io, "open"),
                        (socket, "socket"), (Path, "read_text"), (Path, "read_bytes"),
                        (Path, "open"), (triage_kanban_cmd, "load_runner")):  # fmt: skip
        monkeypatch.setattr(where, name, refuse)
    copying = True
    copy = written.copy()
    monkeypatch.undo()
    assert "<html" in copy and asked == page_reads, "no typed obligation is read again"
    once = operations_copy.Once(lambda repo, number: ["gate:tester"])
    assert once("o/r", 7) == ("gate:tester",) and once.replay("o/r", 7) == ("gate:tester",)
    with pytest.raises(LookupError):
        once.replay("o/r", 8)


def test_the_copy_is_the_same_whatever_the_sessions_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r12: the copy made with a marker planted in every session source is the copy made
    from the same facts with the session working, or gone, and no record."""
    facts, _ = _one_dispatched(tmp_path)
    _plant(tmp_path, monkeypatch)
    planted = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=True).copy()
    activity.save(tmp_path, activity.Record())
    for status in ("working", "absent"):
        seen = SessionObservation(status=status, changed_at=NOW - timedelta(minutes=3))
        monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda n, s=seen: Observing({B1: s}))
        written = write_board(SCOPE_OF(facts), tmp_path, scope_args=[], now=NOW, writer=True)
        assert status in written.path.read_text(encoding="utf-8") or status == "absent"
        assert written.copy() == planted, status


def test_the_copy_links_no_page_it_is_not_published_with() -> None:
    """p2-r5: the finished waves name History without a link; every link is an anchor or the
    forge."""
    line = flow_view(Flow((), 2, ()), operations_render.Linker({}, {}), NOW, published=True)
    assert "2 finished waves: History" in line and "href" not in line
    f, jd, _, _ = world()
    links = re.findall(r'href="([^"]*)"', _copy(build_board(f, jd)))  # type: ignore[arg-type]
    assert links and all(h.startswith(("#", "https://")) for h in links), links


def test_the_copy_names_each_gate_and_who_passes_it_without_the_command() -> None:
    """p2-r14: a merged PR of no batch, in Flow's section and on its Kanban card, and a
    batch's own PR, each with a gate held, one whose pass label was not counted and a malformed
    label, name the gate, its environment and who passes it, never the pass command."""
    f, jd, _, _ = world()
    board = build_board(f, jd)  # type: ignore[arg-type]
    command = "merged, held by gate:tester (`fr gate pass --pr 300 --gate tester`)"
    loose = GatedCard(
        "example-org/gadgets", 300, "pull 300", "https://github.com/example-org/gadgets/pull/300",
        command, held=("ops-post@prod", "tester"), uncounted=("tester@prod",),
        bad_holds=(("gate:Tester", "tester"),),
    )  # fmt: skip
    own = replace(
        board.card("c-none"), hint=command, bad_holds=(("gate:ops post", "ops-post"),),
        gates=Gates(LaneVerdict("needs-tester", command), ("tester",), ("ops-post",)),
    )  # fmt: skip
    columns = (ColumnView("needs-tester", "Needs you · Tester", (own,), (loose,)),)
    copy = _copy(Board(board.scope, board.collected_at, columns))
    assert "fr gate pass" not in copy and "merged, held by" not in copy
    flow = copy[copy.index('id="flow-gated"') : copy.index('id="kanban"')]
    gated = re.search(r'<div class="card needs-you" data-gated-pr="[^"]+">.*?</div>', copy)
    summary = re.search(r'id="card-c-none".*?</summary>', copy, re.S)
    assert gated and summary
    for said in ("gate:ops-post@prod · you · devops", "gate:tester · you · tester",
                 "gate:tester@prod · you · tester · its pass label was not counted",
                 "label gate:Tester · you · tester · malformed"):  # fmt: skip
        assert said in flow and said in gated.group(0), said
    for said in ("gate:tester · you · tester",
                 "gate:ops-post · you · devops · its pass label was not counted",
                 "label gate:ops post · you · devops · malformed"):  # fmt: skip
        assert said in summary.group(0), said
    row = re.search(r'<tr data-batch="c-none">.*?</tr>', copy, re.S)
    assert row and "gate:tester · you · tester" in row.group(0), "Flow keeps a batch's gates"


def test_the_copy_claims_no_limit_holds_a_batch() -> None:
    """p2-r3: the copy plans without the driver's limits record, so it never says a limit holds
    a batch the page, given the record, says is dispatched next."""
    f, jd, statuses, _ = world()
    record = drive_limits.Record(at=NOW, max_inflight=30, max_workers=30, outstanding={},
                                 workers={})  # fmt: skip
    counted = build_board(f, jd, statuses, limits=record)  # type: ignore[arg-type]
    plain = build_board(f, jd)  # type: ignore[arg-type]
    copy = _copy(plain)
    for bid in ("p-queued", "p-later"):
        assert counted.card(bid).hint == "dispatch next", bid
        assert plain.card(bid).hint.startswith("held by the"), "the board plans on the defaults"
        card = re.search(rf'id="card-{bid}".*?</summary>', copy, re.S)
        assert card and '<span class="hint"></span>' in card.group(0), bid
    assert "limit" not in _seen_text(copy)


def _raises() -> str:
    raise ValueError("the copy broke")


def _publishes(target: Path) -> None:
    cfg = {"publish": [sys.executable, "-c", "pass", "{board}"]}
    (target / "scope.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")


def test_a_copy_that_raises_is_one_warning_and_ends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """p2-r6: for `publish` itself, the command, the watch, the driver's pass and the
    supervisor's render, a copy that raises is one warning and never changes an exit code."""
    from types import SimpleNamespace

    import fr.triage.supervise as supervise_mod
    import typer
    from fr.commands import triage_batch_cmd
    from fr.triage.wave_driver import WaveDriver

    from tests.unit.test_triage_kanban_cmd import _board, _setup, _Watch

    _publishes(tmp_path)
    failures: set[str] = set()
    scope = Scope(kind="repo", target=REPO)
    assert not publish(scope, tmp_path, _raises, failures)
    assert not publish(scope, tmp_path, _raises, failures)
    assert failures == {"the copy broke"}
    assert capsys.readouterr().err.count("could not publish the board: the copy broke") == 1

    wrapped = triage_kanban_cmd.write_board

    def write(*a: Any, **kw: Any) -> Written:
        return wrapped(*a, **kw)._replace(copy=_raises)

    monkeypatch.setattr(triage_kanban_cmd, "write_board", write)
    _setup(tmp_path)
    _publishes(tmp_path)
    code, said = _board(tmp_path, "--publish")
    assert code == 0 and "the copy broke" in said, "the command"
    _Watch(tmp_path, monkeypatch, stop=2)
    code, said = _board(tmp_path, "--watch", "--publish", "--interval", "7")
    assert code == 0 and said.count("the copy broke") == 1, "the watch"

    (tmp_path / "drive").mkdir()
    facts, _ = _one_dispatched(tmp_path / "drive")
    _publishes(tmp_path / "drive")
    ports = replace(triage_batch_cmd.command_ports(), write_board=write)
    driver = SimpleNamespace(
        scope=SCOPE_OF(facts), target=tmp_path / "drive", scope_args=[], workspace_prefix="p",
        adapter=SimpleNamespace(kind="host"), runner=None, _ci={}, checkout_paths={},
        board_failures=set(), publish_failures=set(), ports=ports, _rerun_memo=None, _told=None,
    )  # fmt: skip
    assert WaveDriver._write_board(driver) is False, "the driver's pass"  # type: ignore[arg-type]
    assert driver.board_failures == set() and driver.publish_failures == {"the copy broke"}

    class Fake:
        def __init__(self, make_argv: Any, state_dir: Path, **kw: Any) -> None:
            self.on_refusal = kw["on_refusal"]

        def run(self) -> int:
            self.on_refusal()
            return 3

    monkeypatch.setattr(supervise_mod, "Supervisor", Fake)
    monkeypatch.setattr(
        triage_kanban_cmd, "write_board",
        lambda scope, target, **kw: Written(target / "operations.html", 0, _raises),
    )  # fmt: skip
    with pytest.raises(typer.Exit) as ended:
        triage_batch_cmd._supervise(["triage", "batch", "drive", "--yes"], tmp_path, scope)
    assert ended.value.exit_code == 3, "the supervisor's render"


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
