"""What became of a fix check's round, and what every command does with it (spec
2026-12-batch-review-convergence R2 to R6, `fr.run.rounds`): each state of a round against
each command that meets it, over the code it covers, code that moved past it and code that was
taken back; and the answers that decide the state."""

from __future__ import annotations

import json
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


# --- advance and status ---------------------------------------------------------------


def test_advance_and_status_say_what_the_review_waits_for(flow: Flow) -> None:
    flow.review()
    commit(flow.repo, {FIX: "1\n"})
    ways = ("fr run fix-check", "--fixes <ids>", "--abandoned", f"fr run advance {flow.run}")
    said = _refused(flow, flow.advance, "since the checked commit", *ways)
    status = _ok(flow.cli("run", "status", flow.run))
    assert "since the checked commit" in status and all(w in status for w in ways)
    _ok(flow.fix_check(flow.first))
    ticket, revision = flow.ticket()
    waits = (
        "the review waits for its fix check: round 1 (",
        f"ticket {ticket}, revision {revision}",
        "has no answer yet",
    )
    said = _refused(flow, flow.advance, *waits)
    assert "restore or abandon" not in said and "changed product code" not in said
    status = _ok(flow.cli("run", "status", flow.run))
    assert all(w in status for w in waits)
    unit = json.loads(flow.cli("run", "status", flow.run, "--json").output)
    unit = unit.get("unit", unit)
    assert unit["wake"] == "fix check" and len(unit["blockers"]) == 1
    assert waits[0] in unit["blockers"][0] and waits[1] in unit["blockers"][0]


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


# --- the findings its checkers return -----------------------------------------------------


@pytest.mark.parametrize("honest", [False, True])
def test_a_checkers_finding_is_kept_when_the_session_changes(
    flow: Flow, monkeypatch, honest: bool
) -> None:
    start, end = _opened(flow)
    new = _second(flow)
    _check(flow, "checker-1", start, end, new=f"{new} | in | leaks the token")
    flow.move_to("second-session", monkeypatch)
    flow.review("reviewer-2", "none")
    if honest:
        findings = _fixed(flow, (new, "in", "refuted"))
        _ok(flow.resolve(findings=findings, reviewer="reviewer-2"))
        return
    said = _refused(flow, lambda: flow.resolve(reviewer="reviewer-2"), f"{new}", "checker-1")
    assert flow.first in said and "reviewer-1" in said


def test_one_new_id_of_two_checkers_is_two_findings(flow: Flow) -> None:
    start, end = _opened(flow)
    new, free = _second(flow), flow.first.replace("r1", "r3")
    _check(flow, "checker-1", start, end, new=f"{new} | in | leaks the token")
    _check(flow, "checker-2", start, end, new=f"{new} | in | races on close")
    findings = _fixed(flow, (new, "in", "refuted"))
    _refused(
        flow,
        lambda: flow.resolve(findings=findings),
        f"{new} is returned by both checker-1 and checker-2",
        f"send checker-2 back to return its own again under {free}",
    )
    _refused(flow, lambda: flow.fix_check(new), "send checker-2 back")
    flow.session.resume("checker-2", "number yours again")
    _answer(flow, "checker-2", start, end, new=f"{free} | in | races on close")
    _refused(flow, lambda: flow.resolve(findings=findings), free, "checker-2")
    _ok(flow.resolve(findings=(*findings, (free, "in", "refuted"))))


@pytest.mark.parametrize("name", ["a-checker", "z-checker"])
def test_a_known_id_a_checker_repeats_is_no_new_finding(flow: Flow, name: str) -> None:
    start, end = _opened(flow)
    new = _second(flow)
    raised = f"{flow.first} | in | still broken\n{new} | in | and this"
    _check(flow, name, start, end, f"{flow.first} | open | {FIX}", new=raised)
    later = commit(flow.repo, {FIX: "2\n"})
    _ok(flow.fix_check(flow.first, new))
    flow.session.dispatch("m-checker", "general-purpose")
    lines = [f"{flow.first} | fixed | {FIX}", f"{new} | fixed | {FIX}"]
    repeated = flow.check_return(end, later, lines, new=f"{new} | in | was there")
    flow.session.answer("m-checker", repeated)
    _ok(flow.resolve(findings=_fixed(flow, (new, "in", "fixed"))))


def test_a_later_answer_to_an_earlier_round_takes_nothing_back(phase: Flow) -> None:
    start, end = _opened(phase)
    _check(phase, "checker-1", start, end, f"{phase.first} | open | {FIX}")
    later = commit(phase.repo, {FIX: "2\n"})
    _ok(phase.fix_check(phase.first))
    phase.session.resume("checker-1", "check the next")
    _answer(phase, "checker-1", end, later)
    phase.session.resume("checker-1", "number the first one's again")
    _answer(phase, "checker-1", start, end, f"{phase.first} | open | {FIX}")
    _ok(phase.resolve(findings=_fixed(phase)))


# --- a quoted fence -------------------------------------------------------------------------


@pytest.mark.parametrize("during", [False, True])
def test_a_reviewer_that_quotes_a_fix_check_fence_is_a_reviewer(
    flow: Flow, monkeypatch, during: bool
) -> None:
    quote = "The example is wrong:\n\n```fix-check\nfrom: <commit>\nto: <commit>\n```\n\n"
    if not during:
        flow.session.dispatch("reviewer-1", "general-purpose")
        row = f"{flow.first} | in | x"
        flow.session.answer("reviewer-1", quote + flow.reviewer_return(row))
        _ok(flow.resolve(findings=((flow.first, "in", "refuted"),)))
        return
    start, end = _opened(flow)
    flow.session.dispatch("reviewer-2", "general-purpose")
    flow.session.answer("reviewer-2", quote + flow.reviewer_return("none"))
    _check(flow, "checker-1", start, end)
    _ok(flow.resolve(findings=_fixed(flow), reviewer="reviewer-2"))
