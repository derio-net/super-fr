"""What fr takes from the agents of a held review that went through a fix check, and the ways
on when a round cannot be answered (spec 2026-12-batch-review-convergence R1 to R5, R10 to
R13), on the phase review, the lens review and fr-debugging's review."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.unit.review_flows import KINDS, Flow, commit, held

pytestmark = pytest.mark.own_artifacts

FIX = "src/fix.py"


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


@pytest.fixture
def phase(tmp_path: Path, monkeypatch) -> Flow:
    return held("phase", tmp_path, monkeypatch)


def _said(out) -> str:
    return " ".join(str(out.output).split())


def _ok(out) -> str:
    assert out.exit_code == 0, out.output
    return _said(out)


def _refused(flow: Flow, run, *expected: str) -> str:
    cursor = flow.cursor_bytes()
    out = run()
    assert out.exit_code == 2, out.output
    for text in expected:
        assert text in _said(out), _said(out)
    assert flow.cursor_bytes() == cursor
    return _said(out)


def _second(flow: Flow) -> str:
    return flow.first.replace("r1", "r2")


def _fixed(flow: Flow, *more: tuple[str, str, str]):
    return ((flow.first, "in", "fixed"), *more)


def _opened(flow: Flow, files: dict[str, str | None] | None = None) -> tuple[str, str]:
    """A finding returned, its fix committed, the round open: `(from, to)`."""
    flow.review()
    end = commit(flow.repo, files or {FIX: "1\n"})
    _ok(flow.fix_check(flow.first))
    return flow.issue().product_head, end


def _check(flow: Flow, agent: str, start: str, end: str, line: str = "", **kw: str) -> None:
    flow.session.dispatch(agent, "general-purpose")
    _answer(flow, agent, start, end, line, **kw)


def _answer(flow: Flow, agent: str, start: str, end: str, line: str = "", **kw: str) -> None:
    lines = [line or f"{flow.first} | fixed | {FIX}"]
    flow.session.answer(agent, flow.check_return(start, end, lines, **kw))


# --- what a checker raised is part of the review -------------------------------------------


def test_a_checkers_new_finding_left_out_of_the_record_is_refused(flow: Flow) -> None:
    start, end = _opened(flow)
    new = _second(flow)
    _check(flow, "checker-1", start, end, new=f"{new} | in | the fix leaks the token")
    _refused(flow, lambda: flow.resolve(findings=_fixed(flow)), new, "checker-1")


def test_a_checkers_new_finding_keeps_its_scope(flow: Flow) -> None:
    start, end = _opened(flow)
    new = _second(flow)
    _check(flow, "checker-1", start, end, new=f"{new} | in | the fix leaks the token")
    findings = _fixed(flow, (new, "out", "out-of-scope"))
    _refused(flow, lambda: flow.resolve(findings=findings), "review_scope out", "tagged it in")


def test_a_findings_block_of_a_check_that_cannot_be_parsed_is_refused(flow: Flow) -> None:
    """Also when the agent that gave it is a reviewer that answered again since."""
    start, end = _opened(flow)
    flow.session.resume("reviewer-1", "check")
    _answer(flow, "reviewer-1", start, end, new="the fix leaks the token")
    _refused(flow, lambda: flow.resolve(findings=_fixed(flow)), "reviewer-1", "is not `<id>")
    later = commit(flow.repo, {FIX: "2\n"})
    _ok(flow.fix_check(flow.first))
    flow.session.resume("reviewer-1", "check the next one")
    _answer(flow, "reviewer-1", end, later)
    _refused(flow, lambda: flow.resolve(findings=_fixed(flow)), "reviewer-1", "is not `<id>")


# --- who reviewed the whole --------------------------------------------------------------------


def test_a_fix_checker_is_not_the_whole_reviews_reviewer(flow: Flow) -> None:
    start, end = _opened(flow)
    _check(flow, "checker-1", start, end)
    out = flow.resolve(findings=_fixed(flow), reviewer="checker-1")
    assert out.exit_code == 2, out.output
    expected = "no review-lens block" if flow.kind == "lens" else "checker-1 only checked a fix"
    assert expected in _said(out), _said(out)
