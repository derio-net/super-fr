"""What fr cannot read of a held review is said, never taken for nothing (spec
2026-12-batch-review-convergence R7, R9, R14, R15): a session that is gone while another is
readable, a draft step record or a journal that does not parse, a lens whose text cannot be
read, and a quoted line with brackets in it."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.unit.review_flows import KINDS, Flow, commit, held
from tests.unit.test_fix_check_answers import FIX, _check, _ok, _opened, _refused, _said, _second
from tests.unit.test_review_lineage import _draft, _journal_file
from tests.unit.test_review_reissue import UNREAD

pytestmark = pytest.mark.own_artifacts

CONFIG = ".fr/lenses.yaml"
WAYS = ("claim", "redispatch")


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


@pytest.fixture
def phase(tmp_path: Path, monkeypatch) -> Flow:
    return held("phase", tmp_path, monkeypatch)


@pytest.fixture
def lens(tmp_path: Path, monkeypatch) -> Flow:
    return held("lens", tmp_path, monkeypatch)


def _abandoned(flow: Flow, way: str):
    if way == "redispatch":
        return flow.advance("--redispatch")
    token, revision = flow.ticket()
    return flow.cli(
        "run", "claim", flow.run, *flow.where(), "--abandoned", "--ticket", token,
        "--revision", revision,
    )  # fmt: skip


def _states(flow: Flow) -> dict[str, str]:
    return {e.id: e.state for e in flow.journal() if e.kind == "finding"}


def _session_gone(flow: Flow, monkeypatch) -> str:
    """The run goes on in another session, which dispatched a helper; the first one is gone."""
    before = flow.move_to("second-session", monkeypatch)
    flow.session.dispatch("helper-1", "general-purpose")
    flow.session.answer("helper-1", "Looked something up.")
    before.stream.unlink()
    return f"the reviewers of session {before.session}"


# --- a session that is gone ---------------------------------------------------------------


@pytest.mark.parametrize("way", WAYS)
def test_a_finding_of_a_lost_session_is_kept_from_the_draft(
    flow: Flow, monkeypatch, way: str
) -> None:
    flow.review()
    _draft(flow, (flow.first, "fixed"))
    lost = _session_gone(flow, monkeypatch)
    said = _ok(_abandoned(flow, way))
    assert f"fr cannot read what {lost} returned" in said
    assert _states(flow) == {flow.first: "open"}


def test_a_fix_check_says_that_a_session_is_lost(flow: Flow, monkeypatch) -> None:
    flow.review()
    commit(flow.repo, {FIX: "1\n"})
    lost = _session_gone(flow, monkeypatch)
    _refused(flow, lambda: flow.fix_check(flow.first), f"What {lost} returned cannot be read")


def test_the_question_at_the_limit_says_that_a_session_is_lost(phase: Flow, monkeypatch) -> None:
    monkeypatch.setattr("fr.run.fix_check.MAX_ROUNDS", 1)
    _opened(phase)
    lost = _session_gone(phase, monkeypatch)
    commit(phase.repo, {FIX: "2\n"})
    said = _refused(
        phase, lambda: phase.advance("--redispatch"),
        f"fr cannot read what {lost} returned: more may be open",
    )  # fmt: skip
    assert "nothing is open" not in said


# --- a draft step record, a journal ---------------------------------------------------------


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("slip", ["reason: the token: is logged", "journal: 5", "- a list"])
def test_a_draft_that_cannot_be_read_refuses_the_abandon(
    flow: Flow, monkeypatch, way: str, slip: str
) -> None:
    from fr.record.model import record_path

    flow.review()
    _draft(flow, (flow.first, "open"))
    draft = record_path(flow.repo, flow.run, flow.step, flow.item)
    whole = draft.read_text()
    draft.write_text(slip + "\n" if slip.startswith("-") else f"{whole}{slip}\n")
    monkeypatch.setattr(UNREAD, lambda *a, **k: None)
    before = flow.journal()
    _refused(flow, lambda: _abandoned(flow, way), draft.name, "draft step record")
    assert flow.journal() == before
    draft.write_text(whole)
    _ok(_abandoned(flow, way))
    assert _states(flow) == {flow.first: "open"}


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("found", [True, False])
def test_a_journal_that_cannot_be_read_refuses_the_abandon(
    flow: Flow, way: str, found: bool
) -> None:
    if found:
        flow.review()
    journal = _journal_file(flow)
    journal.parent.mkdir(parents=True, exist_ok=True)
    whole = journal.read_text() if journal.is_file() else ""
    damaged = f"{whole}\n<!-- fr:journal kind=finding scope=plan id=x1 state=open -->\nx\n"
    journal.write_text(damaged)
    _refused(flow, lambda: _abandoned(flow, way), journal.name, "created")
    assert journal.read_text() == damaged


# --- a lens whose text cannot be read --------------------------------------------------------


def test_a_round_does_not_open_without_the_text_of_its_lens(lens: Flow) -> None:
    lens.review()
    commit(lens.repo, {FIX: "1\n", CONFIG: "lenses: [\n"})
    _refused(lens, lambda: lens.fix_check(lens.first), "lens set cannot be computed", "lenses.yaml")
    commit(lens.repo, {CONFIG: None})
    assert "Lens tests:" in _ok(lens.fix_check(lens.first))


def test_a_round_does_not_open_for_a_lens_the_repo_has_no_more(tmp_path: Path, monkeypatch) -> None:
    from tests.unit.lens_review_support import review_lens_return

    own = "lenses:\n  mine:\n    title: Mine\n    brief: look here\n"
    flow = held("lens", tmp_path, monkeypatch, lenses=("mine",), lens_config=own)
    flow.first = "l-mine-r1"
    flow.session.dispatch("reviewer-1", "general-purpose")
    answer = review_lens_return("mine", ("src/app.py",), f"{flow.first} | in | x")
    flow.session.answer("reviewer-1", answer)
    commit(flow.repo, {FIX: "1\n", CONFIG: "lenses: {}\n"})
    _refused(flow, lambda: flow.fix_check(flow.first), "no text of lens mine")
    commit(flow.repo, {CONFIG: own})
    assert "look here" in _ok(flow.fix_check(flow.first))


# --- a quoted line ----------------------------------------------------------------------------


@pytest.mark.parametrize("line", ["reads [/etc/passwd]", "reads arr[i] twice"])
def test_a_refusal_quotes_a_checkers_line_as_it_is(phase: Flow, line: str) -> None:
    phase.review()
    add = ("journal", "add", "--scope", "plan", "--slug", _journal_file(phase).stem)
    second = _second(phase)
    for args in (
        ("--kind", "review", "--id", "rev", "--title", "review"),
        ("--kind", "finding", "--id", phase.first, "--title", "x", "--state", "fixed",
         "--review-scope", "in"),
        ("--kind", "finding", "--id", second, "--title", "y", "--state", "fixed",
         "--review-scope", "in"),
    ):  # fmt: skip
        _ok(phase.cli(*add, "--phase", "1", *args))
    start, end = phase.issue().product_head, commit(phase.repo, {FIX: "1\n"})
    _ok(phase.fix_check(phase.first))
    _check(phase, "checker-1", start, end, new=line)
    out = phase.cli(
        "run", "resolve", phase.run, *phase.where(), "--ticket", phase.ticket()[0],
        "--state", "done", "--evidence", "review=rev", "--evidence", "reviewer=reviewer-1",
    )  # fmt: skip
    assert out.exit_code == 2, (out.output, out.exception)
    assert line in _said(out)
