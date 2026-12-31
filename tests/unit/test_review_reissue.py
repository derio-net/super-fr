"""A review that is abandoned and issued again loses no finding, and the review that follows can
always be closed (spec 2026-12-batch-review-convergence R3, R14 to R16, R18): what fr keeps of
a return it cannot read, which findings are earlier ones, how each is answered, and that every
way on a refusal names works when it is run next."""

from __future__ import annotations

import re
import shlex
import shutil
from pathlib import Path

import pytest
import yaml

from tests.unit.review_flows import KINDS, Flow, commit, git, held
from tests.unit.test_fix_check_answers import (
    FIX,
    _answer,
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
    _third,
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


def _closed_between(flow: Flow, fid: str, state: str):
    """The held review abandoned, its finding `fid` recorded `state` by the driver before the
    review is issued again."""
    _next_second()
    flow.abandon()
    _close(flow, fid, state)
    _next_second()
    out = flow.advance()
    assert out.exit_code == 0, out.output
    _next_second()
    return out


def _close(flow: Flow, fid: str, state: str) -> None:
    scope = "debug" if flow.kind == "debug" else "plan"
    _ok(flow.cli(
        "journal", "resolve", "--scope", scope, "--slug", _journal_file(flow).stem, "--id", fid,
        "--state", state, "--note", "as the driver says",
    ))  # fmt: skip
    _commit_journal(flow)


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


@pytest.mark.parametrize("way", ["claim", "redispatch"])
def test_a_findings_block_fr_cannot_parse_is_kept_whole(flow: Flow, way: str) -> None:
    first, second, third = flow.first, _second(flow), _third(flow)
    line = f"{first} | in-scope | the token is logged"
    flow.review("reviewer-1", line)
    _draft(flow, (second, "fixed"))
    if way == "claim":
        _next_second()
        token, revision = flow.ticket()
        out = flow.cli(
            "run", "claim", flow.run, *flow.where(), "--abandoned", "--ticket", token,
            "--revision", revision,
        )  # fmt: skip
        said = _ok(out)
        _next_second()
        out = flow.advance()
    else:
        out = _reissue(flow, way)
        said = _said(out)
    assert "could not read" in said and third in said and second in said
    kept = {e.id: e for e in flow.journal() if e.kind == "finding"}
    assert {fid: e.state for fid, e in kept.items()} == {second: "open", third: "open"}
    assert line in kept[third].body and "the token is logged" in kept[third].title
    assert f"- {third} [open]" in _rule(flow, _brief(out))
    _next_second()
    flow.review("reviewer-2", "none")
    _refused(flow, lambda: flow.resolve(reviewer="reviewer-2"), third, "no reviewer answered it")
    _refused(flow, lambda: flow.fix_check(third), "its reviewer answers it", "prior-findings")


def test_the_question_at_the_limit_lists_a_block_fr_cannot_parse(phase: Flow, monkeypatch) -> None:
    """Nothing is said to be kept by a command that was refused."""
    monkeypatch.setattr("fr.run.fix_check.MAX_ROUNDS", 1)
    phase.review()
    phase.checked(1)
    _next_second()
    phase.review("reviewer-2", "the retry is lost")
    commit(phase.repo, {FIX: "2\n"})
    before = _journal_file(phase).read_bytes()
    second = _second(phase)
    said = _refused(phase, lambda: phase.advance("--redispatch"), f"- {second}: ", "retry is lost")
    assert "is kept as" not in said and _journal_file(phase).read_bytes() == before


def test_a_block_of_a_review_of_something_else_is_no_finding(phase: Flow) -> None:
    phase.review("spec-reviewer", "s1 | in | the spec says otherwise")
    phase.abandon()
    assert [e for e in phase.journal() if e.kind == "finding"] == []


def test_two_findings_under_one_id_are_both_kept(phase: Flow) -> None:
    phase.review("reviewer-1", "p1-r1 | in | the token is logged")
    phase.review("reviewer-2", "p1-r1 | in | the cache never expires")
    said = _said(_reissue(phase))
    kept = {e.id: e.title for e in phase.journal() if e.kind == "finding"}
    assert kept == {"p1-r1": "the token is logged", "p1-r2": "the cache never expires"}
    assert "p1-r1" in said


def test_a_finding_under_an_earlier_findings_id_is_kept_under_a_free_one(flow: Flow) -> None:
    first, second = flow.first, _second(flow)
    flow.review("reviewer-1", f"{first} | in | the token is logged")
    _reissue(flow)
    flow.review("reviewer-2", f"{first} | in | the cache never expires")
    _reissue(flow)
    kept = {e.id: e.title for e in flow.journal() if e.kind == "finding"}
    assert kept == {first: "the token is logged", second: "the cache never expires"}


@pytest.mark.parametrize("closed", ["refuted", "out-of-scope", "fixed", "checked"])
def test_a_closed_finding_returned_again_in_the_same_words_is_kept_open(
    flow: Flow, closed: str
) -> None:
    from fr.journal.model import superseded

    first, second = flow.first, _second(flow)
    again = f"{first} | in | the token is logged"
    if closed == "checked":
        flow.review("reviewer-1", again)
        end = commit(flow.repo, {FIX: "1\n"})
        _ok(flow.fix_check(first))
        _check(flow, "checker-1", flow.issue().product_head, end)
        _reissue(flow)
    else:
        flow.review("reviewer-1", again)
        _closed_between(flow, first, closed)
    flow.review("reviewer-2", again)
    _refused(flow, lambda: flow.resolve(reviewer="reviewer-2"), f"(same as {first})")
    out = _reissue(flow)
    assert superseded(flow.journal()) == {first: second}
    assert _states(flow) == {first: "open", second: "open"}
    assert f"- {second} [open] the token is logged" in _rule(flow, _brief(out))
    flow.review("reviewer-3", "none")
    _refused(flow, lambda: flow.resolve(reviewer="reviewer-3"), second, "no reviewer answered it")


@pytest.mark.parametrize("closed", ["refuted", "fixed"])
def test_an_open_finding_said_once_more_stays_as_it_is_closed_after_the_abandon(
    flow: Flow, closed: str
) -> None:
    """The next issue reads the abandoned review's returns again."""
    first = flow.first
    flow.review("reviewer-1", f"{first} | in | the token is logged")
    _reissue(flow)
    flow.review("reviewer-2", f"{first} | in | the token is logged")
    _closed_between(flow, first, closed)
    assert _states(flow) == {first: closed}


@pytest.mark.parametrize("way", ["claim", "redispatch"])
def test_a_returned_link_is_kept_with_its_finding(flow: Flow, way: str) -> None:
    from fr.journal.model import open_finding_ids, superseded

    first, second, third = flow.first, _second(flow), _third(flow)
    flow.review("reviewer-1", f"{first} | in | the token is logged")
    _reissue(flow, way)
    flow.review("reviewer-2", f"{second} | in | still logged (same as {first})")
    out = _reissue(flow, way)
    assert superseded(flow.journal()) == {first: second}
    assert open_finding_ids(flow.journal()) == [second]
    rule = _rule(flow, _brief(out))
    assert f"- {second} [open]" in rule and f"- {first} [" not in rule
    _answers(flow, [], "")
    flow.review("reviewer-3", f"{third} | in | still (same as {second})")
    findings = ((third, "in", "refuted"),)
    _ok(flow.resolve(findings=findings, reviewer="reviewer-3", same_as={third: second}))


# --- a link counts only as the reviewer returned it -------------------------------------------


def _elsewhere(tmp_path: Path, monkeypatch, step: str, item: dict, outcome: str = "done"):
    """A phase run with `p1-r9` open, and `step`'s record that journals `item`."""
    from fr.journal.model import append_journal_entry
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path

    from tests.unit.test_review_lineage import _entry

    if step == "code":
        from tests.unit import review_flows

        real = review_flows._phase

        class _AtCode(Exception):  # noqa: N818
            pass

        made: list[Flow] = []

        def at_code(path: Path, implementer=None) -> Flow:
            from tests.unit.test_run_cli import _repo, _started_grouped_with_plan, _write_shape

            repo = _repo(path)
            shipped = path / "shipped"
            _write_shape(shipped, "grouped", review_flows.PHASE_SHAPE)
            _started_grouped_with_plan(repo, shipped)
            made.append(
                Flow("phase", repo, shipped, review_flows._cli(repo, shipped), "code", "phase/1",
                     "p1-r1")
            )  # fmt: skip
            return made[0]

        monkeypatch.setattr(review_flows, "_phase", at_code)
        flow = held("phase", tmp_path, monkeypatch)
        monkeypatch.setattr(review_flows, "_phase", real)
    else:
        flow = held("phase", tmp_path, monkeypatch)
        flow.abandon()
    journal = _journal_file(flow)
    journal.parent.mkdir(parents=True, exist_ok=True)
    append_journal_entry(journal, journal.stem, _entry("p1-r9"))
    commit(flow.repo, {"src/app.py": "app = 2\n"}, "phase 1")
    _commit_journal(flow)
    _next_second()
    _ok(flow.advance())
    fields = {
        "schema_version": RECORD_SCHEMA_VERSION, "run": "r1", "step": step, "item": "phase/1",
        "outcome": outcome, "ticket": flow.ticket()[0], "journal": [item],
    }  # fmt: skip
    record = record_path(flow.repo, "r1", step, "phase/1")
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(yaml.safe_dump(fields))
    before = journal.read_bytes()
    _refused(
        flow,
        lambda: flow.cli(
            "run", "resolve", "r1", "--step", step, "--item", "phase/1", "--record", str(record)
        ),
        "same as p1-r9",
    )
    assert journal.read_bytes() == before


def test_a_link_in_another_steps_record_is_refused(tmp_path: Path, monkeypatch) -> None:
    item = {"kind": "finding", "id": "note-1", "title": "handled", "state": "fixed", "phase": 1}
    _elsewhere(tmp_path, monkeypatch, "code", {**item, "same_as": "p1-r9"})


@pytest.mark.parametrize("fid", ["note-1", "p1-r10"])
def test_a_link_no_reviewer_returned_is_refused_in_a_failed_review_too(
    tmp_path: Path, monkeypatch, fid: str
) -> None:
    item = {"kind": "finding", "id": fid, "title": "handled", "state": "fixed", "phase": 1}
    _elsewhere(tmp_path, monkeypatch, "review-phase", {**item, "same_as": "p1-r9"}, "failed")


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


@pytest.mark.parametrize(
    "broken",
    [
        "the token is still logged",
        "{c} | in-scope | one\nand another",
        "{c} | in | one\n{c} | in | two",
    ],
)
def test_a_broken_block_stands_unless_every_finding_of_it_is_repeated(
    phase: Flow, broken: str, monkeypatch
) -> None:
    """In a round over the same commits, which fr opened before it refused that."""
    start, end = _opened(phase)
    late, third = _second(phase), _third(phase)
    phase.review("reviewer-2", f"{late} | in | the same defect")
    _check(phase, "checker-1", start, end, new=broken.format(c=third))
    with monkeypatch.context() as older:
        older.setattr("fr.run.fix_check.uncorrected", lambda *a, **k: [])
        _ok(phase.fix_check(late))
    phase.session.resume("checker-1", "round 2")
    again = f"{third} | in | one" if "{c}" in broken else "none"
    _answer(phase, "checker-1", start, end, new=again)
    findings = _fixed(phase, (late, "in", "fixed"))
    if "{c}" in broken:
        findings = (*findings, (third, "in", "refuted"))
    said = _refused(phase, lambda: phase.resolve(findings=findings), "checker-1")
    # Where a line gave no id nothing it says now can be held against the block.
    twice = broken.count("{c}") == 2
    assert ("Send checker-1 back" in said) is twice and "fr run advance r1 --redispatch" in said
    if twice:
        fourth = _nth(phase, 4)
        phase.session.resume("checker-1", "number them apart")
        _answer(phase, "checker-1", start, end, new=f"{third} | in | one\n{fourth} | in | two")
        _ok(phase.resolve(findings=(*findings, (fourth, "in", "refuted"))))
        return
    _next_second()
    _ok(phase.advance("--redispatch"))
    lines = broken.format(c=third).splitlines()
    kept = [e for e in phase.journal() if all(line in e.body for line in lines)]
    assert len(kept) == 1 and kept[0].state == "open"


# --- the state of an earlier finding, and a lens that left ------------------------------------


@pytest.mark.parametrize("state", ["refuted", "out-of-scope"])
def test_a_reviewer_may_call_a_closed_earlier_finding_fixed(flow: Flow, state: str) -> None:
    tag = "out" if state == "out-of-scope" else "in"
    flow.review("reviewer-1", f"{flow.first} | {tag} | x")
    _closed_between(flow, flow.first, state)
    _answers(flow, [], f"{flow.first} | fixed | gone")
    out = flow.resolve(reviewer="reviewer-2")
    assert "record it fixed" not in _said(out)
    _ok(out)
    assert _states(flow)[flow.first] == state


@pytest.mark.parametrize("answer", ["prior", "link"])
def test_an_earlier_finding_the_driver_recorded_fixed_is_confirmed(flow: Flow, answer: str) -> None:
    first, second = flow.first, _second(flow)
    flow.review("reviewer-1", f"{first} | in | the token is logged")
    rule = _rule(flow, _brief(_closed_between(flow, first, "fixed")))
    assert f"- {first} [claimed fixed, to be confirmed]" in rule
    flow.review("reviewer-2", "none")
    _refused(
        flow, lambda: flow.resolve(reviewer="reviewer-2"), f"{first} is recorded fixed",
        f"`{first} | fixed | <evidence>`", f"(same as {first})",
    )  # fmt: skip
    # Another review of the same code asks again.
    assert "to be confirmed" in _rule(flow, _brief(_reissue(flow)))
    flow.session.dispatch("reviewer-3", "general-purpose")
    if answer == "prior":
        block = f"```prior-findings\n{first} | fixed | gone in fix.py\n```\n"
        flow.session.answer("reviewer-3", flow.reviewer_return() + block)
        _ok(flow.resolve(reviewer="reviewer-3"))
        return
    again = flow.reviewer_return(f"{second} | in | still logged (same as {first})")
    flow.session.answer("reviewer-3", again)
    linked = {second: first}
    findings = ((second, "in", "open"),)
    _refused(
        flow, lambda: flow.resolve(findings=findings, reviewer="reviewer-3", same_as=linked),
        "still open",
    )  # fmt: skip


def test_a_finding_an_abandoned_reviews_reviewer_called_fixed_is_not_asked_again(
    flow: Flow,
) -> None:
    first = flow.first
    flow.review("reviewer-1", f"{first} | in | the token is logged")
    _reissue(flow)
    _answers(flow, [], f"{first} | fixed | gone")
    assert f"- {first} [fixed]" in _rule(flow, _brief(_closed_between(flow, first, "fixed")))
    flow.review("reviewer-3", "none")
    _ok(flow.resolve(reviewer="reviewer-3"))


def test_a_claimed_fix_that_was_refuted_since_needs_no_answer(flow: Flow) -> None:
    first = flow.first
    flow.review("reviewer-1", f"{first} | in | the token is logged")
    _next_second()
    flow.abandon()
    _close(flow, first, "fixed")
    assert f"- {first} [refuted]" in _rule(flow, _brief(_claimed_then(flow, first, "refuted")))
    flow.review("reviewer-2", "none")
    _ok(flow.resolve(reviewer="reviewer-2"))


def _claimed_then(flow: Flow, fid: str, state: str):
    _close(flow, fid, state)
    _next_second()
    out = flow.advance()
    assert out.exit_code == 0, out.output
    _next_second()
    return out


def test_a_claimed_fix_is_taken_where_no_return_can_be_read(flow: Flow, monkeypatch) -> None:
    monkeypatch.setattr(UNREAD, lambda *a, **k: None)
    _draft(flow, (flow.first, "open"))
    rule = _rule(flow, _brief(_closed_between(flow, flow.first, "fixed")))
    assert "to be confirmed" in rule
    _ok(flow.resolve(reviewer="reviewer-2"))
    assert _states(flow)[flow.first] == "fixed"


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


def _with_security(tmp_path: Path, monkeypatch, lenses: tuple[str, ...]) -> Flow:
    """A lens review in which security raised `l-security-r1`, reissued after a fix removed the
    file that brought the lens in."""
    from tests.unit.lens_review_support import review_lens_return
    from tests.unit.test_lenses_accumulate import AUTH_RULE

    flow = held("lens", tmp_path, monkeypatch, lenses=lenses, lens_config=AUTH_RULE)
    flow.session.dispatch("rs", "general-purpose")
    row = "l-security-r1 | in | delete it"
    flow.session.answer("rs", review_lens_return("security", (TOKEN,), row))
    commit(flow.repo, {TOKEN: None})
    return flow


def test_a_finding_whose_lens_left_goes_to_one_remaining_lens(tmp_path: Path, monkeypatch) -> None:
    from tests.unit.lens_review_support import review_lens_return

    flow = _with_security(tmp_path, monkeypatch, ("tests", "errors"))
    brief = _brief(_reissue(flow))
    rules = {s["lens"]: s["return_rule"] for s in brief["lens_review"]["set"]}
    assert len(rules) == 2
    told = [lens for lens, rule in rules.items() if "- l-security-r1 [open]" in rule]
    assert len(told) == 1
    prior = "```prior-findings\nl-security-r1 | fixed | deleted\n```\n"
    for lens in rules:
        flow.session.dispatch(f"r-{lens}", "general-purpose")
        said = review_lens_return(lens, ("src/app.py",))
        flow.session.answer(f"r-{lens}", said + (prior if lens in told else ""))
    named = ",".join(f"{lens}=r-{lens}" for lens in rules).removeprefix("tests=")
    if not named.startswith("r-"):  # `Flow.resolve` names the tests lens itself
        named = "r-tests," + ",".join(f"{x}=r-{x}" for x in rules if x != "tests")
    _ok(flow.resolve(reviewer=named, fixed=("l-security-r1",)))


def _empty_record(flow: Flow, state: str | None) -> Path:
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path

    resolves = [{"id": "l-security-r1", "state": state, "body": "x"}] if state else []
    path = record_path(flow.repo, flow.run, flow.step, None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({
        "schema_version": RECORD_SCHEMA_VERSION, "run": flow.run, "step": flow.step,
        "ticket": flow.ticket()[0], "outcome": "done", "evidence": {}, "journal": [],
        "resolves": resolves,
    }))  # fmt: skip
    return path


@pytest.mark.parametrize("state", [None, "fixed", "fixed before"])
def test_with_no_lens_left_the_refusal_names_a_way_that_works(
    tmp_path: Path, monkeypatch, state: str | None
) -> None:
    from tests.unit.lens_review_support import review_lens_return

    flow = _with_security(tmp_path, monkeypatch, ())
    if before := state == "fixed before":  # by the driver, between the abandon and the issue
        _closed_between(flow, "l-security-r1", "fixed")
    else:
        _reissue(flow)

    def resolve():
        record = _empty_record(flow, None if before else state)
        return flow.cli(
            "run", "resolve", flow.run, *flow.where(), "--record", str(record), "--no-advance"
        )

    said = _refused(flow, resolve, "l-security-r1", "no lens is left")
    commands = re.findall(r"`fr ([^`]+)`", said)
    ways = [c for c in commands if c.startswith(("journal add", "run advance"))]
    assert len(ways) == 2, said
    _ok(flow.cli(*shlex.split(ways[0])))
    _next_second()
    out = flow.cli(*shlex.split(ways[1]))
    _ok(out)
    (entry,) = _brief(out)["lens_review"]["set"]
    shown = "claimed fixed, to be confirmed" if before else "open"
    assert entry["lens"] == "security" and f"- l-security-r1 [{shown}]" in entry["return_rule"]
    _next_second()
    flow.session.dispatch("rs-2", "general-purpose")
    prior = "```prior-findings\nl-security-r1 | fixed | deleted\n```\n"
    flow.session.answer("rs-2", review_lens_return("security", ("src/app.py",)) + prior)
    from fr.record.model import record_path

    record = record_path(flow.repo, flow.run, flow.step, None)
    fields = yaml.safe_load(_empty_record(flow, "fixed").read_text())
    fields["journal"] = [
        {"kind": "review", "id": "rev", "title": "review", "body": "x", "global": True}
    ]
    fields["evidence"] = {"review": "rev", "reviewer": "security=rs-2"}
    record.write_text(yaml.safe_dump(fields))
    _ok(
        flow.cli("run", "resolve", flow.run, *flow.where(), "--record", str(record), "--no-advance")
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
    assert "journal-schema=8" in text
    journal.write_text(text.replace("journal-schema=8", "journal-schema=6"))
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
    assert "journal-schema=8" in journal.read_text()
