"""Who may review and who may check a fix (spec 2026-12-batch-review-convergence R10 to
R13): a whole review needs a fresh reviewer on every harness; a fix check takes a fresh agent,
or a first reviewer or earlier checker resumed with nothing done in between, where a resume
can be read; never the implementer, a phase executor or an agent sent to write the fix."""

from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pytest
from fr.run import units
from fr.run.model import load_run_state

from tests.unit.omp_flow import on_omp
from tests.unit.review_flows import KINDS, Flow, commit, held, sessions

pytestmark = pytest.mark.own_artifacts

FIX = "src/fix.py"


@pytest.fixture(params=["claude-code", "omp"])
def harness(request, monkeypatch) -> str:
    if request.param == "omp":
        on_omp(monkeypatch)
    return request.param


@pytest.fixture(params=KINDS)
def flow(request, harness: str, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


def _ago(seconds: int) -> str:
    return sessions.stamp(_dt.datetime.now(_dt.UTC) - _dt.timedelta(seconds=seconds))


def _issued(flow: Flow) -> str:
    attempt = units.last_attempt(load_run_state(flow.repo, flow.run), flow.key)
    assert attempt is not None and attempt.ticket is not None
    return attempt.ticket.product_head


def _round(flow: Flow) -> tuple[str, str]:
    """The reviewer's finding fixed and a round opened: `(from, to)`."""
    end = commit(flow.repo, {FIX: "fixed\n"})
    out = flow.fix_check(flow.first)
    assert out.exit_code == 0, out.output
    return _issued(flow), end


def _answer(flow: Flow, agent: str, start: str, end: str, **kw: str) -> None:
    flow.session.answer(agent, flow.check_return(start, end, flow.obedient(start, end)), **kw)


def _resolved(flow: Flow, reviewer: str = "reviewer-1"):
    return flow.resolve(findings=((flow.first, "in", "fixed"),), reviewer=reviewer)


def _said(out) -> str:
    return " ".join(str(out.output).split())


# --- who checks ----------------------------------------------------------------------


def test_a_resumed_first_reviewer_with_a_new_answer_checks(flow: Flow) -> None:
    flow.review()
    start, end = _round(flow)
    flow.session.resume("reviewer-1", "check the fix")
    _answer(flow, "reviewer-1", start, end)
    out = _resolved(flow)
    assert out.exit_code == 0, out.output


def test_an_agent_that_answers_in_plain_text_reviews_and_checks(
    tmp_path: Path, monkeypatch
) -> None:
    """A Claude Code agent may end its turn with a text and no handback."""
    flow = held("phase", tmp_path, monkeypatch)
    flow.session.dispatch("reviewer-1", "general-purpose")
    flow.session.say("reviewer-1", flow.reviewer_return(f"{flow.first} | in | x"))
    start, end = _round(flow)
    flow.session.resume("reviewer-1", "check the fix")
    checked = flow.check_return(start, end, flow.obedient(start, end))
    flow.session.say("reviewer-1", checked)
    out = _resolved(flow)
    assert out.exit_code == 0, out.output


def test_a_resumed_earlier_checker_checks_the_next_round(flow: Flow) -> None:
    flow.review()
    start, end = _round(flow)
    flow.session.dispatch("checker-1", "general-purpose")
    _answer(flow, "checker-1", start, end)
    later = commit(flow.repo, {FIX: "fixed again\n"})
    out = flow.fix_check(flow.first)
    assert out.exit_code == 0, out.output
    assert "round 2 of 3" in out.output
    flow.session.resume("checker-1", "check the next fix")
    _answer(flow, "checker-1", end, later)
    out = _resolved(flow)
    assert out.exit_code == 0, out.output


@pytest.mark.parametrize(
    "who",
    [
        "phase-executor",
        "fixer",
        "fixer-with-a-review-block",
        "busy-reviewer",
        "reviewer-that-fixed",
        "old-answer",
        "no-fixture",
    ],
)
def test_a_checker_that_may_not_count_is_refused(
    flow: Flow, harness: str, who: str, monkeypatch
) -> None:
    flow.review()
    if who == "fixer":
        flow.session.dispatch("fixer-1", "general-purpose")
        flow.session.answer("fixer-1", "I fixed it.")
    if who == "fixer-with-a-review-block":
        flow.session.dispatch("fixer-1", "general-purpose")
        flow.session.answer("fixer-1", flow.reviewer_return("none"))
    if who == "busy-reviewer":
        flow.session.resume("reviewer-1", "fix it yourself")
        flow.session.answer("reviewer-1", "Fixed it.")
    if who == "reviewer-that-fixed":  # its report of the fix looks like a review
        flow.session.resume("reviewer-1", "fix it yourself")
        flow.session.answer("reviewer-1", flow.reviewer_return("none"))
    start, end = _round(flow)
    if who == "phase-executor":
        flow.session.dispatch("exec-1", "super-fr:fr-phase-executor")
        _answer(flow, "exec-1", start, end)
        expected = "never checks it"
    elif who.startswith("fixer"):
        flow.session.resume("fixer-1", "now check it")
        _answer(flow, "fixer-1", start, end)
        expected = "only a first reviewer or an earlier checker"
    elif who in ("busy-reviewer", "reviewer-that-fixed"):
        flow.session.resume("reviewer-1", "now check it")
        _answer(flow, "reviewer-1", start, end)
        expected = "did something between its last answer"
    elif who == "old-answer":
        _answer(flow, "reviewer-1", start, end, at=_ago(3600))
        expected = "gave no new answer since"
    else:
        monkeypatch.setattr("fr.run.observed.RESUME_READABLE", {})
        flow.session.resume("reviewer-1", "check it")
        _answer(flow, "reviewer-1", start, end)
        expected = f"fr cannot read a resumed agent's answer on {harness}"
    cursor = flow.cursor_bytes()
    out = _resolved(flow)
    assert out.exit_code == 2, out.output
    assert expected in _said(out), _said(out)
    assert flow.cursor_bytes() == cursor


def test_the_phases_implementer_never_checks(harness: str, tmp_path: Path, monkeypatch) -> None:
    flow = held("phase", tmp_path, monkeypatch, implementer="exec-7")
    flow.review()
    start, end = _round(flow)
    flow.session.resume("exec-7", "check it")
    _answer(flow, "exec-7", start, end)
    out = _resolved(flow)
    assert out.exit_code == 2, out.output
    assert "never checks it" in _said(out)


# --- who reviews ---------------------------------------------------------------------


def test_a_whole_review_refuses_a_resumed_agent(flow: Flow) -> None:
    flow.session.dispatch("old-1", "general-purpose", at=_ago(3600))
    flow.session.answer("old-1", flow.reviewer_return("none"), at=_ago(3500))
    flow.session.resume("old-1", "review this")
    flow.session.answer("old-1", flow.reviewer_return())
    out = flow.resolve(findings=((flow.first, "in", "fixed"),), reviewer="old-1")
    assert out.exit_code == 2, out.output
    assert "a whole review needs a fresh reviewer" in _said(out)


def test_the_four_refusals_differ_and_each_names_its_next_step(flow: Flow) -> None:
    from fr.run.evidence.review import who_counts_refusal

    texts = {
        case: who_counts_refusal(case, "a-1", check=True, detail="x")  # type: ignore[arg-type]
        for case in ("never", "stale", "other-commit", "unreadable-resume")
    }
    assert len(set(texts.values())) == 4
    assert "never dispatched" in texts["never"] and "Dispatch a fresh" in texts["never"]
    assert "gave no new answer" in texts["stale"] and "brief" in texts["stale"]
    assert "another commit" in texts["other-commit"] and "brief again" in texts["other-commit"]
    assert "cannot read" in texts["unreadable-resume"]
    assert "Dispatch a fresh" in texts["unreadable-resume"]
    flow.session.dispatch("old-2", "general-purpose", at=_ago(3600))
    stale = flow.resolve(findings=(), reviewer="old-2")
    never = flow.resolve(findings=(), reviewer="nobody-9")
    assert "gave no new answer since" in _said(stale), _said(stale)
    assert "never dispatched that agent" in _said(never), _said(never)


def test_a_whole_review_on_opencode_refuses_a_resumed_child(tmp_path: Path, monkeypatch) -> None:
    """OpenCode records a resume as a second dispatch of the same child session."""
    from fr.run import observed
    from fr.run.evidence.review import verify_reviewer
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.model import parse_run_state
    from fr.run.verdict import RunRefusal

    from tests.unit.test_agent_answers import _oc, _resumed_db
    from tests.unit.test_fix_check import V14

    view = observed.OpenCodeSession(_resumed_db(tmp_path), "ses_run")
    monkeypatch.setattr("fr.run.observed.observed_session", lambda env, *a, **k: view)
    state = parse_run_state(V14)
    with pytest.raises(RunRefusal) as refused:
        verify_reviewer(
            "phase/1/review-phase",
            "ses_gen1",
            state,
            target=EvidenceTarget("plan", 1),
            opened=_oc(150_000).isoformat(),
            warn=lambda _say: None,
        )
    assert "a whole review needs a fresh reviewer" in str(refused.value)


# --- the briefs say it first ---------------------------------------------------------


def _find(value: object, key: str) -> str | None:
    if isinstance(value, dict):
        if isinstance(value.get(key), str):
            return value[key]
        return next((f for v in value.values() if (f := _find(v, key))), None)
    return None


def test_each_review_brief_and_the_fix_check_brief_say_who_counts(flow: Flow) -> None:
    out = flow.cli("run", "advance", flow.run, "--redispatch")
    assert out.exit_code == 0, out.output
    brief, _ = json.JSONDecoder().raw_decode(out.output, out.output.index("{"))
    said = _find(brief, "who_counts")
    assert said and "fresh reviewer" in said and "resumed" in said
    flow.review()
    commit(flow.repo, {FIX: "fixed\n"})
    out = flow.fix_check(flow.first)
    assert out.exit_code == 0, out.output
    assert "A fix check counts a fresh agent" in _said(out)


def test_on_a_harness_without_a_captured_resume_the_brief_offers_fresh_agents_only() -> None:
    from fr.run.evidence.review import who_counts

    assert "only a fresh agent" in who_counts("opencode", check=True)
    assert "no fix check is accepted" in who_counts("hermes", check=True)
    assert "resumed after it opened" in who_counts("omp", check=True)
