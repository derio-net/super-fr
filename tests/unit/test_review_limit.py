"""The limit of a review's rounds and the operator's answer at it (spec
2026-12-batch-review-convergence R6 to R8), and what follows a marking. The limit is lowered
to one round where its number is not what is tested: a round is slow to walk."""

from __future__ import annotations

import datetime as _dt
import time
from pathlib import Path

import pytest
from fr.journal.model import effective_finding_states, known_open_defects, leftover_ids
from fr.run import units
from fr.run.fix_check import rounds_used
from fr.run.model import load_run_state

from tests.unit.review_flows import KINDS, Flow, commit, git, held, request_of, sessions
from tests.unit.test_solo_debug import _PLAIN_DELIVER

pytestmark = pytest.mark.own_artifacts

MARK, MORE = "Mark follow-ups", "One more round"


@pytest.fixture
def one_round(monkeypatch) -> None:
    monkeypatch.setattr("fr.run.fix_check.MAX_ROUNDS", 1)


def _held(kind, tmp_path: Path, monkeypatch) -> Flow:
    return held(kind, tmp_path, monkeypatch, debug_shape=_PLAIN_DELIVER)


def _said(out) -> str:
    return " ".join(str(out.output).split())


def _refused(flow: Flow, run, *expected: str) -> str:
    """`run()` is refused, names each of `expected`, and leaves cursor and tree as they were."""
    cursor, tree = flow.cursor_bytes(), git(flow.repo, "status", "--porcelain")
    out = run()
    assert out.exit_code == 2, out.output
    for text in expected:
        assert text in _said(out), _said(out)
    assert flow.cursor_bytes() == cursor
    # The record under test is written before the command, by the driver.
    after = git(flow.repo, "status", "--porcelain")
    assert [x for x in after.splitlines() if "records" not in x] == [
        x for x in tree.splitlines() if "records" not in x
    ]
    return str(out.output)


def _next_second() -> None:
    """fr stamps an issue to the second: what was dispatched in the second a review is issued
    in counts as dispatched since."""
    time.sleep(1 - time.time() % 1)


def _open(flow: Flow):
    return flow.resolve(findings=((flow.first, "in", "open"),))


def _came_back(flow: Flow, reviewer: str) -> str:
    """A new reviewer returns the first finding again under the next free id, naming it, and
    the review resolves with it open: that id."""
    again = flow.first.replace("r1", "r2")
    flow.review(reviewer, f"{again} | in | x (same as {flow.first})")
    out = flow.resolve(
        findings=((again, "in", "open"),), reviewer=reviewer, same_as={again: flow.first}
    )
    assert out.exit_code == 0, out.output
    return again


def _advance(flow: Flow, *args: str):
    return flow.cli("run", "advance", flow.run, *args)


# --- the question ---------------------------------------------------------------------


def test_three_rounds_pass_and_a_fourth_asks_the_operator(tmp_path: Path, monkeypatch) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    for n in (1, 2, 3):
        end = flow.checked(n)
    fourth = commit(flow.repo, {"src/fix.py": "fix = 4\n"})
    said = _refused(flow, lambda: flow.fix_check(flow.first), flow.first, "took its 3 rounds")
    rid = request_of(said)
    lines = [line.strip() for line in said.splitlines()]
    assert f"{MARK} {rid}" in lines and f"{MORE} {rid}" in lines

    flow.answer(said, MARK)
    _refused(flow, lambda: flow.fix_check(flow.first), "the operator chose", end[:12])
    _refused(flow, lambda: _open(flow), "issued product code changed", "or undo it")
    git(flow.repo, "revert", "--no-edit", fourth)
    out = _open(flow)
    assert out.exit_code == 0, out.output
    assert known_open_defects(flow.journal()) == [flow.first]


@pytest.mark.parametrize("kind", KINDS)
def test_open_findings_after_the_last_round_are_marked_by_the_operators_answer(
    kind, tmp_path: Path, monkeypatch, one_round
) -> None:
    """R7, R8 and what follows: the review resolves, its own journal holds the decision and
    the records, journal-check and deliver pass without filing, the PR body names the
    finding, and close-out files one issue and defers it."""
    flow = _held(kind, tmp_path, monkeypatch)
    flow.review()
    new = flow.first.replace("r1", "r2")
    flow.checked(1, new=f"{new} | in | also wrong")
    findings = ((flow.first, "in", "open"), (new, "in", "open"))
    before = flow.journal()
    said = _refused(flow, lambda: flow.resolve(findings=findings), flow.first, new)
    assert flow.journal() == before
    rid = flow.answer(said, MARK)
    out = flow.resolve(findings=findings)
    assert out.exit_code == 0, out.output

    entries = flow.journal()
    (decision,) = [e for e in entries if e.id == rid]
    assert decision.kind == "decision" and decision.decided_by == "operator"
    records = [e for e in entries if e.resolves in (flow.first, new)]
    assert [(e.out_of_scope, e.answered_by) for e in records] == [(True, "operator")] * 2
    assert known_open_defects(entries) == [flow.first, new] and leftover_ids(entries) == []
    _what_follows(flow, monkeypatch, [flow.first, new])


def _what_follows(flow: Flow, monkeypatch, marked: list[str]) -> None:
    from fr.archive_followups import file_open_ends, open_ends, write_back
    from fr.record.pr_body import HEADING_KNOWN_DEFECTS, render_pr_body, unaccounted
    from fr.run import deliver
    from fr.run.closeout import archive_issue_args, closeout_brief

    from tests.unit.fakes import FakeGhClient
    from tests.unit.lens_review_support import PLAN

    scope, slug = {
        "phase": ("plan", "2026-05-09-fixture-minimal"),
        "lens": ("plan", PLAN),
        "debug": ("debug", "bug"),
    }[flow.kind]
    out = flow.cli("journal", "check", "--scope", scope, "--slug", slug)
    assert out.exit_code == 0, out.output
    if flow.kind == "debug":
        out = _advance(flow)
        assert out.exit_code == 0, out.output
        ticket = units.last_attempt(load_run_state(flow.repo, "r"), "step/deliver").ticket
        out = flow.cli(
            "run", "resolve", "r", "--step", "deliver", "--ticket", ticket.id, "--state", "done"
        )
        assert out.exit_code == 0, out.output
        _the_ops_gate_reads_the_checked_commit(flow)
    state = load_run_state(flow.repo, flow.run)
    qids = [f"{scope}/{slug}/{fid}" for fid in marked]
    assert archive_issue_args(flow.repo, state) == ["--issues", ",".join(qids)]
    if flow.kind == "debug":
        assert f"fr archive --branch b --issues {','.join(qids)}" in closeout_brief(
            flow.repo, state
        )
    assert [x for x in unaccounted(flow.repo, state, None) if x.kind == "finding"] == []
    deliver.deliver_run_leftovers_gate(flow.repo, state)
    deliver.deliver_leftovers_gate(flow.repo, state)
    if flow.kind != "debug":  # the plain debug shape declares no follow-up a body can render
        body = render_pr_body(flow.repo, state)
        section = body.split(f"{HEADING_KNOWN_DEFECTS}\n\n")[1].split("\n\n## ")
        assert all(f"`{fid}`" in section[0] for fid in marked)
        assert section[1].startswith("Findings") and body.count(f"`{marked[0]}`") == 1
    forge = FakeGhClient()
    filed = file_open_ends(flow.repo, open_ends(flow.repo, [(scope, slug)]), forge, "t/t")
    assert [name for name, _ in forge.calls].count("create_issue") == len(marked)
    for one in filed:
        write_back(one)
    states = effective_finding_states(flow.journal())
    assert {states[fid] for fid in marked} == {"deferred"}


def _the_ops_gate_reads_the_checked_commit(flow: Flow) -> None:
    from fr.commands.ops_gate_cmd import HostCheckout
    from fr.run.followup import reviewed_product

    from tests.unit.lens_review_support import with_remote

    with_remote(flow.repo)
    head = git(flow.repo, "rev-parse", "HEAD").strip()
    reviewed = reviewed_product(load_run_state(flow.repo, flow.run))
    assert HostCheckout(flow.repo).review_covers(*reviewed, head)
    ticket = units.last_attempt(load_run_state(flow.repo, flow.run), flow.key).ticket
    issued = (ticket.product_head, ticket.code_tree)
    assert reviewed != issued and not HostCheckout(flow.repo).review_covers(*issued, head)


@pytest.mark.parametrize("state", ["open", "fixed"])
@pytest.mark.parametrize("command", ["fix-check", "advance", "resolve"])
def test_the_question_says_when_marking_discards_a_change(
    tmp_path: Path, monkeypatch, one_round, command: str, state: str
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    end = flow.checked(1, f"{{first}} | {state} | src/fix.py")
    if command == "resolve":
        if state == "open":
            said = _refused(flow, lambda: _open(flow), flow.first)
            assert "taken back" not in said
        return
    commit(flow.repo, {"src/fix.py": "fix = 2\n"})
    asks = {
        "fix-check": lambda: flow.fix_check(flow.first),
        "advance": lambda: _advance(flow, "--redispatch"),
    }[command]
    said = _refused(flow, asks, "One more round")
    mark = said.split(f"  {MARK} ")[1].split(f"  {MORE} ")[0]
    assert f"since the checked commit {end[:12]} must be taken back" in mark
    assert ("nothing is open, so nothing is recorded" in mark) is (state == "fixed")
    assert ("recorded out of scope" in mark) is (state == "open")


def test_the_resolve_line_counts_the_findings_it_marks(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    """Two under one request, one under a second: a decision each is no finding."""
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1, new="p1-r2 | in | two")
    findings = (("p1-r1", "in", "open"), ("p1-r2", "in", "open"))
    flow.answer(_refused(flow, lambda: flow.resolve(findings=findings)), MARK)
    findings = (*findings, ("own-note", "in", "open"))
    flow.answer(_refused(flow, lambda: flow.resolve(findings=findings), "own-note"), MARK)
    out = flow.resolve(findings=findings)
    assert out.exit_code == 0, out.output
    assert "3 marked" in _said(out) and "markeds" not in out.output
    assert known_open_defects(flow.journal()) == ["p1-r1", "p1-r2", "own-note"]


def test_marking_after_a_late_finding_asks_for_no_change_to_be_taken_back(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    """The round asked for is over the checked code itself."""
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1, "{first} | fixed | src/fix.py", new="p1-r2 | in | the row is missing")
    said = _refused(flow, lambda: flow.fix_check("p1-r2"), "p1-r2")
    assert "taken back" not in said
    flow.answer(said, MARK)
    said = _refused(flow, lambda: flow.fix_check("p1-r2"), "the operator chose")
    assert "Bring the code back" not in said and "Resolve the review" in said
    out = flow.resolve(findings=(("p1-r1", "in", "fixed"), ("p1-r2", "in", "open")))
    assert out.exit_code == 0, out.output
    assert known_open_defects(flow.journal()) == ["p1-r2"]


# --- the answers that do not count ------------------------------------------------------


def test_only_the_exact_answer_to_this_request_counts(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    said = _refused(flow, lambda: _open(flow))
    rid = request_of(said)
    hour_ago = sessions.stamp(_dt.datetime.now(_dt.UTC) - _dt.timedelta(hours=1))
    flow.session.operator(f"Request {rid}?", f"{MARK} {rid}", at=hour_ago)
    assert request_of(_refused(flow, lambda: _open(flow))) == rid
    other = rid[:-12] + "0" * 12
    flow.session.operator(f"Request {other}?", f"{MARK} {other}")
    _refused(flow, lambda: _open(flow))
    flow.session.operator(f"Request {rid}?", "Mark them, sure")
    _refused(flow, lambda: _open(flow), "'Mark them, sure'")
    flow.answer(said, MARK)
    # Answered, and then a finding of the run's own is open too: other findings, another ask.
    more = ((flow.first, "in", "open"), ("own-note", "in", "open"))
    again = _refused(flow, lambda: flow.resolve(findings=more), "own-note")
    assert request_of(again) != rid


def test_the_marking_decisions_id_is_reserved(tmp_path: Path, monkeypatch) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    out = flow.cli(
        "journal", "add", "--scope", "plan", "--slug", "2026-05-09-fixture-minimal",
        "--kind", "decision", "--phase", "1", "--id", "review-rounds-b-0123456789ab",
        "--title", "mark", "--body", "- p1-r1",
    )  # fmt: skip
    assert out.exit_code == 2, out.output
    assert "is reserved" in _said(out)


def test_a_resolve_without_a_record_asks_too(tmp_path: Path, monkeypatch, one_round) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    add = ("journal", "add", "--scope", "plan", "--slug", "2026-05-09-fixture-minimal",
           "--phase", "1")  # fmt: skip
    for args in (
        ("--kind", "review", "--id", "rev", "--title", "review"),
        ("--kind", "finding", "--id", flow.first, "--title", "x", "--state", "open",
         "--review-scope", "in"),
    ):  # fmt: skip
        out = flow.cli(*add, *args)
        assert out.exit_code == 0, out.output
    flow.checked(1)

    def bare():
        return flow.cli(
            "run", "resolve", flow.run, *flow.where(), "--ticket", flow.ticket()[0],
            "--state", "done", "--evidence", "review=rev", "--evidence", "reviewer=reviewer-1",
        )  # fmt: skip

    said = _refused(flow, bare, "took its 1 rounds")
    flow.answer(said, MARK)
    _refused(flow, bare, "resolve it with --record")


# --- one more round ---------------------------------------------------------------------


def test_one_more_round_is_one_and_what_is_open_after_it_is_marked(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    rid = flow.answer(_refused(flow, lambda: _open(flow)), MORE)
    _refused(flow, lambda: _open(flow), "allowed one more round", "fr run fix-check")
    end = flow.checked(2)
    pending = flow.issue().pending_round.results
    assert (pending["request"], pending["allowed"], pending["round"]) == (rid, MORE, "2")
    third = commit(flow.repo, {"src/fix.py": "fix = 3\n"})
    _refused(flow, lambda: flow.fix_check(flow.first), "is used", end[:12])
    git(flow.repo, "revert", "--no-edit", third)
    out = _open(flow)
    assert out.exit_code == 0, out.output
    assert known_open_defects(flow.journal()) == [flow.first]


@pytest.mark.parametrize("kind", ["phase", "debug"])
def test_abandoning_does_not_pass_the_limit(kind, tmp_path: Path, monkeypatch, one_round) -> None:
    """The unsettled third answer counts, and so does a whole new review over changed code,
    with --redispatch and after `claim --abandoned` alike."""
    flow = _held(kind, tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    commit(flow.repo, {"src/fix.py": "fix = 2\n"})
    said = _refused(flow, lambda: _advance(flow, "--redispatch"), flow.first)
    flow.abandon()
    rid = request_of(_refused(flow, lambda: _advance(flow), flow.first))
    assert rid == request_of(said)  # one question, however the round is asked for
    flow.answer(said, MORE)
    out = _advance(flow)
    assert out.exit_code == 0, out.output
    assert flow.issue().extra_round == {"request": rid, "allowed": MORE}
    # A reviewer lost over the same code costs nothing, the next change does.
    out = _advance(flow, "--redispatch")
    assert out.exit_code == 0, out.output
    fixed = commit(flow.repo, {"src/fix.py": "fix = 3\n"})
    _refused(flow, lambda: _advance(flow, "--redispatch"), "is used")
    git(flow.repo, "revert", "--no-edit", fixed)
    again = _came_back(flow, "reviewer-2")
    assert known_open_defects(flow.journal()) == [again]


def test_a_lost_reviewer_costs_nothing_and_a_done_review_starts_anew(
    tmp_path: Path, monkeypatch
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    for _ in range(4):
        out = _advance(flow, "--redispatch")
        assert out.exit_code == 0, out.output
    state = load_run_state(flow.repo, flow.run)
    assert rounds_used(state, "implement", flow.key) == 0
    commit(flow.repo, {"src/fix.py": "1\n"})
    out = _advance(flow, "--redispatch")
    assert out.exit_code == 0, out.output
    state = load_run_state(flow.repo, flow.run)
    assert rounds_used(state, "implement", flow.key) == 1
    last = units.last_attempt(state, flow.key)
    done = last.model_copy(update={"returned": last.dispatched, "outcome": "done"})
    record = units.with_last_attempt_replaced(state.steps["implement"], flow.key, done)
    state = state.model_copy(update={"steps": {**state.steps, "implement": record}})
    assert rounds_used(state, "implement", flow.key) == 0


# --- no readable session ----------------------------------------------------------------


def test_without_a_readable_session_one_round_goes_ahead_once_and_nothing_is_marked(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    with monkeypatch.context() as blind:
        blind.setattr("fr.git_policy.ask.answered_rounds_since", lambda env, since: None)
        _refused(flow, lambda: _open(flow), "it marks nothing", "stays held")
        commit(flow.repo, {"src/fix.py": "fix = 2\n"})
        _next_second()
        out = _advance(flow, "--redispatch")
        assert out.exit_code == 0, out.output
        assert "warning:" in out.output and "once" in out.output
        assert flow.issue().extra_round["allowed"] == "unread"
        flow.review("reviewer-2", f"{flow.first.replace('r1', 'r2')} | in | x (same as p1-r1)")
        third = commit(flow.repo, {"src/fix.py": "fix = 3\n"})
        _refused(flow, lambda: _advance(flow, "--redispatch"), "a second is refused")
        git(flow.repo, "revert", "--no-edit", third)

        later = flow.first.replace("r1", "r2")

        def again():
            return flow.resolve(
                findings=((later, "in", "open"),),
                reviewer="reviewer-2",
                same_as={later: flow.first},
            )

        _refused(flow, again, "it marks nothing")
    flow.answer(_refused(flow, again), MARK)
    out = again()
    assert out.exit_code == 0, out.output
    assert known_open_defects(flow.journal()) == [later]


# --- one question per review -----------------------------------------------------------------


@pytest.mark.parametrize("new", [False, True])
def test_an_answer_given_at_advance_holds_for_the_review_issued_after_it(
    tmp_path: Path, monkeypatch, one_round, new: bool
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    second = commit(flow.repo, {"src/fix.py": "fix = 2\n"})
    flow.abandon()
    rid = flow.answer(_refused(flow, lambda: _advance(flow), flow.first), MARK)
    _refused(flow, lambda: _advance(flow), "the operator chose", "issued again over that code")
    git(flow.repo, "revert", "--no-edit", second)
    _next_second()
    out = _advance(flow)
    assert out.exit_code == 0, out.output
    assert flow.issue().extra_round == {"request": rid, "allowed": MARK, "marked": flow.first}
    # A reviewer lost once more, and the session of the answer with it, changes nothing.
    out = _advance(flow, "--redispatch")
    assert out.exit_code == 0, out.output
    # The same defect comes back under the next free id and names the earlier one (R14, R16).
    back, later = flow.first.replace("r1", "r2"), flow.first.replace("r1", "r3")
    rows = [
        f"{back} | in | y (same as {flow.first})",
        *([f"{later} | in | the token is logged"] if new else []),
    ]
    flow.review("reviewer-2", *rows)
    findings = tuple((row.split(" | ")[0], "in", "open") for row in rows)

    def resolve():
        return flow.resolve(findings=findings, reviewer="reviewer-2", same_as={back: flow.first})

    if not new:
        third = commit(flow.repo, {"src/fix.py": "fix = 3\n"})
        _refused(flow, lambda: flow.fix_check(back), f"the operator chose '{MARK} {rid}'")
        git(flow.repo, "revert", "--no-edit", third)
        assert (out := resolve()).exit_code == 0, out.output
        assert known_open_defects(flow.journal()) == [back]
        return
    # He never saw the later one: it is asked about once, alone.
    said = _refused(flow, resolve, f"- {later}: ")
    assert f"- {back}: " not in said and request_of(said) != rid
    assert request_of(_refused(flow, resolve)) == request_of(said)
    second_rid = flow.answer(said, MARK)
    assert (out := resolve()).exit_code == 0, out.output
    decided = {e.id: e.body for e in flow.journal() if e.kind == "decision"}
    assert f"- {back}" in decided[rid] and later not in decided[rid]
    assert f"- {later}" in decided[second_rid] and back not in decided[second_rid]
    assert known_open_defects(flow.journal()) == [back, later]


def test_one_more_round_answered_at_advance_is_kept_when_the_code_is_brought_back(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    second = commit(flow.repo, {"src/fix.py": "fix = 2\n"})
    flow.abandon()
    rid = flow.answer(_refused(flow, lambda: _advance(flow)), MORE)
    git(flow.repo, "revert", "--no-edit", second)
    _next_second()
    out = _advance(flow)
    assert out.exit_code == 0, out.output
    assert flow.issue().extra_round == {"request": rid, "allowed": MORE}
    later = flow.first.replace("r1", "r2")
    flow.review("reviewer-2", f"{later} | in | x (same as {flow.first})")
    flow.first = later
    flow.checked(2)
    out = flow.resolve(
        findings=((later, "in", "open"),), reviewer="reviewer-2", same_as={later: "p1-r1"}
    )
    assert out.exit_code == 0, out.output
    assert known_open_defects(flow.journal()) == [later]


def test_one_more_round_marks_what_it_raises_too_and_says_so(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    said = _refused(flow, lambda: _open(flow), "without a second question, findings it raises")
    flow.answer(said, MORE)
    flow.checked(2, new="p1-r2 | in | a new one")
    out = flow.resolve(findings=((flow.first, "in", "open"), ("p1-r2", "in", "open")))
    assert out.exit_code == 0, out.output
    assert known_open_defects(flow.journal()) == [flow.first, "p1-r2"]


@pytest.mark.parametrize("chosen", [MARK, MORE])
def test_an_answer_holds_when_the_record_closed_what_the_question_left_out(
    tmp_path: Path, monkeypatch, one_round, chosen: str
) -> None:
    """The journal on disk, which `fix-check` reads, does not hold the refutation yet."""
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review("reviewer-1", "p1-r1 | in | a", "p1-r2 | in | b")
    flow.checked(1)
    findings = (("p1-r1", "in", "open"), ("p1-r2", "in", "refuted"))
    said = _refused(flow, lambda: flow.resolve(findings=findings), "- p1-r1:")
    assert "- p1-r2:" not in said
    fixed = commit(flow.repo, {"src/fix.py": "fix = 2\n"})
    assert request_of(_refused(flow, lambda: flow.fix_check("p1-r1"))) == request_of(said)
    rid = flow.answer(said, chosen)
    if chosen == MORE:
        out = flow.fix_check("p1-r1")
        assert out.exit_code == 0, out.output
        assert flow.issue().pending_round.results["request"] == rid
        return
    _refused(flow, lambda: flow.fix_check("p1-r1"), f"the operator chose '{MARK} {rid}'")
    git(flow.repo, "revert", "--no-edit", fixed)
    out = flow.resolve(findings=findings)
    assert out.exit_code == 0, out.output
    assert known_open_defects(flow.journal()) == ["p1-r1"]


# --- the count belongs to the unit --------------------------------------------------------------


def test_a_debug_restart_keeps_the_rounds_and_the_grant(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    flow = _held("debug", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    commit(flow.repo, {"src/fix.py": "fix = 2\n"})
    flow.abandon()
    rid = request_of(_refused(flow, lambda: _advance(flow), flow.first))
    flow.restart_debug()
    said = _refused(flow, lambda: _advance(flow), flow.first, "took its 1 rounds")
    assert request_of(said) == rid
    flow.answer(said, MORE)
    out = _advance(flow)
    assert out.exit_code == 0, out.output
    state = load_run_state(flow.repo, flow.run)
    assert rounds_used(state, "review", flow.key) == 2  # the check, and this whole review
    flow.abandon()
    commit(flow.repo, {"src/fix.py": "fix = 3\n"})
    flow.restart_debug()
    _refused(flow, lambda: _advance(flow), "is used")


def test_a_reshape_that_keeps_the_steps_counts_a_round_once(tmp_path: Path, monkeypatch) -> None:
    from fr.run.model import ShapeHistory

    flow = _held("phase", tmp_path, monkeypatch)
    commit(flow.repo, {"src/fix.py": "1\n"})
    out = _advance(flow, "--redispatch")
    assert out.exit_code == 0, out.output
    state = load_run_state(flow.repo, flow.run)
    before = ShapeHistory(workflow=state.workflow, cursor=state.cursor, steps=state.steps)
    kept = state.model_copy(update={"reshape_history": (before,)})
    assert rounds_used(state, "implement", flow.key) == 1
    assert rounds_used(kept, "implement", flow.key) == 1


@pytest.mark.parametrize("kind", KINDS)
def test_a_checked_fix_that_is_taken_back_still_counts(
    kind, tmp_path: Path, monkeypatch, one_round
) -> None:
    """Also when the review is abandoned right after, and at the resolve."""
    flow = _held(kind, tmp_path, monkeypatch)
    flow.review()
    issued = flow.issue().product_head
    git(flow.repo, "revert", "--no-edit", flow.checked(1))
    cursor = load_run_state(flow.repo, flow.run).cursor
    _refused(flow, lambda: _open(flow), "took its 1 rounds", flow.first)
    commit(flow.repo, {"src/fix.py": "fix = 99\n"})
    _refused(flow, lambda: flow.fix_check(flow.first), "took its 1 rounds")
    git(flow.repo, "revert", "--no-edit", "HEAD")
    if kind == "phase":
        flow.abandon()
        out = _advance(flow)
        assert out.exit_code == 0, out.output
        assert rounds_used(load_run_state(flow.repo, flow.run), cursor, flow.key) == 1
        return
    flow.answer(_refused(flow, lambda: _open(flow)), MARK)
    out = _open(flow)
    assert out.exit_code == 0, out.output
    ticket = flow.issue()
    assert ticket.checked_head == issued and len(ticket.answered_rounds) == 1


CUSTOM = """
workflow: custom
schema: 2
unit: run
continuation: delivery
steps:
  - {id: build, station: developer, kind: agent, skill: a}
  - {id: look, station: reviewer, kind: agent, skill: b}
  - {id: end, station: developer, kind: agent, skill: c}
"""


def test_a_reviewer_step_that_is_no_review_of_the_change_has_no_limit(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    from tests.unit.review_flows import _claude, _cli
    from tests.unit.test_run_cli import _brief_of, _repo, _write_shape

    _claude(monkeypatch)
    repo, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "custom", CUSTOM)
    cli = _cli(repo, shipped)
    assert cli("run", "start", "custom", "--branch", "b", "--run-id", "r1").exit_code == 0
    ticket = _brief_of(str(cli("run", "advance", "r1").output))["unit"]["ticket"]
    out = cli("run", "resolve", "r1", "--step", "build", "--state", "done", "--ticket", ticket)
    assert out.exit_code == 0, out.output
    assert cli("run", "advance", "r1").exit_code == 0
    for n in range(3):
        commit(repo, {"src/x.py": f"{n}\n"})
        out = cli("run", "advance", "r1")
        assert out.exit_code == 2 and "restore or abandon" in _said(out), out.output
        out = cli("run", "advance", "r1", "--redispatch")
        assert out.exit_code == 0, out.output
    from fr.run.rounds import review_of

    held_now = units.last_attempt(load_run_state(repo, "r1"), "step/look").ticket
    assert review_of("step/look", held_now) is None
    terms = {**held_now.terms, "evidence": ["review", "reviewer", "findings"]}
    spec = held_now.model_copy(update={"terms": {**terms, "emits": ["journal:spec"]}})
    debug = held_now.model_copy(update={"terms": {**terms, "emits": ["journal:debug"]}})
    assert review_of("step/look", spec) is None and review_of("step/look", debug) is not None


# --- unreadable is not empty --------------------------------------------------------------------


@pytest.mark.parametrize("answered", [True, False])
def test_an_abandoned_round_counts_when_its_answer_can_no_longer_be_read(
    tmp_path: Path, monkeypatch, one_round, answered: bool
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    if answered:
        flow.checked(1)
        flow.session.lose("checker-1")
    else:
        commit(flow.repo, {"src/fix.py": "fix = 1\n"})
        assert flow.fix_check(flow.first).exit_code == 0
    commit(flow.repo, {"src/fix.py": "fix = 2\n"})
    if not answered:
        out = _advance(flow, "--redispatch")
        assert out.exit_code == 0, out.output
        return
    said = _refused(flow, lambda: _advance(flow, "--redispatch"), flow.first)
    assert "fr cannot read what checker-1 returned" in " ".join(said.split())
    flow.answer(said, MORE)
    out = _advance(flow, "--redispatch")
    assert out.exit_code == 0, out.output
    assert rounds_used(load_run_state(flow.repo, flow.run), "implement", flow.key) == 2


@pytest.mark.parametrize("lost", [False, True])
def test_a_reviewer_that_answers_the_older_finding_fixed_leaves_it_no_longer_open(
    tmp_path: Path, monkeypatch, one_round, lost: bool
) -> None:
    """R16: the review issued again returns nothing new and says the earlier finding is fixed;
    what cannot be read says nothing, so the earlier finding is still open then."""
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    commit(flow.repo, {"src/fix.py": "fix = 1\n"})
    _next_second()
    out = _advance(flow, "--redispatch")
    assert out.exit_code == 0, out.output
    flow.session.dispatch("reviewer-2", "general-purpose")
    prior = f"```prior-findings\n{flow.first} | fixed | the call is gone\n```\n"
    flow.session.answer("reviewer-2", flow.reviewer_return("none") + prior)
    if lost:
        flow.session.lose("reviewer-2")
    commit(flow.repo, {"src/fix.py": "fix = 2\n"})
    said = " ".join(_refused(flow, lambda: _advance(flow, "--redispatch")).split())
    assert (f"- {flow.first}:" in said) is lost
    assert ("fr cannot read what reviewer-2 returned" in said) is lost


# --- the guards of the answer --------------------------------------------------------------------


def test_an_answer_over_another_checked_commit_is_none(tmp_path: Path, monkeypatch) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    monkeypatch.setattr("fr.run.fix_check.MAX_ROUNDS", 1)
    flow.review()
    flow.checked(1)
    before = _refused(flow, lambda: _open(flow))
    monkeypatch.setattr("fr.run.fix_check.MAX_ROUNDS", 2)
    flow.checked(2)
    flow.answer(before, MARK)
    after = _refused(flow, lambda: _open(flow), flow.first)  # the same finding is open
    assert request_of(after) != request_of(before)


def test_an_answer_is_never_read_from_a_moved_session_store(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    flow.answer(_refused(flow, lambda: _open(flow)), MARK)
    with monkeypatch.context() as moved:
        moved.setenv("FR_TRANSCRIPT_ROOT", str(flow.session.root.parent))
        _refused(flow, lambda: _open(flow), "FR_TRANSCRIPT_ROOT")
    out = _open(flow)
    assert out.exit_code == 0, out.output


def test_an_answer_fr_cannot_pair_with_its_question_marks_nothing(
    tmp_path: Path, monkeypatch, one_round
) -> None:
    from fr.run.telemetry import Round

    flow = _held("phase", tmp_path, monkeypatch)
    flow.review()
    flow.checked(1)
    rid = request_of(_refused(flow, lambda: _open(flow)))
    unpaired = Round(question_texts=(f"Request {rid}?",), answer_texts=(f"{MARK} {rid}",))
    assert unpaired.answer_pairs is None
    monkeypatch.setattr("fr.git_policy.ask.answered_rounds_since", lambda env, since: [unpaired])
    _refused(flow, lambda: _open(flow), "cannot read the operator's answer here", "marks nothing")
