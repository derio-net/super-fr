"""What became of a fix check's round, and what every command does with it (spec
2026-12-batch-review-convergence R2 to R6, `fr.run.rounds`): each state of a round against
each command that meets it, over the code it covers, code that moved past it and code that was
taken back; and the answers that decide the state."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.unit.review_flows import KINDS, Flow, commit, git, held
from tests.unit.test_fix_check_answers import (
    FIX,
    _answer,
    _check,
    _fixed,
    _ok,
    _opened,
    _refused,
    _second,
)

pytestmark = pytest.mark.own_artifacts


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


@pytest.fixture
def phase(tmp_path: Path, monkeypatch) -> Flow:
    return held("phase", tmp_path, monkeypatch)


def _in_state(flow: Flow, state: str) -> None:
    start, end = _opened(flow)
    if state == "unanswered":
        return
    line = f"{flow.first} | still open | {FIX}" if state == "malformed" else ""
    kw = {"unrelated": FIX} if state == "void" else {}
    _check(flow, "checker-1", start, end, line, **kw)
    if state == "differing":
        _check(flow, "checker-2", start, end, f"{flow.first} | open | {FIX}")
    if state == "unreadable":
        flow.session.lose("checker-1")


# --- a fix that was taken back -----------------------------------------------------------


@pytest.mark.parametrize("answer", ["open", "fixed"])
def test_no_answer_of_a_fix_taken_back_makes_the_finding_fixed(flow: Flow, answer: str) -> None:
    start, end = _opened(flow)
    _check(flow, "checker-1", start, end, f"{flow.first} | {answer} | {FIX}")
    commit(flow.repo, {FIX: None}, "undo")
    _refused(flow, lambda: flow.resolve(findings=_fixed(flow)), f"{flow.first} recorded fixed")
    _ok(flow.resolve(findings=((flow.first, "in", "refuted"),)))
    ticket = flow.issue()
    assert len(ticket.answered_rounds) == 1 and ticket.checked_head == start


def test_a_fix_that_was_put_back_keeps_its_answer(phase: Flow) -> None:
    start, end = _opened(phase)
    _check(phase, "checker-1", start, end)
    git(phase.repo, "revert", "--no-edit", "HEAD")
    git(phase.repo, "revert", "--no-edit", "HEAD")
    _ok(phase.resolve(findings=_fixed(phase)))
    assert phase.issue().checked_head == end


@pytest.mark.parametrize("state", ["differing", "unreadable"])
def test_a_round_without_one_answer_never_makes_a_finding_fixed(phase: Flow, state: str) -> None:
    _in_state(phase, state)
    commit(phase.repo, {FIX: None}, "undo")
    _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), "no fix check of this review")


# --- which answer decides ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("files", "unrelated"),
    [(f"`{FIX}`", "none"), (f"./{FIX}", "none"), (FIX, "None"), (FIX, "`none`"), (FIX, "NONE.")],
)
def test_a_spelling_fr_understands_is_an_answer(phase: Flow, files: str, unrelated: str) -> None:
    start, end = _opened(phase)
    line = f"{phase.first} | fixed | {files}"
    _check(phase, "checker-1", start, end, line, unrelated=unrelated)
    _ok(phase.resolve(findings=_fixed(phase)))


@pytest.mark.parametrize("who", ["checker-1", "checker-2"])
def test_a_slip_asks_for_a_corrected_answer_from_that_agent_or_a_fresh_one(
    flow: Flow, who: str
) -> None:
    start, end = _opened(flow)
    slip = f"{flow.first} | fixed | {FIX} (new)"
    _check(flow, "checker-1", start, end, slip)
    said = _refused(
        flow,
        lambda: flow.resolve(findings=_fixed(flow)),
        "checker-1: files that did not change",
        "a corrected answer",
    )
    assert "voids" not in said
    if who == "checker-1":
        flow.session.resume(who, "correct it")
        _answer(flow, who, start, end)
    else:
        _check(flow, who, start, end)
    _ok(flow.resolve(findings=_fixed(flow)))


def test_an_incomplete_answer_is_not_held_against_a_whole_one(flow: Flow) -> None:
    second = _second(flow)
    flow.review("reviewer-1", f"{flow.first} | in | a", f"{second} | in | b")
    start = flow.issue().product_head
    end = commit(flow.repo, {FIX: "1\n", "src/other.py": "1\n"})
    _ok(flow.fix_check(flow.first, second))
    _check(flow, "checker-1", start, end)
    findings = _fixed(flow, (second, "in", "fixed"))
    said = _refused(flow, lambda: flow.resolve(findings=findings), f"no line for {second}")
    assert "voids" not in said
    lines = [f"{flow.first} | fixed | {FIX}", f"{second} | fixed | src/other.py"]
    flow.session.dispatch("checker-2", "general-purpose")
    flow.session.answer("checker-2", flow.check_return(start, end, lines))
    _ok(flow.resolve(findings=findings))


def test_the_same_findings_in_another_order_are_the_same_round(flow: Flow) -> None:
    second = _second(flow)
    flow.review("reviewer-1", f"{flow.first} | in | a", f"{second} | in | b")
    commit(flow.repo, {FIX: "1\n"})
    _ok(flow.fix_check(flow.first, second))
    cursor = flow.cursor_bytes()
    _ok(flow.fix_check(second, flow.first, second))
    assert flow.cursor_bytes() == cursor


def test_a_transcript_lost_before_the_review_makes_no_round_count(flow: Flow) -> None:
    flow.session.dispatch("old-helper", "general-purpose", at="2020-01-01T00:00:00.000Z")
    flow.session.lose("old-helper")
    _opened(flow)
    commit(flow.repo, {FIX: "2\n"})
    assert "round 1 of 3" in _ok(flow.fix_check(flow.first))
    _refused(flow, lambda: flow.resolve(findings=_fixed(flow)), "has no answer yet")
