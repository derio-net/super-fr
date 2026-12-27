"""What the last review of phase 1 left: a void round that a finding about its own unrelated
change cannot cure, one that an already checked finding can, a finding fixed without code
after its code fix was undone, and a findings block fr cannot parse that a later answer must
repeat (spec 2026-12-batch-review-convergence R3 to R5)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.unit.review_flows import KINDS, Flow, commit, held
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
from tests.unit.test_review_honest_runs import OTHER, ROW

pytestmark = pytest.mark.own_artifacts


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


@pytest.fixture
def phase(tmp_path: Path, monkeypatch) -> Flow:
    return held("phase", tmp_path, monkeypatch)


def _third(flow: Flow) -> str:
    return flow.first.replace("r1", "r3")


@pytest.mark.parametrize("scope", ["in", "out"])
def test_a_finding_raised_about_the_unrelated_change_does_not_cure_its_void(
    flow: Flow, scope: str
) -> None:
    second = _second(flow)
    flow.review()
    start = flow.issue().product_head
    end = commit(flow.repo, {FIX: "1\n", OTHER: "retries = 9\n"})
    _ok(flow.fix_check(flow.first))
    raised = f"{second} | {scope} | {OTHER} changes the retries, which nobody asked for"
    line = f"{flow.first} | fixed | {FIX}"
    _check(flow, "checker-1", start, end, line, unrelated=OTHER, new=raised)
    findings = _fixed(flow, (second, scope, "out-of-scope"))
    said = _refused(flow, lambda: flow.resolve(findings=findings), "voids the review")
    assert "did not name" not in said
    _refused(flow, lambda: flow.fix_check(flow.first, second), "voids the review")


def test_what_a_replaced_void_rounds_checker_raised_is_kept_and_names_nothing(
    flow: Flow,
) -> None:
    second, third = _second(flow), _third(flow)
    flow.review("reviewer-1", f"{flow.first} | in | a", f"{second} | in | b")
    start = flow.issue().product_head
    end = commit(flow.repo, {FIX: "1\n", OTHER: "1\n"})
    _ok(flow.fix_check(flow.first))
    line = f"{flow.first} | fixed | {FIX}"
    _check(flow, "checker-1", start, end, line, unrelated=OTHER, new=f"{third} | in | {OTHER}")
    _ok(flow.fix_check(flow.first, second))  # second was forgotten: this round replaces it
    end = flow.issue().pending_round.results["to"]
    _check(flow, "checker-2", start, end, line, unrelated=OTHER)
    said = _refused(flow, lambda: flow.fix_check(flow.first, second, third), "voids the review")
    assert "did not name" not in said
    # The second checker names both files: what the first one raised is still owed.
    flow.session.resume("checker-2", "the other file is second's")
    _answer(flow, "checker-2", start, end, f"{line}\n{second} | fixed | {OTHER}")
    flow.session.lose("checker-1")
    findings = _fixed(flow, (second, "in", "fixed"))
    _refused(flow, lambda: flow.resolve(findings=findings), third)
    _ok(flow.resolve(findings=(*findings, (third, "in", "refuted"))))


def test_a_finding_checked_fixed_before_may_be_named_to_cure_a_void(phase: Flow) -> None:
    second = _second(phase)
    phase.review("reviewer-1", f"{phase.first} | in | a", f"{second} | in | b")
    start = phase.issue().product_head
    end = commit(phase.repo, {FIX: "1\n"})
    _ok(phase.fix_check(phase.first))
    _check(phase, "checker-1", start, end, f"{phase.first} | fixed | {FIX}")
    later = commit(phase.repo, {FIX: "2\n", OTHER: "1\n"})
    _ok(phase.fix_check(second))
    _check(phase, "checker-2", end, later, f"{second} | fixed | {OTHER}", unrelated=FIX)
    said = _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), "voids", phase.first)
    assert "did not name" in said
    assert "round 2 of 3" in _ok(phase.fix_check(phase.first, second))
    later = phase.issue().pending_round.results["to"]
    both = f"{phase.first} | fixed | {FIX}\n{second} | fixed | {OTHER}"
    _check(phase, "checker-3", end, later, both)
    _ok(phase.resolve(findings=_fixed(phase, (second, "in", "fixed"))))


def test_a_finding_fixed_without_code_after_its_code_fix_was_undone_is_checked(
    phase: Flow,
) -> None:
    start, end = _opened(phase)
    _check(phase, "checker-1", start, end, f"{phase.first} | open | {FIX}")
    commit(phase.repo, {FIX: None, ROW: "row: 1\n"}, "undo, the row is the fix")
    assert "round 2 of 3" in _ok(phase.fix_check(phase.first))
    assert phase.briefs[start, start].files == ()
    _check(phase, "checker-2", start, start, f"{phase.first} | fixed | none")
    _ok(phase.resolve(findings=_fixed(phase)))


@pytest.mark.parametrize("repeats", [False, True])
def test_a_findings_block_fr_cannot_parse_stands_until_a_later_answer_repeats_its_ids(
    phase: Flow, repeats: bool, monkeypatch
) -> None:
    """In a round over the same commits, which fr opened before it refused that."""
    start, end = _opened(phase)
    late, lost = _second(phase), _third(phase)
    phase.review("reviewer-2", f"{late} | in | the same defect")
    _check(phase, "checker-1", start, end, new=f"{lost} | in-scope | the token is still logged")
    _refused(phase, lambda: phase.fix_check(late), "Send checker-1 back")
    with monkeypatch.context() as older:
        older.setattr("fr.run.fix_check.uncorrected", lambda *a, **k: [])
        _ok(phase.fix_check(late))
    phase.session.resume("checker-1", "round 2")
    new = f"{lost} | in | the token is still logged" if repeats else "none"
    _answer(phase, "checker-1", start, end, new=new)
    findings = _fixed(phase, (late, "in", "fixed"))
    if not repeats:
        _refused(phase, lambda: phase.resolve(findings=findings), "checker-1")
        return
    _refused(phase, lambda: phase.resolve(findings=findings), lost)
    _ok(phase.resolve(findings=(*findings, (lost, "in", "refuted"))))
