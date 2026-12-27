"""What fr takes from the agents of a held review that went through a fix check, and the ways
on when a round cannot be answered (spec 2026-12-batch-review-convergence R1 to R5, R10 to
R13), on the phase review, the lens review and fr-debugging's review."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.unit.omp_flow import on_omp
from tests.unit.review_flows import KINDS, Flow, commit, git, held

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
    """`line`, or what the round's brief tells a checker that finds everything fixed."""
    lines = [line] if line else flow.obedient(start, end)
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


# --- who may be resumed ----------------------------------------------------------------------


@pytest.mark.parametrize("harness", ["claude-code", "omp"])
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    ("tool", "given"),
    [
        ("Edit", {"file_path": FIX, "old_string": "1", "new_string": "2"}),
        ("Bash", {"command": "uv run pytest -q"}),
        ("Bash", {"command": "git diff HEAD~1 | head"}),
    ],
)
def test_a_resumed_checker_that_may_have_written_the_fix_is_refused(
    kind, harness: str, tool: str, given: dict[str, str], tmp_path: Path, monkeypatch
) -> None:
    """It worked in the turn that ends in its answer, so there is no activity after that. On omp
    every shell command carries the exports of fr's extension."""
    if harness == "omp":
        on_omp(monkeypatch)
    flow = held(kind, tmp_path, monkeypatch)
    start, end = _opened(flow)
    flow.session.dispatch("checker-1", "general-purpose")
    flow.session.call("checker-1", tool, given)
    later = commit(flow.repo, {FIX: "2\n"})
    _answer(flow, "checker-1", start, end, f"{flow.first} | open | {FIX}")
    _ok(flow.fix_check(flow.first))
    flow.session.resume("checker-1", "check round 2")
    # The round covers commits that were there before this call.
    flow.session.call("checker-1", "Bash", {"command": "uv run pytest -q"})
    _answer(flow, "checker-1", end, later)
    if given.get("command", "").startswith("git diff"):
        _ok(flow.resolve(findings=_fixed(flow)))
        return
    said = _refused(flow, lambda: flow.resolve(findings=_fixed(flow)), "may have written the fix")
    assert "Dispatch a fresh checker" in said
    assert (
        f"`{tool if harness == 'claude-code' else 'edit'}` tool"
        if tool == "Edit"
        else "uv run pytest"
    ) in said


def test_a_first_reviewer_that_wrote_a_file_is_not_resumed(flow: Flow) -> None:
    flow.session.dispatch("reviewer-1", "general-purpose")
    flow.session.call("reviewer-1", "Write", {"file_path": FIX, "content": "1"})
    flow.session.answer("reviewer-1", flow.reviewer_return(f"{flow.first} | in | x"))
    end = commit(flow.repo, {FIX: "1\n"})
    _ok(flow.fix_check(flow.first))
    flow.session.resume("reviewer-1", "check it")
    _answer(flow, "reviewer-1", flow.issue().product_head, end)
    _refused(flow, lambda: flow.resolve(findings=_fixed(flow)), "`Write` tool", "fresh checker")


def test_an_agent_dispatched_after_an_unreadable_one_is_no_first_reviewer(flow: Flow) -> None:
    """What the lost agent returned, and when, cannot be told: the other may be a fixer."""
    flow.review("reviewer-0")
    flow.session.dispatch("fixer-1", "general-purpose")
    flow.session.answer("fixer-1", flow.reviewer_return("none"))
    flow.review("reviewer-1", f"{_second(flow)} | in | y")
    end = commit(flow.repo, {FIX: "1\n"})
    _ok(flow.fix_check(flow.first))
    flow.session.lose("reviewer-0")
    flow.session.resume("fixer-1", "check it")
    _answer(flow, "fixer-1", flow.issue().product_head, end)
    _refused(
        flow,
        lambda: flow.resolve(findings=_fixed(flow)),
        "fr cannot read the transcript of reviewer-0",
    )


# --- who reviewed the whole --------------------------------------------------------------------


def test_a_fix_checker_is_not_the_whole_reviews_reviewer(flow: Flow) -> None:
    start, end = _opened(flow)
    _check(flow, "checker-1", start, end)
    out = flow.resolve(findings=_fixed(flow), reviewer="checker-1")
    assert out.exit_code == 2, out.output
    expected = "no review-lens block" if flow.kind == "lens" else "checker-1 only checked a fix"
    assert expected in _said(out), _said(out)


def test_what_a_phase_executor_returned_is_no_finding_of_the_review(flow: Flow) -> None:
    flow.session.dispatch("exec-1", "super-fr:fr-phase-executor")
    flow.session.answer("exec-1", flow.reviewer_return(f"{flow.first} | in | x"))
    commit(flow.repo, {FIX: "1\n"})
    _refused(flow, lambda: flow.fix_check(flow.first), "returned by no reviewer or checker")


# --- void, differing and unparsed answers --------------------------------------------------------


def test_a_second_checker_does_not_undo_a_void(flow: Flow) -> None:
    start, end = _opened(flow)
    _check(flow, "checker-1", start, end, f"{flow.first} | fixed | ", unrelated=FIX)
    _check(flow, "checker-2", start, end)
    commit(flow.repo, {FIX: "2\n"})
    _refused(flow, lambda: flow.fix_check(flow.first), "voids the review", "checker-1")


def test_the_newest_block_decides_and_one_fr_cannot_parse_is_refused(flow: Flow) -> None:
    start, end = _opened(flow)
    _check(flow, "checker-1", start, end)
    flow.session.resume("checker-1", "look again")
    _answer(flow, "checker-1", start, end, f"{flow.first} | still open | {FIX}")
    expected = ("checker-1:", "still open", "is not `<finding> | fixed|open | <files>`")
    _refused(flow, lambda: flow.resolve(findings=_fixed(flow)), *expected)
    # Its own older answer does not stand in for it; a fresh checker's does.
    _check(flow, "checker-2", start, end)
    _ok(flow.resolve(findings=_fixed(flow)))
    assert flow.issue().answered_rounds[0][1].results["checker"] == "checker-2"


def test_a_block_without_its_unrelated_line_says_so(phase: Flow) -> None:
    start, end = _opened(phase)
    phase.session.dispatch("checker-1", "general-purpose")
    whole = phase.check_return(start, end, [f"{phase.first} | fixed | {FIX}"])
    phase.session.answer("checker-1", whole.replace("unrelated: none\n", ""))
    _refused(
        phase,
        lambda: phase.resolve(findings=_fixed(phase)),
        "checker-1: fix-check block has no `unrelated:` line",
    )


def test_a_file_name_with_a_comma_is_one_file(flow: Flow) -> None:
    start, end = _opened(flow, {"src/a,b.py": "1\n", FIX: "1\n"})
    _check(flow, "checker-1", start, end, f"{flow.first} | fixed | src/a,b.py, {FIX}")
    _ok(flow.resolve(findings=_fixed(flow)))


# --- another session ---------------------------------------------------------------------------


@pytest.mark.parametrize("gone", [False, True])
def test_a_round_printed_in_another_session_is_checked_there(
    phase: Flow, monkeypatch, gone: bool
) -> None:
    start, end = _opened(phase)
    before = phase.move_to("second-session", monkeypatch)
    if gone:
        before.stream.unlink()
    phase.review("reviewer-2")
    first = phase.issue().pending_round.results
    assert "round 1 of 3" in _ok(phase.fix_check(phase.first))
    again = phase.issue().pending_round.results
    assert again == {**first, "session": "second-session"}
    cursor = phase.cursor_bytes()
    _ok(phase.fix_check(phase.first))
    assert phase.cursor_bytes() == cursor
    _check(phase, "checker-1", start, end)
    _ok(phase.resolve(findings=_fixed(phase), reviewer="reviewer-2"))
    assert len(phase.issue().answered_rounds) == 1


def test_a_void_said_in_the_first_session_holds_in_the_next(phase: Flow, monkeypatch) -> None:
    start, end = _opened(phase)
    _check(phase, "checker-1", start, end, f"{phase.first} | fixed | ", unrelated=FIX)
    phase.move_to("second-session", monkeypatch)
    phase.review("reviewer-2")
    _ok(phase.fix_check(phase.first))
    _check(phase, "checker-2", start, end)
    resolve = lambda: phase.resolve(findings=_fixed(phase), reviewer="reviewer-2")  # noqa: E731
    _refused(phase, resolve, "voids the review", "checker-1")


# --- a fixed finding no round named ---------------------------------------------------------------


def test_a_fix_no_round_named_is_checked_over_the_code_already_checked(flow: Flow) -> None:
    second = _second(flow)
    flow.review("reviewer-1", f"{flow.first} | in | a", f"{second} | in | b")
    start = flow.issue().product_head
    end = commit(flow.repo, {FIX: "1\n", "src/other.py": "1\n"})
    _ok(flow.fix_check(flow.first))
    both = f"{flow.first} | fixed | {FIX}, src/other.py"
    _check(flow, "checker-1", start, end, both)
    findings = _fixed(flow, (second, "in", "fixed"))
    _refused(flow, lambda: flow.resolve(findings=findings), f"{second} recorded fixed")
    said = _ok(flow.fix_check(second))
    assert "round 2 of 3" in said and f"findings {flow.first}, {second}" in said
    assert _ok(flow.fix_check(second)).split(" (ticket")[0] == said.split(" (ticket")[0]
    _refused(flow, lambda: flow.resolve(findings=findings), "no answer yet")
    flow.session.dispatch("checker-2", "general-purpose")
    lines = [f"{flow.first} | fixed | {FIX}", f"{second} | fixed | src/other.py"]
    flow.session.answer("checker-2", flow.check_return(start, end, lines))
    _ok(flow.resolve(findings=findings))
    assert flow.issue().checked_head == end


# --- the change taken back ----------------------------------------------------------------------


@pytest.mark.parametrize("voided", [False, True])
def test_taking_the_change_back_drops_the_round(flow: Flow, voided: bool) -> None:
    start, end = _opened(flow)
    if voided:
        _check(flow, "checker-1", start, end, f"{flow.first} | fixed | ", unrelated=FIX)
    commit(flow.repo, {FIX: None}, "undo")
    _refused(flow, lambda: flow.fix_check(flow.first), "no code changed")
    _ok(flow.resolve(findings=((flow.first, "in", "refuted"),)))
    assert flow.issue().answered_rounds == ()


def test_a_new_fix_after_a_void_was_taken_back_opens_a_round(flow: Flow) -> None:
    start, end = _opened(flow)
    _check(flow, "checker-1", start, end, f"{flow.first} | fixed | ", unrelated=FIX)
    commit(flow.repo, {FIX: None}, "undo")
    end = commit(flow.repo, {FIX: "2\n"})
    assert "round 1 of 3" in _ok(flow.fix_check(flow.first))
    _check(flow, "checker-2", start, end)
    _ok(flow.resolve(findings=_fixed(flow)))


# --- what cannot be read any more --------------------------------------------------


def test_a_lost_checkers_answer_is_unreadable_and_another_checks_the_round(flow: Flow) -> None:
    start, end = _opened(flow)
    _check(flow, "checker-1", start, end)
    flow.session.lose("checker-1")
    said = _refused(
        flow,
        lambda: flow.resolve(findings=_fixed(flow)),
        "cannot be read: the transcript of checker-1",
    )
    assert "no answer" not in said
    _ok(flow.fix_check(flow.first))
    _check(flow, "checker-2", start, end)
    _ok(flow.resolve(findings=_fixed(flow)))


def test_a_round_whose_answer_was_lost_counts_when_the_code_moves_on(phase: Flow) -> None:
    start, end = _opened(phase)
    _check(phase, "checker-1", start, end)
    phase.session.lose("checker-1")
    later = commit(phase.repo, {FIX: "2\n"})
    said = _ok(phase.fix_check(phase.first))
    assert "round 2 of 3" in said
    pending = phase.issue().pending_round.results
    assert (pending["from"], pending["to"]) == (start, later)  # the lost check covers nothing


def _squash_and_prune(repo: Path) -> None:
    """The branch squashed to one new commit over the same tree, everything else pruned."""
    branch = git(repo, "symbolic-ref", "HEAD").strip()
    tree = git(repo, "rev-parse", "HEAD^{tree}").strip()
    root = git(repo, "rev-list", "--max-parents=0", "HEAD").strip()
    squashed = git(repo, "commit-tree", tree, "-p", root, "-m", "squash").strip()
    git(repo, "update-ref", branch, squashed)
    for ref in git(repo, "for-each-ref", "--format=%(refname)").split():
        if ref != branch:
            git(repo, "update-ref", "-d", ref)
    git(repo, "reflog", "expire", "--expire=now", "--expire-unreachable=now", "--all")
    git(repo, "gc", "-q", "--prune=now")


def test_a_round_whose_commits_were_pruned_is_refused_in_words(phase: Flow) -> None:
    start, end = _opened(phase)
    _check(phase, "checker-1", start, end)
    _squash_and_prune(phase.repo)
    gone = subprocess.run(["git", "-C", str(phase.repo), "cat-file", "-e", start], check=False)
    assert gone.returncode != 0
    expected = ("no longer holds", "Abandon and reissue")
    resolved = _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), *expected)
    checked = _refused(phase, lambda: phase.fix_check(phase.first), *expected)
    assert "fatal" not in resolved + checked
    phase.abandon()
    _ok(phase.advance())


# --- the cost of reading -----------------------------------------------------------


def test_reading_the_answers_grows_with_the_agents_not_with_their_square(
    phase: Flow, monkeypatch
) -> None:
    _opened(phase)
    reads = 0
    real = Path.read_text

    def counting(self: Path, *args, **kw) -> str:
        nonlocal reads
        reads += ".claude/projects" in str(self)
        return real(self, *args, **kw)

    monkeypatch.setattr(Path, "read_text", counting)

    def cost(run) -> int:
        nonlocal reads
        reads = 0
        run()
        return reads

    seen: list[tuple[int, int]] = []
    for size in range(3):
        for n in range(4):
            phase.session.dispatch(f"helper-{size}-{n}", "general-purpose")
            phase.session.answer(f"helper-{size}-{n}", "done")
        seen.append(
            (
                cost(lambda: phase.fix_check(phase.first)),
                cost(lambda: phase.resolve(findings=_fixed(phase))),
            )
        )
    for few, some, many in zip(*seen, strict=True):
        assert 0 < many - some == some - few, seen
