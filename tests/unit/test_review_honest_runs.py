"""What an honest run meets in a held review's fix checks: a checker that does what its brief
says, a late or forgotten finding, a file its reviewer read that the fix removed, a slip in a
findings block, and a transcript or session that is gone (spec 2026-12-batch-review-convergence
R1, R3 to R5, R9)."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest
import yaml
from fr.run.fix_check import rounds_used
from fr.run.model import load_run_state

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
from tests.unit.test_review_limit import _next_second

pytestmark = pytest.mark.own_artifacts

ROW = "docs/acceptance/features/x.yaml"
OTHER = "src/other.py"


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


@pytest.fixture
def phase(tmp_path: Path, monkeypatch) -> Flow:
    return held("phase", tmp_path, monkeypatch)


@pytest.fixture
def lens(tmp_path: Path, monkeypatch) -> Flow:
    return held("lens", tmp_path, monkeypatch)


def _named(said: str, verb: str) -> str:
    """The one whole `fr run <verb>` command `said` names."""
    (found,) = dict.fromkeys(re.findall(rf"`fr (run {verb} [^`<]+)`", said))
    return found


# --- a checker that does what its brief says ----------------------------------------------


@pytest.mark.parametrize("where", [*KINDS, "quiet"])
def test_a_checker_that_accounts_for_the_whole_diff_is_answered(
    where, tmp_path: Path, monkeypatch
) -> None:
    """`git diff` between the two commits shows fr's own run file too under `repo`."""
    quiet = where == "quiet"
    flow = held("debug" if quiet else where, tmp_path, monkeypatch, quiet=quiet)
    start, end = _opened(flow)
    for n, state in ((1, "open"), (2, "fixed")):
        shown = git(flow.repo, "diff", "--name-only", start, end).split()
        own = [path for path in shown if path != FIX]
        assert bool(own) is not quiet, shown
        assert flow.briefs[start, end].files == (FIX,)
        flow.session.dispatch(f"checker-{n}", "general-purpose")
        lines = flow.obedient(start, end, **{flow.first.replace("-", "_"): state})
        unrelated = ", ".join(own) or "none"
        answer = flow.check_return(start, end, lines, unrelated=unrelated)
        flow.session.answer(f"checker-{n}", answer)
        if n == 1:
            start, end = end, commit(flow.repo, {FIX: "2\n"})
            assert "round 2 of 3" in _ok(flow.fix_check(flow.first))
    _ok(flow.resolve(findings=_fixed(flow)))


def test_an_acceptance_row_may_be_named_as_the_fix(flow: Flow) -> None:
    second = _second(flow)
    flow.review("reviewer-1", f"{flow.first} | in | a", f"{second} | in | the row is missing")
    start = flow.issue().product_head
    end = commit(flow.repo, {FIX: "1\n", ROW: "row: 1\n"})
    _ok(flow.fix_check(flow.first, second))
    flow.session.dispatch("checker-1", "general-purpose")
    lines = [f"{flow.first} | fixed | {FIX}", f"{second} | fixed | {ROW}"]
    flow.session.answer("checker-1", flow.check_return(start, end, lines))
    _check(flow, "checker-2", start, end)  # it names no file for the row: the same answer
    _ok(flow.resolve(findings=_fixed(flow, (second, "in", "fixed"))))


def test_a_path_that_did_not_change_is_still_a_slip(phase: Flow) -> None:
    start, end = _opened(phase)
    _check(phase, "checker-1", start, end, f"{phase.first} | fixed | {FIX}, {ROW}")
    _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), "did not change in", ROW)


def test_the_brief_lists_each_path_in_a_spelling_the_block_takes(phase: Flow) -> None:
    files = {"src/a, b.py": "1\n", "src/é.py": "1\n", 'src/"q".py': "1\n", "src/t\tb.py": "1\n"}
    phase.review()
    end = commit(phase.repo, files)
    out = phase.fix_check(phase.first)
    brief = phase.briefs[phase.issue().product_head, end]
    assert out.exit_code == 0 and len(brief.files) == 4, out.output
    phase.session.dispatch("checker-1", "general-purpose")
    answer = phase.check_return(brief.start, end, brief.lines())
    phase.session.answer("checker-1", answer)
    _ok(phase.resolve(findings=_fixed(phase)))


# --- a finding that came late, or that the round forgot -----------------------------------


@pytest.mark.parametrize("who", ["checker", "reviewer"])
def test_a_late_finding_is_checked_over_the_code_already_checked(flow: Flow, who: str) -> None:
    """Its fix is an acceptance row, or was in the checked change already."""
    if who == "reviewer" and flow.kind == "lens":
        pytest.skip("one reviewer per lens")
    start, end = _opened(flow)
    late = _second(flow)
    if who == "reviewer":
        flow.review("reviewer-2", f"{late} | in | the same defect")
    new = f"{late} | in | the row is missing" if who == "checker" else "none"
    _check(flow, "checker-1", start, end, new=new)
    if who == "checker":
        commit(flow.repo, {ROW: "row: 1\n"}, "row")
    findings = _fixed(flow, (late, "in", "fixed"))
    _refused(flow, lambda: flow.resolve(findings=findings), f"{late} recorded fixed")
    assert "round 2 of 3" in _ok(flow.fix_check(late))
    # The checker decides: open first, then fixed once it looked again.
    states = {late.replace("-", "_"): "open"}
    flow.session.dispatch("checker-2", "general-purpose")
    lines = flow.obedient(start, end, **states)
    flow.session.answer("checker-2", flow.check_return(start, end, lines))
    _refused(flow, lambda: flow.resolve(findings=findings), f"{late} recorded fixed", "says open")
    flow.session.resume("checker-2", "look again")
    _answer(flow, "checker-2", start, end)
    _ok(flow.resolve(findings=findings))
    assert flow.issue().checked_head == end


def test_a_late_finding_is_checked_also_where_the_fix_was_taken_back(phase: Flow) -> None:
    start, end = _opened(phase)
    late = _second(phase)
    _check(phase, "checker-1", start, end, new=f"{late} | in | the row is missing")
    commit(phase.repo, {FIX: None, ROW: "row: 1\n"}, "undo, and the row")
    _refused(phase, lambda: phase.fix_check(phase.first), "nothing to check")
    _ok(phase.fix_check(late))
    assert phase.briefs[start, start].files == ()
    _check(phase, "checker-2", start, start)
    _ok(phase.resolve(findings=((phase.first, "in", "refuted"), (late, "in", "fixed"))))


@pytest.mark.parametrize("put_back", [False, True])
def test_a_round_that_names_the_forgotten_finding_replaces_the_void_one(
    flow: Flow, put_back: bool
) -> None:
    second = _second(flow)
    flow.review("reviewer-1", f"{flow.first} | in | a", f"{second} | in | b")
    start = flow.issue().product_head
    end = commit(flow.repo, {FIX: "1\n", OTHER: "1\n"})
    _ok(flow.fix_check(flow.first))
    _check(flow, "checker-1", start, end, f"{flow.first} | fixed | {FIX}", unrelated=OTHER)
    findings = _fixed(flow, (second, "in", "fixed"))
    said = _refused(flow, lambda: flow.resolve(findings=findings), "voids the review", second)
    command = _named(said, "fix-check")
    assert f"--fixes {flow.first},{second}" in command
    if put_back:
        git(flow.repo, "revert", "--no-edit", "HEAD")
        git(flow.repo, "revert", "--no-edit", "HEAD")
    out = flow.cli(*shlex.split(command))
    assert "round 1 of 3" in _ok(out)
    # The void answer is about the round before: nothing of it is carried over.
    end = flow.issue().pending_round.results["to"]
    _refused(flow, lambda: flow.resolve(findings=findings), "has no answer yet")
    lines = [f"{flow.first} | fixed | {FIX}", f"{second} | fixed | {OTHER}"]
    if put_back:
        flow.session.dispatch("checker-2", "general-purpose")
        flow.session.answer("checker-2", flow.check_return(start, end, lines))
    else:  # an earlier checker of the review may be resumed
        flow.session.resume("checker-1", "both are named now")
        flow.session.answer("checker-1", flow.check_return(start, end, lines))
    _ok(flow.resolve(findings=findings))
    state = load_run_state(flow.repo, flow.run)
    assert rounds_used(state, state.cursor, flow.key) in (0, 1)
    assert len(flow.issue().answered_rounds) == 1


def test_a_void_round_is_void_again_when_the_new_checker_says_so(phase: Flow) -> None:
    second = _second(phase)
    phase.review("reviewer-1", f"{phase.first} | in | a", f"{second} | in | b")
    start = phase.issue().product_head
    commit(phase.repo, {FIX: "1\n", OTHER: "1\n"})
    for n, fixes in enumerate(((phase.first,), (phase.first, second)), 1):
        _ok(phase.fix_check(*fixes))
        end = phase.issue().pending_round.results["to"]
        lines = [f"{fid} | fixed | {FIX if fid == phase.first else 'none'}" for fid in fixes]
        phase.session.dispatch(f"checker-{n}", "general-purpose")
        answer = phase.check_return(start, end, lines, unrelated=OTHER)
        phase.session.answer(f"checker-{n}", answer)
    said = _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), "voids", "checker-2")
    assert "which the round did not name" not in said
    _refused(phase, lambda: phase.fix_check(second), "voids the review")


def test_a_void_by_a_merge_is_not_cured_by_naming_more(phase: Flow) -> None:
    second = _second(phase)
    phase.review("reviewer-1", f"{phase.first} | in | a", f"{second} | in | b")
    start = phase.issue().product_head
    branch = git(phase.repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    git(phase.repo, "checkout", "-q", "-b", "side", start)
    commit(phase.repo, {OTHER: "side\n"}, "side")
    git(phase.repo, "checkout", "-q", branch)
    commit(phase.repo, {FIX: "1\n"})
    git(phase.repo, "merge", "-q", "--no-ff", "-m", "merge", "side")
    end = git(phase.repo, "rev-parse", "HEAD").strip()
    _ok(phase.fix_check(phase.first))
    _check(phase, "checker-1", start, end)
    said = _refused(phase, lambda: phase.fix_check(phase.first, second), "merge commit")
    assert "did not name" not in said


# --- a file the fix removed, a lens it removed --------------------------------------------


@pytest.mark.parametrize("renamed", [False, True])
def test_a_reviewer_may_have_read_a_file_the_fix_removed(lens: Flow, renamed: bool) -> None:
    lens.review()
    start = lens.issue().product_head
    moved = {"src/auth/tok.py": "# src/auth/token.py\n"} if renamed else {}
    end = commit(lens.repo, {"src/auth/token.py": None, **moved})
    _ok(lens.fix_check(lens.first))
    _check(lens, "checker-1", start, end)
    _ok(lens.resolve(findings=_fixed(lens)))


def test_a_reviewer_may_have_read_a_file_an_earlier_fix_added(lens: Flow) -> None:
    from tests.unit.lens_review_support import review_lens_return

    start, end = _opened(lens)
    _check(lens, "checker-1", start, end)
    lens.session.dispatch("reviewer-2", "general-purpose")
    lens.session.answer("reviewer-2", review_lens_return("tests", (FIX,), "l-tests-r2 | in | y"))
    later = commit(lens.repo, {FIX: None, OTHER: "1\n"})
    _ok(lens.fix_check("l-tests-r2"))
    _check(lens, "checker-2", end, later)
    findings = _fixed(lens, ("l-tests-r2", "in", "fixed"))
    _ok(lens.resolve(findings=findings, reviewer="reviewer-2"))


def test_a_file_the_feature_never_changed_is_refused_as_before(lens: Flow) -> None:
    from tests.unit.lens_review_support import review_lens_return

    lens.session.dispatch("reviewer-1", "general-purpose")
    lens.session.answer("reviewer-1", review_lens_return("tests", ("seed.md",)))
    _refused(lens, lens.resolve, "seed.md, which the feature did not change")


@pytest.mark.parametrize("honest", [False, True])
def test_a_fix_that_empties_the_lens_set_loses_no_finding(
    tmp_path: Path, monkeypatch, honest: bool
) -> None:
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path

    from tests.unit.lens_review_support import review_lens_return
    from tests.unit.test_lenses_accumulate import AUTH_RULE

    flow = held("lens", tmp_path, monkeypatch, lenses=(), lens_config=AUTH_RULE)
    flow.first, new = "l-security-r1", "l-security-r2"
    token = "src/auth/token.py"
    flow.session.dispatch("reviewer-1", "general-purpose")
    row = f"{flow.first} | in | delete it"
    flow.session.answer("reviewer-1", review_lens_return("security", (token,), row))
    start, end = flow.issue().product_head, commit(flow.repo, {token: None})
    _ok(flow.fix_check(flow.first))
    state = "fixed" if honest else "open"
    line = f"{flow.first} | {state} | {token}"
    _check(flow, "checker-1", start, end, line, new=f"{new} | in | app.py still leaks it")
    entries = [
        {"kind": "finding", "id": fid, "title": fid, "review_scope": "in", "global": True}
        for fid in (flow.first, new)
    ]
    closed = [(flow.first, "fixed"), (new, "refuted")]
    fields = {
        "schema_version": RECORD_SCHEMA_VERSION, "run": flow.run, "step": flow.step,
        "ticket": flow.ticket()[0], "outcome": "done", "evidence": {},
        "journal": entries if honest else [],
        "resolves": [{"id": f, "state": s, "body": "x"} for f, s in closed] if honest else [],
    }  # fmt: skip
    path = record_path(flow.repo, flow.run, flow.step, None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(fields))

    def resolve():
        return flow.cli("run", "resolve", flow.run, *flow.where(), "--record", str(path),
                        "--no-advance")  # fmt: skip

    if honest:
        _ok(resolve())
    else:
        _refused(flow, resolve, flow.first, new, "not in the plan journal")


# --- a slip in a findings block -----------------------------------------------------------


@pytest.mark.parametrize("none", ["None", "NONE.", "`none`"])
def test_none_is_spelled_alike_in_both_blocks(phase: Flow, none: str) -> None:
    start, end = _opened(phase)
    _check(phase, "checker-1", start, end, new=none, unrelated=none)
    _ok(phase.resolve(findings=_fixed(phase)))


@pytest.mark.parametrize("way", ["back", "abandon"])
def test_a_slip_in_a_findings_block_names_two_ways_that_work(flow: Flow, way: str) -> None:
    start, end = _opened(flow)
    _check(flow, "checker-1", start, end, new="nothing to add")
    _check(flow, "checker-2", start, end)  # what the first one meant to say is not known
    said = _refused(
        flow,
        lambda: flow.resolve(findings=_fixed(flow)),
        "Send checker-1 back to give its whole answer again",
        "When it cannot be resumed, abandon and reissue",
    )
    assert "re-dispatch a reviewer" not in said
    if way == "back":
        flow.session.resume("checker-1", "every block again")
        _answer(flow, "checker-1", start, end)
        _ok(flow.resolve(findings=_fixed(flow)))
        return
    _next_second()
    _ok(flow.cli(*shlex.split(_named(said, "advance"))))
    flow.review("reviewer-9", "none")
    _ok(flow.resolve(reviewer="reviewer-9"))


def test_a_corrected_answer_counts_for_two_rounds_over_the_same_commits(phase: Flow) -> None:
    start, end = _opened(phase)
    late = _second(phase)
    phase.review("reviewer-2", f"{late} | in | the same defect")
    _check(phase, "checker-1", start, end, new="nothing to add")
    _ok(phase.fix_check(late))
    phase.session.resume("checker-1", "every block again, and the second one")
    _answer(phase, "checker-1", start, end)
    _ok(phase.resolve(findings=_fixed(phase, (late, "in", "fixed"))))


# --- a transcript or a session that is gone -----------------------------------------------


@pytest.mark.parametrize("gone", ["checker", "everything"])
def test_a_finding_is_required_when_its_checkers_transcript_is_gone(
    flow: Flow, monkeypatch, gone: str
) -> None:
    start, end = _opened(flow)
    new = _second(flow)
    _check(flow, "checker-1", start, end, new=f"{new} | in | leaks the token")
    later = commit(flow.repo, {FIX: "2\n"})
    _ok(flow.fix_check(flow.first))
    kept = flow.issue().answered_rounds[0][1].results
    assert kept["raised"] == f"{new}:in"
    flow.session.lose("checker-1")
    _check(flow, "checker-2", end, later)
    _refused(flow, lambda: flow.resolve(findings=_fixed(flow)), new, "checker-1")
    wrong = _fixed(flow, (new, "out", "out-of-scope"))
    _refused(flow, lambda: flow.resolve(findings=wrong), "review_scope out", "tagged it in")
    if gone == "checker":
        _ok(flow.resolve(findings=_fixed(flow, (new, "in", "refuted"))))
        return
    last = commit(flow.repo, {FIX: "3\n"})
    _ok(flow.fix_check(flow.first, new))  # a lost checker's finding is still one of the review
    _check(flow, "checker-3", later, last)
    _ok(flow.resolve(findings=_fixed(flow, (new, "in", "fixed"))))


def test_what_two_checkers_that_differ_raised_is_kept(phase: Flow) -> None:
    start, end = _opened(phase)
    new = _second(phase)
    _check(phase, "checker-1", start, end, new=f"{new} | in | leaks the token")
    _check(phase, "checker-2", start, end, f"{phase.first} | open | {FIX}")
    later = commit(phase.repo, {FIX: "2\n"})
    _ok(phase.fix_check(phase.first))
    phase.session.lose("checker-1")
    _check(phase, "checker-3", start, later)
    _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), new)


def test_the_kept_findings_are_owed_where_no_session_can_be_read(phase: Flow, monkeypatch) -> None:
    from fr.run import units
    from fr.run.evidence.review import check_returned_findings
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.verdict import RunRefusal

    start, end = _opened(phase)
    new = _second(phase)
    _check(phase, "checker-1", start, end, new=f"{new} | in | leaks the token")
    commit(phase.repo, {FIX: "2\n"})
    _ok(phase.fix_check(phase.first))
    state = load_run_state(phase.repo, phase.run)
    since = units.last_attempt(state, phase.key).dispatched
    monkeypatch.setattr("fr.run.observed.observed_session", lambda *a, **k: None)
    with pytest.raises(RunRefusal) as refused:
        check_returned_findings(
            phase.key, [], EvidenceTarget("plan", 1), since, "reviewer-1",
            state=state, warn=lambda _say: None,
        )  # fmt: skip
    assert new in str(refused.value)


def test_a_lost_omp_child_is_unreadable_and_not_empty(tmp_path: Path) -> None:
    import datetime as dt

    from fr.run.checkers import read_returned
    from fr.run.evidence.target import EvidenceTarget

    from tests.unit.test_agent_answers import OMP_STEM, lay_out_omp

    view = lay_out_omp(tmp_path)
    (tmp_path / OMP_STEM / "SpecReview1.jsonl").unlink()
    (child,) = view.children() or []
    assert child.dispatch.returned is None
    ever = dt.datetime(1970, 1, 1, tzinfo=dt.UTC)
    found = read_returned({"s": view}, None, "k", ever, (), EvidenceTarget("debug", None))
    assert found is not None and found.unread == ("SpecReview1",)


def test_the_first_reviewer_counts_after_the_session_changed(flow: Flow, monkeypatch) -> None:
    flow.review()
    start = flow.issue().product_head
    end = commit(flow.repo, {FIX: "1\n"})
    before = flow.move_to("second-session", monkeypatch)
    _ok(flow.fix_check(flow.first))
    _check(flow, "checker-1", start, end)
    said = _refused(flow, lambda: flow.resolve(reviewer="nobody-9"), "never dispatched that agent")
    assert "cannot read the reviewers" not in said
    _ok(flow.resolve(findings=_fixed(flow)))
    assert before.session != flow.session.session


def test_a_reviewer_of_a_session_that_is_gone_does_not_count(phase: Flow, monkeypatch) -> None:
    phase.review()
    before = phase.move_to("second-session", monkeypatch)
    before.stream.unlink()
    phase.session.dispatch("helper-1", "general-purpose")
    expected = ("never dispatched that agent", "fr cannot read the reviewers of session")
    _refused(phase, phase.resolve, *expected)
