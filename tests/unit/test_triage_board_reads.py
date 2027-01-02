"""The board's live answers (spec 2026-12-batch-triage-board-fixes R1-R5): what the driver
would decide about a label's adder, a cancelled-only red PR and a repo whose git settings
ask, read at render time through the driver's own rules (`fr.triage.board_reads`)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fr.gh import GhError
from fr.ghclient import HeadChange
from fr.labels import APPROVED_FR
from fr.triage.approval import First, Unlabelled
from fr.triage.batch_drive_types import RerunVerdict
from fr.triage.board_reads import BoardReads, read_board
from fr.triage.label_trust import Untrusted
from fr.triage.labelled_head import RELABEL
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
READS = {
    "label_events",
    "head_changes",
    "repo_permission",
    "pr_view",
    "commit_checks",
    "required_check_names",
}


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
        changes: list[HeadChange] | Exception | None = None,
        required: tuple[str, ...] = ("ci-ok",),
        base: str = "main",
        required_error: Exception | None = None,
    ) -> None:
        self.required_error = required_error
        self.changes, self.required, self.base = changes, required, base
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

    def head_changes(self, repo: str, number: int) -> list[HeadChange]:
        self.calls.append("head_changes")
        if isinstance(self.changes, Exception):
            raise self.changes
        if self.changes is not None:
            return self.changes
        return [HeadChange("2026-10-01T11:00:00Z", "", f"sha-{number}", False)]

    def repo_permission(self, repo: str, login: str) -> str:
        self.calls.append("repo_permission")
        if self.perm_error is not None:
            raise self.perm_error
        return self.perm

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self.calls.append("pr_view")
        if self.view_error is not None:
            raise self.view_error
        return {"base_ref": self.base, "head_oid": f"sha-{number}"}

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        self.calls.append("commit_checks")
        if self.checks_error is not None:
            raise self.checks_error
        return list(self.checks) if sha in ("sha-20", "sha-21") else []

    def required_check_names(self, repo: str, base: str) -> list[str]:
        self.calls.append("required_check_names")
        if self.required_error is not None:
            raise self.required_error
        return list(self.required)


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

WHY = f"the approved-fr label: {Untrusted('carol', 'triage').line()}"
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
    out, _, _ = write_board(Scope(kind="repo", target=REPO), state, scope_args=SCOPE_ARGS)
    page = _flat(out)
    assert "label not counted" in page and "holds triage" in page
    assert "re-run CI" in page
    assert "held (git.push: ask" in page
    assert set(forge.calls) <= READS


def test_the_backlog_asks_for_the_label_and_shows_no_failing_ci(board: tuple[Path, Forge]) -> None:
    from datetime import UTC, datetime

    from fr.commands.triage_cmd import write_overview
    from fr.triage.model import Scope

    state, forge = board
    written = write_overview(Scope(kind="repo", target=REPO), state, now=datetime.now(UTC))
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
    assert "held (git.push: ask" in result.stdout


def test_what_was_not_read_is_on_the_pages_and_on_stderr(
    board: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime

    from fr.cli import app
    from fr.commands import triage_kanban_cmd
    from fr.commands.triage_cmd import write_overview
    from fr.triage.model import Scope
    from typer.testing import CliRunner

    state, _ = board

    from fr.triage.gitseam import NotAClone

    def nowhere(cls: Any, path: Any) -> Any:
        raise NotAClone("not a git repository")

    monkeypatch.setattr(triage_kanban_cmd.Checkout, "at", classmethod(nowhere))
    said = f"{REPO}: no local clone here"
    out, _, _ = triage_kanban_cmd.write_board(Scope(kind="repo", target=REPO), state,
                                           scope_args=SCOPE_ARGS)  # fmt: skip
    assert said in _flat(out)
    written = write_overview(Scope(kind="repo", target=REPO), state, now=datetime.now(UTC))
    assert said in _flat(written.path)
    result = CliRunner().invoke(app, ["triage", "queue", "list", "--repo", REPO, "--dir",
                                      str(state)])  # fmt: skip
    assert said in result.stderr and said not in result.stdout


# ================================================================== review p1-r1 .. p1-r9


def test_a_gate_list_that_cannot_be_read_says_why(
    clone: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r4: the reason of a failed gate-list read is in the note, never `None`."""
    from fr.run.ci_evidence import CiEvidenceRefused
    from fr.triage import board_reads

    def refused(*a: Any) -> list[str]:
        raise CiEvidenceRefused("gate_checks is no list")

    monkeypatch.setattr(board_reads, "gates_for", refused)
    reads, _, _ = _read(*_world(checks=RED), clone=clone)
    (note,) = _pr_notes(reads)
    assert "gate_checks is no list" in note
    assert not note.rstrip().endswith("None") and "red: None" not in note


def test_a_driver_rerun_takes_the_card_out_of_the_reviewer_lane() -> None:
    """p1-r6: column, card and Need agree while the driver owns the re-run."""
    from fr.triage.lanes import lane_of

    f, jd = _world(checks=RED)
    for verdict in (RerunVerdict("rerun", (1,)), RerunVerdict("wait")):
        reads = BoardReads(reruns={"x": verdict})
        card = _card(f, jd, reads)
        assert card.column != "needs-reviewer" and not card.needs_you
        assert card.readiness.kind == "ci-red"
        assert card.readiness.facts.whose_move == "the driver"
        assert "re-run" in card.readiness.facts.next_action
        assert _needs(f, jd, reads) == []
    assert lane_of(jd.batches[0], f, driver_reruns=True) is None


def test_one_note_per_repo_and_cause_on_one_line() -> None:
    """p1-r8: one failed permission read over two PRs is one note naming both, one line."""
    from fr.triage.board_reads import read_board

    a = pr(20, "feat/batch-x", labels=[APPROVED_FR.name], **DELIVERED)
    b = pr(21, "feat/batch-y", labels=[APPROVED_FR.name], **DELIVERED)
    f = facts([issue(1, prs=[a]), issue(2, prs=[b])], prs=[a, b], schema=10)
    jd = judgements({"widgets#1": j(1), "widgets#2": j(1)},
                    [batch("x", [1], wave=1, events=[dispatch("x")]),
                     batch("y", [2], wave=1, events=[dispatch("y")])], schema=9)  # fmt: skip
    forge = Forge(perm_error=GhError("HTTP 502\nline two\nline three"))
    reads = read_board(f, jd, lambda repo: forge, lambda repo: None)
    (note,) = [n for n in reads.notes if "#20" in n or "#21" in n]
    assert "#20" in note and "#21" in note and "\n" not in note


@pytest.mark.parametrize(
    ("forge", "said", "not_said"),
    [(Forge(perm="triage"), "removes the label and adds it again", "label it approved-fr"),
     (Forge(perm_error=GhError("HTTP 502")), "could not read the permission", "label it")],
    ids=["untrusted", "unread"],
)  # fmt: skip
def test_the_approve_need_says_what_to_do_about_the_label_on_the_pr(
    forge: Forge, said: str, not_said: str
) -> None:
    """p1-r9: the label is on the PR already."""
    from fr.triage.board_reads import read_board

    f, jd = _world(labels=[APPROVED_FR.name])
    reads = read_board(f, jd, lambda repo: forge, lambda repo: None)
    (need,) = [n for n in _needs(f, jd, reads) if n.kind == "approve-pr"]
    assert said in need.text and not_said not in need.text


def test_the_conftest_default_counts_a_labelled_pr() -> None:
    """review p1b-r6: the suite's stand-in for the live reads counts every first label."""
    from fr.commands import triage_kanban_cmd
    from fr.triage.kanban import _default_plan

    f, jd = _world(labels=[APPROVED_FR.name])
    reads = triage_kanban_cmd.read_board(f, jd, lambda r: None, lambda r: None)
    _, plan = _default_plan(f, jd, reads=reads)
    assert "x" in plan.ready


def test_an_unselected_red_pr_reads_no_rerun_and_stays_failing() -> None:
    """review p1b-r3: the driver re-runs only what it drives (`default_selection`)."""
    the_pr = pr(20, "feat/batch-x", labels=[], checks=RED, **DELIVERED)
    f = facts([issue(1, prs=[the_pr])], prs=[the_pr], schema=10,
              config={REPO: {"queue": {"ci": "push"}}})  # fmt: skip
    jd = judgements({"widgets#1": j(1), "widgets#2": j(1)},
                    [batch("x", [1], events=[dispatch("x")]), batch("w", [2], wave=1)],
                    schema=9)  # fmt: skip  # `w` has a wave, so `x` is not selected
    reads, forge, _ = _read(f, jd)
    assert reads.reruns == {} and "commit_checks" not in forge.calls
    assert "failing-ci" in [n.kind for n in _needs(f, jd, reads)]


def test_the_next_action_says_why_the_label_does_not_count() -> None:
    """review p1b-r8."""
    f, jd = _world(labels=[APPROVED_FR.name])
    card = _card(f, jd, NOT_COUNTED)
    assert card.readiness.facts.next_action.count("adds it again") == 1
    (need,) = [n for n in _needs(f, jd, NOT_COUNTED) if n.kind == "approve-pr"]
    assert need.text.count("again") == 1


def test_the_drivers_pages_read_through_its_checkouts(
    board: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The driver's Backlog and Batches page read the hold through the clones it gave, and a
    refused re-run read is a note on its page (spec R4)."""
    from datetime import UTC, datetime

    from fr.commands import triage_kanban_cmd
    from fr.commands.triage_cmd import write_overview
    from fr.triage.model import Scope

    state, forge = board
    clone = tmp_path / "work"  # the `board` fixture's clone, its settings on ask

    from fr.triage.gitseam import NotAClone

    def nowhere(cls: Any, path: Any) -> Any:
        raise NotAClone("not a git repository")

    monkeypatch.setattr(triage_kanban_cmd.Checkout, "at", classmethod(nowhere))
    forge.checks_error = GhError("HTTP 502: checks refused")
    checkouts = {REPO.lower(): clone}
    written = write_overview(Scope(kind="repo", target=REPO), state, now=datetime.now(UTC),
                            checkouts=checkouts)  # fmt: skip
    assert "merge queue is held" in _flat(written.path)
    out, _, _ = triage_kanban_cmd.write_board(Scope(kind="repo", target=REPO), state,
                                           scope_args=SCOPE_ARGS, checkouts=checkouts)  # fmt: skip
    page = _flat(out)
    assert "held (git.push: ask" in page and "HTTP 502: checks refused" in page


# ==================================================== the third review (p1c-r1 to p1c-r3)


def _two_prs(**kw: Any) -> tuple[Facts, Judgements]:
    a, b = (pr(n, f"feat/batch-{bid}", labels=[APPROVED_FR.name], checks=RED, **DELIVERED, **kw)
            for n, bid in ((20, "x"), (21, "y")))  # fmt: skip
    f = facts([issue(1, prs=[a]), issue(2, prs=[b])], prs=[a, b], schema=10)
    jd = judgements({"widgets#1": j(1), "widgets#2": j(1)},
                    [batch("x", [1], wave=1, events=[dispatch("x")]),
                     batch("y", [2], wave=1, events=[dispatch("y")])], schema=9)  # fmt: skip
    return f, jd


@pytest.mark.parametrize(
    "text",
    ["`gh api` timed out after 120s", "HTTP 503", "HTTP 403: API rate limit exceeded",
     "GraphQL: API rate limit already exceeded", "HTTP 401: Bad credentials",
     "error connecting to api.github.com"],
)  # fmt: skip
def test_a_forge_that_gives_no_answer_is_asked_once_per_render(text: str) -> None:
    """p1c-r2: a dead forge costs a render one failed read, not one per PR, and one note."""
    forge = Forge(events_error=GhError(text))
    reads = read_board(*_two_prs(), lambda repo: forge, lambda repo: None)
    assert forge.calls == ["label_events"]
    assert all(isinstance(v, Unlabelled) for v in reads.approvals.values())
    assert set(reads.approvals) == {"x", "y"} and reads.reruns == {}
    (note,) = [n for n in reads.notes if "#20" in n]
    assert "#21" in note and text in note


def test_a_refused_read_of_one_pr_leaves_the_others_read() -> None:
    """p1c-r2's other side: a 404 is an answer, so the next PR is still read."""

    class OneGone(Forge):
        def label_events(self, repo: str, number: int) -> list[dict[str, str]]:
            if number == 20:
                raise GhError("HTTP 404: Not Found")
            return super().label_events(repo, number)

    reads = read_board(*_two_prs(), lambda repo: OneGone(), lambda repo: None)
    assert isinstance(reads.approvals["x"], Unlabelled)
    assert isinstance(reads.approvals["y"], First)


def test_a_clone_that_is_gone_is_no_clone(tmp_path: Path) -> None:
    """p1c-r3: the driver was given a clone that was deleted since."""
    f, jd = _world(labels=[APPROVED_FR.name])
    reads = read_board(f, jd, lambda repo: Forge(), lambda repo: tmp_path / "gone")
    assert any("no local clone" in n for n in reads.notes) and reads.holds == {}


def test_a_hold_is_the_operators_move_only_for_a_pr_it_alone_stops() -> None:
    """p1c-r1: a held repo's approved green PR waits for the operator; a PR whose session is
    still at work waits for its agent, as in any repo."""
    from fr.triage.kanban import build_board

    held = BoardReads(approvals={"x": First("sha-20")}, holds={REPO: HOLD})
    f, jd = _world(labels=[APPROVED_FR.name])
    ready = build_board(f, jd, {}, reads=held).card("x")
    assert ready.needs_you and HOLD in ready.hint
    at_work = pr(20, "feat/batch-x", is_draft=True, checks={"pass": 1, "fail": 0, "pending": 0})
    f2 = facts([issue(1, prs=[at_work])], prs=[at_work], schema=10,
               config={REPO: {"queue": {"ci": "push"}}})  # fmt: skip
    card = build_board(f2, jd, {f"{REPO}/run/batch-x": "working"}, reads=held).card("x")
    assert not card.needs_you and HOLD not in card.hint
    assert card.wait is not None and card.wait.party == "agent"


def test_a_held_ejected_pr_waits_for_its_session_and_is_not_awaiting_review() -> None:
    """p1d-r1, p1e-r2: an approved PR the queue ejected at its head, in a held repo."""
    from fr.triage.kanban import build_board
    from fr.triage.scope_config import scope_id

    f, jd = _world(labels=[APPROVED_FR.name])
    raw = jd.model_dump(mode="json", by_alias=True) | {"schema": 17}
    raw["queues"] = [{"repo": REPO, "scope": scope_id(f.scope), "base": "a" * 40, "events": [
        {"kind": "queue_open", "at": "2026-10-01T12:10:00Z"},
        {"kind": "queue_eject", "at": "2026-10-01T13:00:00Z", "entry": {"batch": "x"},
         "reason": "red", "head": "sha-20", "checks": ["ci-ok"]}]}]  # fmt: skip
    held = BoardReads(approvals={"x": First("sha-20")}, holds={REPO: HOLD})
    board = build_board(f, Judgements.model_validate(raw), {f"{REPO}/run/batch-x": "working"},
                        reads=held)  # fmt: skip
    card = board.card("x")
    assert not card.needs_you and card.hint == ""
    assert card.wait is not None and card.wait.party == "agent"


# ==================================================== the lens reviews (l-*)


@pytest.mark.parametrize(
    ("changes", "said"),
    [
        ([HeadChange("2026-10-01T11:00:00Z", "", "sha-old", False),
          HeadChange("2026-10-01T12:30:00Z", "sha-old", "sha-20", True)], "force-pushed"),
        ([HeadChange("2026-10-01T11:00:00Z", "", "sha-old", False),
          HeadChange("2026-10-01T12:30:00Z", "sha-old", "sha-20", False)], "if the diff did"),
        (GhError("HTTP 404: activity"), "HTTP 404: activity"),
    ],
)  # fmt: skip
def test_a_label_put_on_an_older_head_does_not_count(changes: Any, said: str) -> None:
    """l-security-r2: the driver records no approval for a head pushed after the label, so the
    board shows none; a push record that could not be read is a note."""
    reads, forge, _ = _read(*_world(labels=[APPROVED_FR.name]), Forge(changes=changes))
    verdict = reads.approvals["x"]
    assert isinstance(verdict, Unlabelled) and said in str(verdict)
    if isinstance(changes, list):
        assert RELABEL in verdict.why  # the remedy, whichever push it was
    assert "pushes's" not in f"{reads.notes}"
    assert bool(_pr_notes(reads)) == isinstance(changes, Exception)
    assert set(forge.calls) <= READS


def test_a_token_right_after_a_colour_code_is_masked() -> None:
    """l-security-r1."""
    forge = Forge(events_error=GhError(f"HTTP 404: \x1b[31m{SECRET}\x1b[0m"))
    reads, _, _ = _read(*_world(labels=[APPROVED_FR.name]), forge)
    assert SECRET not in f"{reads.approvals} {reads.notes}" and "***" in _pr_notes(reads)[0]


def test_the_drivers_own_page_knows_a_rerun_the_forge_refused() -> None:
    """l-errors-r1: what the driver's memo holds decides on its pages, and is not changed."""
    from fr.triage.ci_rerun import RerunMemo

    memo = RerunMemo(red={(REPO, "sha-20")})
    assert _read(*_world(checks=RED))[0].reruns["x"].kind == "rerun"
    assert _read(*_world(checks=RED), rerun_memo=memo)[0].reruns["x"].kind == "red"
    fresh = RerunMemo()
    red = [_check("ci-ok", "failure"), _check("test", "failure")]
    reads = _read(*_world(checks=RED), Forge(checks=red), rerun_memo=fresh)[0]
    assert reads.reruns["x"].kind == "red" and fresh == RerunMemo()


def test_a_gate_list_no_clone_could_give_is_a_note(clone: Path) -> None:
    """l-errors-r2: with no `.fr/ci.yaml` to read and no required check, red is a guess."""
    none = Forge(required=())
    reads, _, _ = _read(*_world(checks=RED), none)
    assert reads.reruns["x"].kind == "red"
    (note,) = _pr_notes(reads)
    assert ".fr/ci.yaml" in note and "no local clone here" in note
    # a PR that really failed: no gate list could make it a re-run (l-errors-r6)
    real = Forge(checks=[_check("ci-ok", "failure"), _check("test", "failure")], required=())
    assert _pr_notes(_read(*_world(checks=RED), real)[0]) == []
    for bad in (Forge(checks=real.checks, required_error=GhError("HTTP 403: rules")),
                Forge(required_error=GhError("HTTP 403: rules"))):  # fmt: skip
        reads, _, _ = _read(*_world(checks=RED), bad)
        if bad.checks == real.checks:  # l-errors-r8: red whatever the list says, no note
            assert reads.reruns["x"].kind == "red" and _pr_notes(reads) == []
        else:
            (note,) = _pr_notes(reads)
            assert "gate checks were not read (HTTP 403: rules" in note
    # a re-run under way is a doubt too (l-tests-r17)
    going = [_check("ci-ok", "failure", attempt=2),
             _check("test", "x", attempt=2, status="in_progress")]  # fmt: skip
    (note,) = _pr_notes(_read(*_world(checks=RED), Forge(checks=going, required=()))[0])
    assert ".fr/ci.yaml" in note
    # another required check does not make the unread list known (l-errors-r5)
    (note,) = _pr_notes(_read(*_world(checks=RED), Forge(required=("dco",)))[0])
    assert ".fr/ci.yaml" in note
    # a base this clone never fetched (l-tests-r12)
    away = Forge(required=(), base="release/1")
    (note,) = _pr_notes(_read(*_world(checks=RED), away, clone=clone)[0])
    assert "origin/release/1 is not fetched" in note
    # a clone that has the base and names no gate: the driver knows as much, no note
    reads, _, _ = _read(*_world(checks=RED), Forge(required=()), clone=clone)
    assert reads.reruns["x"].kind == "red" and _pr_notes(reads) == []


def test_a_clone_git_refuses_says_so(
    board: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r3: `dubious ownership` is not "no local clone here"."""
    from fr.commands import triage_kanban_cmd
    from fr.triage.gitseam import GitError
    from fr.triage.model import Scope

    def refused(cls: Any, path: Any) -> Any:
        raise GitError("detected dubious ownership in repository")

    monkeypatch.setattr(triage_kanban_cmd.Checkout, "at", classmethod(refused))
    out, _, _ = triage_kanban_cmd.write_board(Scope(kind="repo", target=REPO), board[0],
                                           scope_args=SCOPE_ARGS)  # fmt: skip
    page = _flat(out)
    assert "dubious ownership" in page and "no local clone here" not in page


OTHER = "example-org/gadgets"


def _two_repos() -> tuple[Facts, Judgements]:
    """REPO's batch `x` (PR #20) and OTHER's `y` (PR #21), labelled, both with a queue."""
    a = pr(20, "feat/batch-x", labels=[APPROVED_FR.name], **DELIVERED)
    b = pr(21, "feat/batch-y", labels=[APPROVED_FR.name], repo=OTHER, **DELIVERED)
    f = facts([issue(1, prs=[a]), issue(2, repo=OTHER, prs=[b])], prs=[a, b], schema=10,
              config={r: {"queue": {"ci": "push"}} for r in (REPO, OTHER)})  # fmt: skip
    f = f.model_copy(update={"repos": [REPO, OTHER]})
    y = {**batch("y", [2], wave=1, events=[dispatch("y")]), "ids": ["gadgets#2"]}
    jd = judgements({"widgets#1": j(1), "gadgets#2": j(1)},
                    [batch("x", [1], wave=1, events=[dispatch("x")]), y], schema=9)  # fmt: skip
    return f, jd


def test_each_repo_of_a_scope_is_read_for_itself(
    clone: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r2: this clone's settings hold its own repo only, each repo has its own forge
    client, and one repo's silent forge leaves the other read."""
    from fr.commands import triage_kanban_cmd

    land_on_main(clone, "git:\n  push: ask\n")
    dead = Forge(events_error=GhError("HTTP 503"))
    alive = Forge()
    urls = {f"https://github.com/{REPO}": dead, f"https://github.com/{OTHER}": alive}
    monkeypatch.setattr(triage_kanban_cmd, "read_board", read_board)
    monkeypatch.setattr(triage_kanban_cmd, "make_client", lambda url: urls[url])
    monkeypatch.setattr(triage_kanban_cmd.Checkout, "at", classmethod(lambda cls, p: _Clone(clone)))
    reads = triage_kanban_cmd.board_reads(*_two_repos())
    assert set(reads.holds) == {REPO}
    assert any(n.startswith(OTHER) and "no local clone here" in n for n in reads.notes)
    assert isinstance(reads.approvals["x"], Unlabelled)
    assert reads.approvals["y"] == First("sha-21")


def test_a_ci_none_repos_red_pr_is_not_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """l-tests-r7: the driver takes it as green, so no answer could change the page."""
    from fr.commands import triage_kanban_cmd

    reads, forge, _ = _read(*_world(checks=RED), ci_none={REPO})
    assert reads.reruns == {} and "pr_view" not in forge.calls
    seen: dict[str, Any] = {}
    monkeypatch.setattr(triage_kanban_cmd, "read_board", lambda *a, **kw: seen.update(kw))
    triage_kanban_cmd.board_reads(*_world(checks=RED), {REPO})
    assert seen["ci_none"] == {REPO}


def test_a_holds_reason_is_masked_and_a_broken_read_holds(
    clone: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r4."""
    from fr.triage import board_reads

    land_on_main(clone, f"git:\n  push: {SECRET}\n")
    reads, _, _ = _read(*_world(), clone=clone)
    assert reads.holds[REPO] and SECRET not in reads.holds[REPO]

    def broken(root: Path) -> str | None:
        raise RuntimeError(f"disk gone {SECRET}")

    monkeypatch.setattr(board_reads, "refuse_unattended_under_ask", broken)
    reads, _, _ = _read(*_world(), clone=clone)
    assert "disk gone ***" in reads.holds[REPO] and "held" in reads.holds[REPO]


def test_the_pages_a_driver_writes_use_its_rerun_memo(board: tuple[Path, Forge]) -> None:
    """l-tests-r10: through `write_board` and `write_overview`, a refused re-run is red and one
    just asked for is under way."""
    import time
    from datetime import UTC, datetime

    from fr.commands.triage_cmd import write_overview
    from fr.commands.triage_kanban_cmd import write_board
    from fr.triage.ci_rerun import RerunMemo
    from fr.triage.model import Scope

    scope = Scope(kind="repo", target=REPO)

    def pages(memo: RerunMemo | None) -> tuple[str, str]:
        out, _, _ = write_board(scope, board[0], scope_args=SCOPE_ARGS, rerun_memo=memo)
        written = write_overview(scope, board[0], now=datetime.now(UTC), rerun_memo=memo)
        return _flat(out), written.path.read_text("utf-8")

    batches, backlog = pages(None)
    assert "re-run CI" in batches and 'data-need="failing-ci"' not in backlog
    batches, backlog = pages(RerunMemo(red={(REPO, "sha-21")}))
    assert "re-run CI" not in batches and 'data-need="failing-ci"' in backlog
    done = RerunMemo(done={(REPO, "sha-21", 1): time.monotonic()})
    reads = _read(*_two_prs(), rerun_memo=done)[0]
    assert reads.reruns["y"].kind == "wait" and reads.reruns["x"].kind == "rerun"


def test_every_surface_hands_ci_none_to_the_live_reads(
    board: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r11: a `ci none` repo's red PR is asked nothing by either page or the list."""
    from datetime import UTC, datetime

    from fr.cli import app
    from fr.commands import triage_queue_cmd
    from fr.commands.triage_cmd import write_overview
    from fr.commands.triage_kanban_cmd import write_board
    from fr.triage.model import Scope
    from typer.testing import CliRunner

    state, forge = board
    scope = Scope(kind="repo", target=REPO)
    out, _, _ = write_board(scope, state, scope_args=SCOPE_ARGS, ci_none={REPO})
    assert "re-run CI" not in _flat(out)
    write_overview(scope, state, now=datetime.now(UTC), ci_none={REPO})
    monkeypatch.setattr(triage_queue_cmd, "local_ci_none", lambda facts: (frozenset({REPO}), []))
    result = CliRunner().invoke(app, ["triage", "queue", "list", "--repo", REPO, "--dir",
                                      str(state)])  # fmt: skip
    assert result.exit_code == 0, result.output
    assert "pr_view" not in forge.calls


def test_a_merge_stop_is_a_need_while_the_driver_reruns_ci() -> None:
    """l-tests-r14: the card is in a Needs-you lane for its stop, so the Need is there too."""
    from fr.triage.kanban import build_board
    from fr.triage.merge_stops import MergeStop
    from fr.triage.views import needs_you

    f, jd = _world(checks=RED)
    stops = {"x": MergeStop("sha-20", "the queue stopped on it", "2026-10-01T12:00:00Z")}
    reads = BoardReads(reruns={"x": RerunVerdict("rerun", (1,))})
    assert build_board(f, jd, {}, reads=reads, stops=stops).card("x").needs_you
    needs = [n for n in needs_you(f, jd, stops=stops, reads=reads) if n.ref == "x"]
    assert any("the queue stopped on it" in n.text for n in needs), needs


def test_the_queue_list_says_it_does_not_read_the_last_final(
    board: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r18, l-docs-accuracy-r18: why a gated PR waits there, and where to look."""
    from fr.cli import app
    from fr.commands import triage_queue_cmd
    from typer.testing import CliRunner

    state, _ = board
    facts_file = state / "facts.json"
    text = facts_file.read_text("utf-8")
    label = f'"{APPROVED_FR.name}"'
    facts_file.write_text(text.replace(label, f'{label}, "gate:ops-post"'), "utf-8")
    approved = BoardReads(approvals={"x": First("sha-20")})
    monkeypatch.setattr(triage_queue_cmd, "board_reads", lambda *a, **kw: approved)
    result = CliRunner().invoke(app, ["triage", "queue", "list", "--repo", REPO, "--dir",
                                      str(state)])  # fmt: skip
    said = " ".join(result.stdout.split())
    assert "x waiting:" in said and "fr triage queue list does not read it" in said, said
    assert "only from the clone it runs in" not in said


def test_a_queue_with_only_an_operators_pr_shows_its_hold(clone: Path) -> None:
    """l-docs-accuracy-r19: the driver holds the repo whoever put the PR in its queue."""
    from fr.triage.scope_config import scope_id

    land_on_main(clone, "git:\n  pr: ask\n")
    f, jd = _world(state="MERGED")
    assert _read(f, jd, clone=clone)[0].holds == {}  # an empty queue: nothing to hold
    raw = jd.model_dump(mode="json", by_alias=True) | {"schema": 17}
    raw["queue_requests"] = [{"kind": "queue_add", "at": "2026-10-01T12:00:00Z", "repo": REPO,
                              "scope": scope_id(f.scope), "pr": 7, "by": "op"}]  # fmt: skip
    reads, forge, _ = _read(f, Judgements.model_validate(raw), clone=clone)
    assert "git.pr: ask" in reads.holds[REPO] and forge.calls == []
    raw["queue_requests"].append({**raw["queue_requests"][0], "kind": "queue_remove",
                                  "at": "2026-10-01T13:00:00Z"})  # fmt: skip
    # the request is over: an empty queue again (l-tests-r21)
    assert _read(f, Judgements.model_validate(raw), clone=clone)[0].holds == {}


def test_the_queue_list_asks_no_prerequisite_proof(
    board: tuple[Path, Forge], monkeypatch: pytest.MonkeyPatch
) -> None:
    """2026-12-batch-prerequisite-ancestry p2b-r5: `queue list` shows no proof, so it reads
    none."""
    from fr.cli import app
    from fr.commands import triage_queue_cmd
    from typer.testing import CliRunner

    state, _ = board
    asked: list[Any] = []
    real = triage_queue_cmd.board_reads

    def reads(*args: Any, **kwargs: Any) -> BoardReads:
        asked.append(kwargs.get("proofs", True))
        return real(*args, **kwargs)

    monkeypatch.setattr(triage_queue_cmd, "board_reads", reads)
    result = CliRunner().invoke(app, ["triage", "queue", "list", "--repo", REPO, "--dir",
                                      str(state)])  # fmt: skip
    assert result.exit_code == 0, result.output
    assert asked == [False]
