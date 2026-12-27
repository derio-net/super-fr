"""A review that is abandoned and issued again loses no finding, and the review that follows can
always be closed (spec 2026-12-batch-review-convergence R3, R14 to R16, R18): what fr keeps of
a return it cannot read, which findings are earlier ones, how each is answered, and that every
way on a refusal names works when it is run next."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.unit.review_flows import KINDS, Flow, commit, git, held
from tests.unit.test_fix_check_answers import (
    FIX,
    _check,
    _fixed,
    _ok,
    _opened,
    _refused,
    _said,
    _second,
)
from tests.unit.test_review_limit import _next_second
from tests.unit.test_review_lineage import (
    _answers,
    _brief,
    _draft,
    _journal_file,
    _rule,
)

pytestmark = pytest.mark.own_artifacts

UNREAD = "fr.run.observed.observed_session"
TOKEN = "src/auth/token.py"


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


@pytest.fixture
def phase(tmp_path: Path, monkeypatch) -> Flow:
    return held("phase", tmp_path, monkeypatch)


def _nth(flow: Flow, n: int) -> str:
    return flow.first.replace("r1", f"r{n}")


def _reissue(flow: Flow, way: str = "claim"):
    """The held review abandoned one second after what was returned, and issued again."""
    _next_second()
    if way == "redispatch":
        out = flow.advance("--redispatch")
    else:
        flow.abandon()
        _next_second()
        out = flow.advance()
    assert out.exit_code == 0, out.output
    _next_second()
    return out


def _states(flow: Flow) -> dict[str, str]:
    from fr.journal.model import effective_finding_states

    return dict(effective_finding_states(flow.journal()))


def _commit_journal(flow: Flow) -> None:
    where = _journal_file(flow).parent
    git(where, "add", "-A")
    git(where, "commit", "-qm", "chore: the journal", "--no-verify", "--allow-empty")


def _evidence(flow: Flow) -> dict[str, str]:
    from fr.run import units
    from fr.run.model import load_run_state

    state = load_run_state(flow.repo, flow.run)
    return {k: v for r in state.steps.values() for k, v in units.evidence_of(r, flow.key).items()}


# --- which findings are earlier ones -----------------------------------------------------


@pytest.mark.parametrize("way", ["claim", "redispatch"])
@pytest.mark.parametrize("answer", ["prior", "link"])
def test_a_fix_check_after_the_reissue_asks_nothing_of_the_findings_kept(
    flow: Flow, way: str, answer: str
) -> None:
    first, second = flow.first, _second(flow)
    flow.review("reviewer-1", f"{first} | in | the token is logged")
    commit(flow.repo, {"src/z.py": "z = 1\n"})
    _reissue(flow, way)
    if answer == "prior":
        _answers(flow, [f"{second} | in | another defect"], f"{first} | fixed | gone in z.py")
    else:
        _answers(flow, [f"{second} | in | still logged (same as {first})"])
    start, end = flow.issue().product_head, commit(flow.repo, {FIX: "1\n"})
    _ok(flow.fix_check(second))
    _check(flow, "checker-1", start, end)
    how = {"fixed": (first,)} if answer == "prior" else {"same_as": {second: first}}
    _ok(flow.resolve(findings=((second, "in", "fixed"),), reviewer="reviewer-2", **how))
    assert set(_states(flow).values()) == {"fixed"}


def test_a_finding_kept_as_checked_is_not_asked_for_again(phase: Flow) -> None:
    start, end = _opened(phase)
    _check(phase, "checker-1", start, end)
    commit(phase.repo, {"src/other.py": "o = 1\n"})
    _reissue(phase, "redispatch")
    second = _second(phase)
    phase.review("reviewer-2", f"{second} | in | another")
    start, end = phase.issue().product_head, commit(phase.repo, {FIX: "2\n"})
    _ok(phase.fix_check(second))
    _check(phase, "checker-2", start, end)
    _ok(phase.resolve(findings=((second, "in", "fixed"),), reviewer="reviewer-2"))


def test_an_earlier_finding_is_known_when_the_session_that_returned_it_is_gone(
    flow: Flow, monkeypatch
) -> None:
    first, second = flow.first, _second(flow)
    flow.review()
    _draft(flow, (first, "open"))
    with monkeypatch.context() as blind:
        blind.setattr(UNREAD, lambda *a, **k: None)
        out = _reissue(flow, "redispatch")
        assert f"- {first} [open]" in _rule(flow, _brief(out))
    flow.move_to("second-session", monkeypatch)
    for path in Path.home().rglob("*review-flow-session*"):
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    _answers(flow, [f"{second} | in | still (same as {first})"])
    findings = ((second, "in", "refuted"),)
    _ok(flow.resolve(findings=findings, reviewer="reviewer-2", same_as={second: first}))


def test_a_review_issued_before_fr_recorded_the_journal_resolves(phase: Flow) -> None:
    """Run version 14 kept no count: what an earlier attempt returned is still an earlier
    finding, and what was journaled for it asks nothing more."""
    from fr.run import units
    from fr.run.model import load_run_state, save_run_state
    from fr.run.tickets import sealed

    phase.review()
    _reissue(phase)
    state = load_run_state(phase.repo, phase.run)
    attempt = units.last_attempt(state, phase.key)
    assert attempt is not None and attempt.ticket is not None
    older = attempt.ticket.model_copy(update={"journaled": None})
    save_run_state(phase.repo, sealed(state, phase.key, attempt, older))
    git(phase.repo, "commit", "-qam", "chore: older", "--no-verify", "--allow-empty")
    _answers(phase, [], f"{phase.first} | fixed | gone")
    _ok(phase.resolve(reviewer="reviewer-2", fixed=(phase.first,)))


# --- a harness fr cannot read ------------------------------------------------------------


@pytest.mark.parametrize("how", ["drafted", "journaled"])
def test_where_no_return_can_be_read_an_earlier_finding_is_closed_as_claimed(
    flow: Flow, monkeypatch, how: str
) -> None:
    monkeypatch.setattr(UNREAD, lambda *a, **k: None)
    first = flow.first
    if how == "drafted":
        _draft(flow, (first, "fixed"))
    elif flow.kind == "debug":
        pytest.skip("only its step's record writes the journal of a held debug review")
    else:
        where = ["--phase", "1"] if flow.kind == "phase" else ["--global"]
        _ok(flow.cli(
            "journal", "add", "--scope", "plan", "--slug", _journal_file(flow).stem, "--kind",
            "finding", "--id", first, "--state", "open", "--review-scope", "in", "--title",
            "logged", *where,
        ))  # fmt: skip
    commit(flow.repo, {FIX: "1\n"})
    out = _reissue(flow)
    assert f"- {first} [open]" in _rule(flow, _brief(out))
    _refused(flow, lambda: flow.resolve(reviewer="reviewer-2"), "still open")
    _refused(flow, lambda: flow.fix_check(first), "no fix check is accepted")
    _ok(flow.resolve(reviewer="reviewer-2", fixed=(first,)))
    assert _states(flow)[first] == "fixed"
    assert "reviewer-return" in _evidence(flow)["unobserved"]


# --- what fr keeps of a return that is not whole --------------------------------------------


# --- a link counts only as the reviewer returned it -------------------------------------------


@pytest.mark.parametrize(
    "form",
    ["(same as {a}).", "(same as `{a}`)", "(Same as {a})", "`(SAME AS {a})`.", "( same as {a} ) "],
)
def test_a_link_is_read_as_a_reviewer_spells_it(phase: Flow, form: str) -> None:
    first, second = phase.first, _second(phase)
    phase.review()
    _reissue(phase)
    _answers(phase, [f"{second} | in | still logged {form.format(a=first)}"])
    findings = ((second, "in", "refuted"),)
    _ok(phase.resolve(findings=findings, reviewer="reviewer-2", same_as={second: first}))


@pytest.mark.parametrize("line", ["`{a}` | Fixed | gone", "{a} | `fixed` | gone"])
def test_a_prior_finding_is_read_as_a_reviewer_spells_it(phase: Flow, line: str) -> None:
    phase.review()
    _reissue(phase)
    _answers(phase, [], line.format(a=phase.first))
    _ok(phase.resolve(reviewer="reviewer-2", fixed=(phase.first,)))


# --- a broken block of a checker -----------------------------------------------------------


# --- the state of an earlier finding, and a lens that left ------------------------------------


@pytest.mark.parametrize("state", ["refuted", "out-of-scope"])
def test_a_reviewer_may_call_a_closed_earlier_finding_fixed(flow: Flow, state: str) -> None:
    tag = "out" if state == "out-of-scope" else "in"
    flow.review("reviewer-1", f"{flow.first} | {tag} | x")
    _next_second()
    flow.abandon()
    scope = "debug" if flow.kind == "debug" else "plan"
    _ok(flow.cli(
        "journal", "resolve", "--scope", scope, "--slug", _journal_file(flow).stem, "--id",
        flow.first, "--state", state, "--note", "not ours",
    ))  # fmt: skip
    _commit_journal(flow)
    _next_second()
    _ok(flow.advance())
    _answers(flow, [], f"{flow.first} | fixed | gone")
    out = flow.resolve(reviewer="reviewer-2")
    assert "record it fixed" not in _said(out)
    _ok(out)
    assert _states(flow)[flow.first] == state


def test_a_reviewer_that_answers_an_earlier_finding_twice_is_refused(phase: Flow) -> None:
    first, second = phase.first, _second(phase)
    phase.review()
    _reissue(phase)
    _answers(phase, [f"{second} | in | still (same as {first})"], f"{first} | fixed | gone")
    findings = ((second, "in", "open"),)
    resolve = phase.resolve
    _refused(
        phase,
        lambda: resolve(findings=findings, reviewer="reviewer-2", same_as={second: first}),
        "both fixed and come back",
    )


# --- an upgrade while a review is held ---------------------------------------------------------


@pytest.mark.parametrize("fix", [False, True])
@pytest.mark.parametrize("where", ["phase", "debug", "debug-quiet"])
def test_a_review_held_over_an_older_journal_resolves_after_the_hop(
    tmp_path: Path, monkeypatch, where: str, fix: bool
) -> None:
    from fr.run.ticket_inputs import content_digest

    kind = "phase" if where == "phase" else "debug"
    flow = held(kind, tmp_path, monkeypatch, quiet=where.endswith("quiet"))
    flow.abandon()
    journal = _journal_file(flow)
    text = journal.read_text()
    assert "journal-schema=7" in text
    journal.write_text(text.replace("journal-schema=7", "journal-schema=6"))
    _commit_journal(flow)
    _next_second()
    _ok(flow.advance())
    pinned = {v for k, v in flow.issue().inputs.items() if k != "followup"}
    assert content_digest(journal.read_bytes()) in pinned  # as the older fr pinned it
    flow.review("reviewer-1", *([] if fix else ["none"]))
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    if fix:
        commit(flow.repo, {FIX: "1\n"})
        _ok(flow.fix_check(flow.first))
        start = flow.issue().product_head
        end = flow.issue().pending_round.results["to"]  # after the migration's own commit
        _check(flow, "checker-1", start, end)
        _ok(flow.resolve(findings=_fixed(flow)))
    else:
        _ok(flow.resolve())
    assert "journal-schema=7" in journal.read_text()
