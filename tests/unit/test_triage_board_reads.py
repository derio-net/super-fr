"""The board's live answers (spec 2026-12-batch-triage-board-fixes R1-R5): what the driver
would decide about a label's adder, a cancelled-only red PR and a repo whose git settings
ask, read at render time through the driver's own rules (`fr.triage.board_reads`)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fr.gh import GhError
from fr.labels import APPROVED_FR
from fr.triage.approval import First, Unlabelled
from fr.triage.batch_drive_types import RerunVerdict
from fr.triage.board_reads import BoardReads, read_board
from fr.triage.model import Facts, Judgements

from tests.unit.settings_repo import land_on_main, make_repo
from tests.unit.triage_board_fixtures import (
    DELIVERED,
    REPO,
    batch,
    dispatch,
    facts,
    issue,
    j,
    judgements,
    pr,
)

SECRET = "ghp_" + "c" * 36
HOSTILE = f"HTTP 502 {SECRET} \x1b[31mred \u202eevil"
RED = {"pass": 1, "fail": 1, "pending": 0}
READS = {"label_events", "repo_permission", "pr_view", "commit_checks", "required_check_names"}


def _check(name: str, conclusion: str, *, attempt: int = 1, status: str = "completed",
           run_id: int = 1) -> dict[str, Any]:  # fmt: skip
    return {
        "name": name, "workflow": "CI", "status": status,
        "conclusion": conclusion if status == "completed" else "", "url": "", "base_sha": "",
        "run_id": run_id, "run_event": "pull_request", "run_path": ".github/workflows/ci.yml",
        "run_conclusion": "", "run_attempt": attempt,
    }  # fmt: skip


CANCELLED_ONLY = [_check("ci-ok", "failure"), _check("test", "cancelled")]


class Forge:
    """The forge's reads the board makes, each call recorded; any other method (a write)
    is recorded too and refused."""

    def __init__(
        self,
        *,
        adder: str = "alice",
        perm: str = "write",
        events_error: Exception | None = None,
        perm_error: Exception | None = None,
        checks: list[dict[str, Any]] | None = None,
        checks_error: Exception | None = None,
        view_error: Exception | None = None,
    ) -> None:
        self.adder, self.perm = adder, perm
        self.events_error, self.perm_error = events_error, perm_error
        self.checks = CANCELLED_ONLY if checks is None else checks
        self.checks_error, self.view_error = checks_error, view_error
        self.calls: list[str] = []

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        self.calls.append(name)
        raise AssertionError(f"the board called {name}")

    def label_events(self, repo: str, number: int) -> list[dict[str, str]]:
        self.calls.append("label_events")
        if self.events_error is not None:
            raise self.events_error
        return [{"event": "labeled", "label": APPROVED_FR.name, "actor": self.adder,
                 "created_at": "2026-10-01T11:30:00Z"}]  # fmt: skip

    def repo_permission(self, repo: str, login: str) -> str:
        self.calls.append("repo_permission")
        if self.perm_error is not None:
            raise self.perm_error
        return self.perm

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self.calls.append("pr_view")
        if self.view_error is not None:
            raise self.view_error
        return {"base_ref": "main", "head_oid": f"sha-{number}"}

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        self.calls.append("commit_checks")
        if self.checks_error is not None:
            raise self.checks_error
        return list(self.checks)

    def required_check_names(self, repo: str, base: str) -> list[str]:
        self.calls.append("required_check_names")
        return ["ci-ok"]


def _world(
    *, labels: list[str] | None = None, checks: dict[str, int] | None = None,
    events: list[dict[str, Any]] | None = None, queue: bool = True, state: str = "OPEN",
    **kw: Any,
) -> tuple[Facts, Judgements]:  # fmt: skip
    """One batch `x` whose PR #20 is open and delivered on REPO."""
    green = {"pass": 3, "fail": 0, "pending": 0}
    the_pr = pr(20, "feat/batch-x", labels=labels if labels is not None else [], state=state,
                checks=checks or green, **{**DELIVERED, **kw})  # fmt: skip
    config = {REPO: {"queue": {"ci": "push"}}} if queue else {}
    f = facts([issue(1, prs=[the_pr])], prs=[the_pr], schema=10, config=config)
    jd = judgements(
        {"widgets#1": j(1)}, [batch("x", [1], wave=1, events=[dispatch("x"), *(events or [])])],
        schema=9,
    )  # fmt: skip
    return f, jd


def _read(
    f: Facts, jd: Judgements, forge: Forge | None = None, clone: Path | None = None,
    **kw: Any,
) -> tuple[BoardReads, Forge, list[str]]:  # fmt: skip
    client = forge or Forge()
    cloned: list[str] = []

    def clone_for(repo: str) -> Path | None:
        cloned.append(repo)
        return clone

    return read_board(f, jd, lambda repo: client, clone_for, **kw), client, cloned


def _pr_notes(reads: BoardReads) -> list[str]:
    """The notes about PR #20 (a repo with no clone has a note of its own)."""
    return [n for n in reads.notes if "PR #20" in n]


# ------------------------------------------------------------------ approvals (R1)


def test_an_adder_with_write_permission_keeps_the_first_label() -> None:
    reads, forge, _ = _read(*_world(labels=[APPROVED_FR.name]))
    assert reads.approvals == {"x": First("sha-20")}
    assert _pr_notes(reads) == []
    assert set(forge.calls) <= READS


@pytest.mark.parametrize(
    ("forge", "said", "noted"),
    [
        (Forge(perm="triage"), "triage", False),
        (Forge(adder="fr-bot[bot]"), "bot", False),
        (Forge(events_error=GhError("HTTP 500: events")), "HTTP 500: events", True),
        (Forge(perm_error=GhError("HTTP 500: permission")), "HTTP 500: permission", True),
    ],
    ids=["triage", "bot", "events", "permission"],
)
def test_an_adder_that_may_not_approve_or_is_unread_does_not_count(
    forge: Forge, said: str, noted: bool
) -> None:
    reads, _, _ = _read(*_world(labels=[APPROVED_FR.name]), forge)
    verdict = reads.approvals["x"]
    assert isinstance(verdict, Unlabelled) and said in verdict.why
    assert bool(_pr_notes(reads)) is noted
    if noted:  # one line, in the board's words, naming the PR
        (note,) = _pr_notes(reads)
        assert said in note


_APPROVAL = {"kind": "approval", "at": "2026-10-01T12:00:00Z", "pr": 20, "head": "sha-20"}
_CONFLICT = {"kind": "conflict", "at": "2026-10-01T12:00:00Z", "head": "sha-20",
             "paths": ["a.py"], "delivered": "session"}  # fmt: skip


@pytest.mark.parametrize(
    "world",
    [
        {"labels": [APPROVED_FR.name], "events": [_APPROVAL]},
        {"labels": []},
        {"labels": [APPROVED_FR.name], "events": [_CONFLICT], "mergeable": "CONFLICTING"},
    ],
    ids=["recorded", "unlabelled", "waiting"],
)
def test_a_recorded_unlabelled_or_waiting_pr_reads_no_adder(world: dict[str, Any]) -> None:
    reads, forge, _ = _read(*_world(**world))
    assert "x" not in reads.approvals
    assert "label_events" not in forge.calls and "repo_permission" not in forge.calls


# ------------------------------------------------------------------ re-runs (R2)


@pytest.mark.parametrize(
    ("checks", "verdict"),
    [
        (CANCELLED_ONLY, RerunVerdict("rerun", (1,))),
        ([_check("ci-ok", "failure", attempt=2),
          _check("test", "x", attempt=2, status="in_progress")], RerunVerdict("wait")),
        ([*CANCELLED_ONLY, _check("lint", "failure")], RerunVerdict("red")),
    ],
    ids=["cancelled-only", "attempt-2-going", "real-failure"],
)  # fmt: skip
def test_a_red_pr_reads_the_drivers_rerun_verdict(
    checks: list[dict[str, Any]], verdict: RerunVerdict
) -> None:
    reads, forge, _ = _read(*_world(checks=RED), Forge(checks=checks))
    assert reads.reruns == {"x": verdict}
    assert "pr_view" in forge.calls  # the gate list needs the PR's base
    assert set(forge.calls) <= READS


def test_a_refused_checks_read_is_no_verdict_and_a_note_in_the_boards_words() -> None:
    reads, _, _ = _read(*_world(checks=RED), Forge(checks_error=GhError("HTTP 502: checks")))
    assert reads.reruns == {}
    (note,) = _pr_notes(reads)
    assert "HTTP 502: checks" in note
    assert "handing back" not in note


def test_an_unread_base_is_a_note_and_the_pr_stays_red() -> None:
    reads, forge, _ = _read(*_world(checks=RED), Forge(view_error=GhError("HTTP 502: view")))
    assert reads.reruns == {} and "commit_checks" not in forge.calls
    (note,) = _pr_notes(reads)
    assert "HTTP 502: view" in note


def test_a_green_pr_or_one_handed_back_at_its_head_reads_no_checks() -> None:
    handed = {"kind": "red_handback", "at": "2026-10-01T12:00:00Z", "pr": 20, "head": "sha-20",
              "checks": ["ci-ok"], "delivered": "session"}  # fmt: skip
    for world in ({}, {"checks": RED, "events": [handed]}):
        reads, forge, _ = _read(*_world(**world))
        assert reads.reruns == {}
        assert "commit_checks" not in forge.calls and "pr_view" not in forge.calls


# ------------------------------------------------------------------ holds (R3)


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


@pytest.mark.parametrize(
    ("settings", "said"),
    [("git:\n  push: ask\n", "git.push: ask"), ("git:\n  pr: ask\n", "git.pr: ask"),
     ("nope: 1\n", "settings")],
)  # fmt: skip
def test_a_clone_whose_settings_ask_or_cannot_be_read_holds_the_repo(
    clone: Path, settings: str, said: str
) -> None:
    land_on_main(clone, settings)
    reads, _, _ = _read(*_world(), clone=clone)
    assert said in reads.holds[REPO]
    assert "unattended driver" in reads.holds[REPO]  # the driver's own reason


def test_auto_settings_hold_nothing(clone: Path) -> None:
    land_on_main(clone, "git:\n  push: auto\n  pr: auto\n")
    reads, _, _ = _read(*_world(), clone=clone)
    assert reads.holds == {} and reads.notes == ()


def test_no_clone_is_a_note_naming_the_repo() -> None:
    reads, _, cloned = _read(*_world())
    assert reads.holds == {} and cloned == [REPO]
    (note,) = reads.notes
    assert REPO in note and "ask" in note


@pytest.mark.parametrize(
    "world", [{"queue": False}, {"state": "MERGED"}], ids=["no-queue", "no-pr"]
)
def test_a_repo_with_no_queue_or_no_open_batch_pr_reads_no_settings(world: dict[str, Any]) -> None:
    reads, _, cloned = _read(*_world(**world))
    assert cloned == [] and reads.holds == {}


# ------------------------------------------------------------------ failures (R5)


def test_a_client_that_cannot_be_built_is_one_note_and_counts_nothing() -> None:
    f, jd = _world(labels=[APPROVED_FR.name], checks=RED)

    def no_client(repo: str) -> Any:
        raise GhError("gh: not logged in")

    reads = read_board(f, jd, no_client, lambda repo: None)
    assert isinstance(reads.approvals["x"], Unlabelled)
    assert reads.reruns == {}
    forge_notes = [n for n in reads.notes if "not logged in" in n]
    assert len(forge_notes) == 1


def test_forge_text_is_masked_and_made_visible_everywhere() -> None:
    reads, _, _ = _read(
        *_world(labels=[APPROVED_FR.name], checks=RED),
        Forge(events_error=GhError(HOSTILE), checks_error=GhError(HOSTILE)),
    )
    verdict = reads.approvals["x"]
    assert isinstance(verdict, Unlabelled)
    for text in (verdict.why, *_pr_notes(reads)):
        assert SECRET not in text and "\x1b" not in text and "\u202e" not in text
        assert "\\x1b" in text and "\\u202e" in text


def test_an_unexpected_exception_from_a_read_never_raises() -> None:
    reads, _, _ = _read(
        *_world(labels=[APPROVED_FR.name], checks=RED),
        Forge(events_error=ValueError("odd"), checks_error=KeyError("odder")),
    )
    assert isinstance(reads.approvals["x"], Unlabelled)
    assert reads.reruns == {} and any("odder" in n for n in reads.notes)


# ================================================================== the surfaces (R1-R5)

WHY = "the approved-fr label: carol not counted: holds triage"
NOT_COUNTED = BoardReads(approvals={"x": Unlabelled(WHY)})
HOLD = "git.push: ask: the unattended driver cannot answer, so it pushes no branch"


def _card(f: Facts, jd: Judgements, reads: BoardReads | None) -> Any:
    from fr.triage.kanban import build_board

    board = build_board(f, jd, {}, reads=reads)
    return next(c for col in board.columns for c in col.cards if c.batch.id == "x")


def _needs(f: Facts, jd: Judgements, reads: BoardReads | None, ref: str = "x") -> list[Any]:
    from fr.triage.views import needs_you

    return [n for n in needs_you(f, jd, reads=reads) if n.ref == ref]


# ------------------------------------------------------------------ R1 on every surface


def test_a_label_that_does_not_count_reads_unapproved_everywhere() -> None:
    from fr.triage.lanes import lane_of

    f, jd = _world(labels=[APPROVED_FR.name])
    before = _card(f, jd, None)
    assert before.readiness.kind == "merges-next"  # the facts alone: approved
    card = _card(f, jd, NOT_COUNTED)
    assert card.readiness.kind == "ready-for-approval"
    assert card.readiness.facts.approval == f"label not counted: {WHY}"
    assert card.column == "needs-reviewer" and WHY in card.hint
    placed = lane_of(jd.batches[0], f, approval=Unlabelled(WHY))
    assert placed is not None and placed.lane == "needs-reviewer" and WHY in placed.reason
    needs = _needs(f, jd, NOT_COUNTED)
    assert [n.kind for n in needs] == ["approve-pr"]
    assert WHY in needs[0].text and "PR #20" in needs[0].text


def test_reads_with_no_answer_for_a_first_label_do_not_count_it() -> None:
    from fr.triage.board_reads import NOT_READ

    f, jd = _world(labels=[APPROVED_FR.name])
    card = _card(f, jd, BoardReads())
    assert card.readiness.facts.approval == f"label not counted: {NOT_READ}"
    assert card.column == "needs-reviewer"


def test_a_trusted_first_label_still_counts() -> None:
    f, jd = _world(labels=[APPROVED_FR.name])
    card = _card(f, jd, BoardReads(approvals={"x": First("sha-20")}))
    assert card.readiness.kind == "merges-next" and card.column != "needs-reviewer"


# ------------------------------------------------------------------ R2 on every surface


def test_without_reads_a_red_delivered_pr_is_failing_ci() -> None:
    f, jd = _world(checks=RED)
    assert "failing-ci" in [n.kind for n in _needs(f, jd, None)]


@pytest.mark.parametrize(
    ("verdict", "said"),
    [(RerunVerdict("rerun", (1,)), "re-run CI"), (RerunVerdict("wait"), "re-run under way")],
    ids=["rerun", "wait"],
)
def test_a_cancelled_only_red_pr_is_the_drivers_to_rerun(verdict: RerunVerdict, said: str) -> None:
    f, jd = _world(checks=RED)
    reads = BoardReads(reruns={"x": verdict})
    kinds = [n.kind for n in _needs(f, jd, reads)]
    assert "failing-ci" not in kinds and "approve-pr" not in kinds
    assert "needs-reviewer" not in kinds
    card = _card(f, jd, reads)
    assert said in card.hint and "approve it" not in card.hint


def test_a_real_failure_reads_as_today() -> None:
    f, jd = _world(checks=RED)
    reads = BoardReads(reruns={"x": RerunVerdict("red")})
    assert "failing-ci" in [n.kind for n in _needs(f, jd, reads)]


# ------------------------------------------------------------------ R3 on every surface


def test_a_held_repo_admits_nothing_and_says_why() -> None:
    from fr.triage.kanban import _default_plan
    from fr.triage.wave_queue import queue_line

    f, jd = _world(labels=[APPROVED_FR.name], events=[_APPROVAL])
    _, free = _default_plan(f, jd)
    assert "x" in free.ready  # the facts alone: merging next
    reads = BoardReads(holds={REPO: HOLD})
    _, plan = _default_plan(f, jd, reads=reads)
    assert plan.ready == frozenset()
    (queue,) = plan.queues
    assert queue.entries == () and queue.waiting == ()
    assert [(a.kind, a.entries) for a in queue.actions] == [("queue-held", ())]
    assert HOLD in queue.actions[0].detail
    line = queue_line(queue)
    assert "ready" not in line and "merges" not in line
    assert queue.readiness["x"].kind == "queue-held" and HOLD in queue.readiness["x"].reason
    card = _card(f, jd, reads)
    assert card.readiness.kind == "queue-held"
    assert card.wait is None or card.wait.party != "queue"
    from fr.triage.views import needs_you

    needs = [n for n in needs_you(f, jd, reads=reads) if n.kind == "queue-need"]
    assert len(needs) == 1 and HOLD in needs[0].text


def test_a_held_repo_admits_no_operator_entry() -> None:
    from fr.triage.batch_drive import LivePr
    from fr.triage.readiness import operator_readiness
    from fr.triage.wave_queue import OtherEntry, plan_queue

    from tests.unit.test_wave_queue_planner import _qs

    pr_ = LivePr(number=7, state="OPEN", draft=False, head="h7", checks="green",
                 head_ref="fix/x", base="", labels=())  # fmt: skip
    qs = _qs([], {})
    qs = replace(qs, live={"operator#7": pr_}, others=(OtherEntry("operator#7", 7),),
                 config=replace(qs.config, hold=HOLD))  # fmt: skip
    r = operator_readiness("operator#7", qs)
    assert (r.admits, r.kind, r.reason) == (False, "queue-held", HOLD)
    plan = plan_queue(qs)
    assert plan.entries == () and [a.kind for a in plan.actions] == ["queue-held"]


# ------------------------------------------------- the pages and the queue list (R4, R5)


class _Clone:
    """The clone a command runs in: its origin is REPO; nothing else of it is read here."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def origin_repo(self) -> str:
        return REPO


def _state(tmp_path: Path) -> Path:
    """REPO's state directory: batch `x` (PR #20, labelled, green) and batch `y` (PR #21,
    red on cancelled jobs only), both delivered, under a configured queue."""
    import json

    import yaml

    x = pr(20, "feat/batch-x", labels=[APPROVED_FR.name], **DELIVERED)
    y = pr(21, "feat/batch-y", labels=[], checks=RED, **DELIVERED)
    f = facts([issue(1, prs=[x]), issue(2, prs=[y])], prs=[x, y], schema=10,
              config={REPO: {"queue": {"ci": "push"}}})  # fmt: skip
    state = tmp_path / "state"
    state.mkdir()
    (state / "facts.json").write_text(json.dumps(f.to_json()), "utf-8")
    doc = {
        "schema": 9, "ranked_at": "2026-10-01", "tiers": [{"n": 1, "title": "Now"}],
        "issues": {"widgets#1": j(1), "widgets#2": j(1)},
        "batches": [batch("x", [1], wave=1, events=[dispatch("x")]),
                    batch("y", [2], wave=1, events=[dispatch("y")])],
    }  # fmt: skip
    (state / "judgements.yaml").write_text(yaml.safe_dump(doc), "utf-8")
    return state


@pytest.fixture
def board(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Forge]:
    """One fake forge (an adder with triage permission, cancelled-only checks) and one
    clone whose settings say `git.push: ask`, for every page and the queue list."""
    from fr.commands import triage_kanban_cmd

    from tests.unit.test_triage_kanban_cmd import _Inspector

    clone = make_repo(tmp_path)
    land_on_main(clone, "git:\n  push: ask\n")
    forge = Forge(perm="triage")
    monkeypatch.setattr(triage_kanban_cmd, "read_board", read_board)  # conftest reads none
    monkeypatch.setattr(triage_kanban_cmd, "make_client", lambda url: forge)
    monkeypatch.setattr(triage_kanban_cmd.Checkout, "at", classmethod(lambda cls, p: _Clone(clone)))
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: _Inspector())
    return _state(tmp_path), forge


def _flat(path: Path) -> str:
    import html

    return " ".join(html.unescape(path.read_text("utf-8")).split())


SCOPE_ARGS = ["--repo", REPO]


def test_the_batches_page_shows_all_three_answers(board: tuple[Path, Forge]) -> None:
    from fr.commands.triage_kanban_cmd import write_board
    from fr.triage.model import Scope

    state, forge = board
    out, _ = write_board(Scope(kind="repo", target=REPO), state, scope_args=SCOPE_ARGS)
    page = _flat(out)
    assert "label not counted" in page and "holds triage" in page
    assert "re-run CI" in page
    assert "queue held" in page and "git.push: ask" in page
    assert set(forge.calls) <= READS


def test_the_backlog_asks_for_the_label_and_shows_no_failing_ci(board: tuple[Path, Forge]) -> None:
    from datetime import UTC, datetime

    from fr.commands.triage_cmd import write_backlog
    from fr.triage.model import Scope

    state, forge = board
    written = write_backlog(Scope(kind="repo", target=REPO), state, now=datetime.now(UTC))
    page = written.path.read_text("utf-8")
    flat = _flat(written.path)
    assert 'data-need="approve-pr" data-ref="x"' in page and "holds triage" in flat
    assert 'data-need="failing-ci"' not in page
    assert "merge queue is held" in flat
    assert set(forge.calls) <= READS


def test_the_queue_list_lists_no_ready_entry(board: tuple[Path, Forge]) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    state, _ = board
    result = CliRunner().invoke(app, ["triage", "queue", "list", "--repo", REPO, "--dir",
                                      str(state)])  # fmt: skip
    assert result.exit_code == 0, result.output
    entries = [ln for ln in result.stdout.splitlines() if ln.startswith("  ")]
    assert entries and not [ln for ln in entries if ln.split()[-1] == "ready"]
    assert all("git.push: ask" in ln for ln in entries if ln.split()[0] in ("x", "y"))


def test_what_was_not_read_is_on_the_pages_and_on_stderr(
    board: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime

    from fr.cli import app
    from fr.commands import triage_kanban_cmd
    from fr.commands.triage_cmd import write_backlog
    from fr.triage.model import Scope
    from typer.testing import CliRunner

    state, _ = board

    def nowhere(cls: Any, path: Any) -> Any:
        raise OSError("not a git repository")

    monkeypatch.setattr(triage_kanban_cmd.Checkout, "at", classmethod(nowhere))
    said = f"{REPO}: no local clone here"
    out, _ = triage_kanban_cmd.write_board(Scope(kind="repo", target=REPO), state,
                                           scope_args=SCOPE_ARGS)  # fmt: skip
    assert said in _flat(out)
    written = write_backlog(Scope(kind="repo", target=REPO), state, now=datetime.now(UTC))
    assert said in _flat(written.path)
    result = CliRunner().invoke(app, ["triage", "queue", "list", "--repo", REPO, "--dir",
                                      str(state)])  # fmt: skip
    assert said in result.stderr and said not in result.stdout


def test_a_page_the_driver_writes_takes_its_answers_and_reads_nothing(
    board: tuple[Path, Forge],
) -> None:
    from fr.commands.triage_kanban_cmd import write_board
    from fr.triage.model import Scope

    state, forge = board
    reads = BoardReads(approvals={"x": Unlabelled(WHY)}, holds={REPO: HOLD})
    out, _ = write_board(Scope(kind="repo", target=REPO), state, scope_args=SCOPE_ARGS,
                         reads=reads)  # fmt: skip
    assert forge.calls == []
    page = _flat(out)
    assert "carol not counted" in page and HOLD in page


def test_the_drivers_answers_are_its_own_snapshots(tmp_path: Path) -> None:
    """The driver's pages take its pass's answers (R4): the judged approval, the red PR's
    re-run verdict and the repo it holds under `ask`, cleaned, and nothing read again."""
    from fr.triage.batch_drive_types import LivePr
    from fr.triage.model import Scope

    from tests.unit.test_triage_batch_drive import _batch, _snap
    from tests.unit.triage_driver_helpers import make_driver

    driver = make_driver(Scope(kind="repo", target=REPO), tmp_path, named=None, checkouts={},
                         max_inflight=2, yes=False)  # fmt: skip
    assert driver.board_reads() is None  # before any snapshot
    live = LivePr(number=20, state="OPEN", draft=False, head="h", checks="failing",
                  rerun=RerunVerdict("wait"))  # fmt: skip
    driver._board_snap = _snap(
        [_batch("x", 1)], {"x": "pr-open"}, live={"x": live}, repos={"x": REPO},
        approvals={"x": Unlabelled(f"{WHY} {SECRET}")},
    )  # fmt: skip
    driver._under_ask = {REPO.lower(): HOLD}
    reads = driver.board_reads()
    assert reads is not None
    assert reads.reruns == {"x": RerunVerdict("wait")}
    assert reads.holds == {REPO: HOLD}
    approval = reads.approvals["x"]
    assert isinstance(approval, Unlabelled) and WHY in approval.why
    assert SECRET not in approval.why
