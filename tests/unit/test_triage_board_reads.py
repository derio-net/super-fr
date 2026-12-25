"""The board's live answers (spec 2026-12-batch-triage-board-fixes R1-R5): what the driver
would decide about a label's adder, a cancelled-only red PR and a repo whose git settings
ask, read at render time through the driver's own rules (`fr.triage.board_reads`)."""

from __future__ import annotations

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
