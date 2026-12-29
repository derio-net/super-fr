"""What became of a fix check's round, and what every command does with it (spec
2026-12-batch-review-convergence R2 to R6, `fr.run.rounds`): each state of a round against
each command that meets it, over the code it covers, code that moved past it and code that was
taken back; and the answers that decide the state."""

from __future__ import annotations

import json
import re
import shlex
import shutil
from pathlib import Path

import pytest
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
    _said,
    _second,
)

pytestmark = pytest.mark.own_artifacts


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


@pytest.fixture
def phase(tmp_path: Path, monkeypatch) -> Flow:
    return held("phase", tmp_path, monkeypatch)


# --- every state against every command ---------------------------------------------------

SAYS = {
    "unanswered": "has no answer yet",
    "malformed": "has no usable answer",
    "void": "voids the review",
    "unclear": "and fr cannot tell which change that is",
    "differing": "two checkers differ (checker-1, checker-2)",
    "unreadable": "cannot be read: the transcript of checker-1",
    "answered": "checker-1 answered it",
}
COUNTS = ("differing", "unreadable", "answered")
COMMANDS = ("fix-check", "resolve", "advance", "advance --redispatch", "claim --abandoned")


def _in_state(flow: Flow, state: str) -> None:
    if state == "void":  # the round forgot the second one: naming it too is a way on
        flow.review("reviewer-1", f"{flow.first} | in | x", f"{_second(flow)} | in | y")
        start, end = flow.issue().product_head, commit(flow.repo, {FIX: "1\n"})
        _ok(flow.fix_check(flow.first))
    else:
        start, end = _opened(flow)
    if state == "unanswered":
        return
    line = f"{flow.first} | still open | {FIX}" if state == "malformed" else ""
    kw = {"void": {"unrelated": FIX}, "unclear": {"unrelated": "the new flag"}}.get(state, {})
    _check(flow, "checker-1", start, end, line, **kw)
    if state == "differing":
        _check(flow, "checker-2", start, end, f"{flow.first} | open | {FIX}")
    if state == "unreadable":
        flow.session.lose("checker-1")


def _run(flow: Flow, command: str, code: str, state: str):
    if command == "fix-check":
        return flow.fix_check(flow.first)
    if command == "resolve":
        forgotten = [(_second(flow), "in", "refuted")] if state == "void" else []
        first = (flow.first, "in", "refuted" if code == "back" else "fixed")
        return flow.resolve(findings=(first, *forgotten))
    if command == "claim --abandoned":
        flow.abandon()
        return flow.advance()
    return flow.advance(*command.split()[1:])


def _expected(state: str, code: str, command: str) -> tuple[int, str, int | None]:
    """`(exit code, what it says, the rounds used after a review was issued again)`."""
    counted = state in COUNTS
    if command in COMMANDS[3:]:  # the review is issued again: a round when the code changed
        used = {"same": 1, "moved": 1 + counted, "back": int(counted)}[code]
        return 0, "", used
    if code == "back":
        # A round that counts left the finding unchecked as the code now stands: the checker
        # may find it fixed without code. One that does not count leaves a review never checked.
        again = (0, "round 2 of 3", None) if counted else None
        return {
            "fix-check": again or (2, "no code changed since the checked commit", None),
            "resolve": (0, "", None),
            "advance": (2, "is ALREADY HELD", None),
        }[command]
    if code == "moved":
        if state in ("void", "unclear"):
            return 2, SAYS[state], None
        if command == "fix-check":
            return 0, f"round {1 + counted} of 3", None
        said = "issued product code changed" if command == "resolve" else "since the checked"
        return 2, said, None
    if command == "fix-check":
        return 0, "round 1 of 3", None
    if command == "advance":
        return 2, SAYS[state], None
    return (0, "", None) if state == "answered" else (2, SAYS[state], None)


@pytest.mark.parametrize("code", ["same", "moved", "back"])
@pytest.mark.parametrize("state", list(SAYS))
def test_every_state_has_a_defined_result_and_a_way_on(
    phase: Flow, tmp_path: Path, state: str, code: str
) -> None:
    _in_state(phase, state)
    if code != "same":
        commit(phase.repo, {FIX: "2\n" if code == "moved" else None}, code)
    head, cursor = git(phase.repo, "rev-parse", "HEAD").strip(), phase.cursor_bytes()
    docs, kept = phase.repo / "docs", tmp_path / "kept"
    shutil.copytree(docs, kept)

    def restored() -> None:
        git(phase.repo, "reset", "-q", "--hard", head)
        shutil.rmtree(docs)
        shutil.copytree(kept, docs)

    for command in COMMANDS:
        exit_code, says, used = _expected(state, code, command)
        out = _run(phase, command, code, state)
        what = f"{state} x {command} ({code}): {out.output}"
        assert out.exit_code == exit_code and says in _said(out), what
        if used is not None:
            now = load_run_state(phase.repo, phase.run)
            assert rounds_used(now, now.cursor, phase.key) == used, what
        if exit_code:
            assert phase.cursor_bytes() == cursor, what
            _the_named_commands_work(phase, _said(out), code, restored)
            names_both = f"--fixes {phase.first},{_second(phase)}" in _said(out)
            assert names_both is (state == "void" and code == "same"), what
        restored()


def _the_named_commands_work(flow: Flow, said: str, code: str, restored) -> None:
    named = [c for c in dict.fromkeys(re.findall(r"`fr (run [^`]+)`", said))]
    assert named or code == "back", said
    if code == "same":  # what to run once something more was fixed and committed
        named = [c for c in named if "<ids>" not in c]
    for command in named:
        if "--redispatch" in command or command.startswith("run advance"):
            continue
        restored()
        out = flow.cli(*shlex.split(command.replace("<ids>", flow.first)))
        assert out.exit_code == 0, f"{command}: {out.output}"
        if "--abandoned" in command:
            assert f"run advance {flow.run}" in named
            again = flow.advance()
            assert again.exit_code == 0, again.output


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


OTHER = "src/other.py"


def _with_other(flow: Flow) -> tuple[str, str]:
    """A round over the fix and one more file, which nothing asked for."""
    return _opened(flow, {FIX: "1\n", OTHER: "retry = 1\n"})


@pytest.mark.parametrize(
    "unrelated",
    [
        f"{OTHER} - new flag",
        f"{OTHER} (a new flag, not asked for)",
        f"`{OTHER}` new flag",
        f"{OTHER}\nunrelated: none",
    ],
)
def test_a_reason_after_an_unrelated_path_voids_the_round(phase: Flow, unrelated: str) -> None:
    start, end = _with_other(phase)
    _check(phase, "checker-1", start, end, f"{phase.first} | fixed | {FIX}", unrelated=unrelated)
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    _refused(phase, resolve, "voids the review", f"calls changes unrelated: {OTHER}")
    _check(phase, "checker-2", start, end)
    _refused(phase, resolve, "voids the review", "checker-1")


@pytest.mark.parametrize(
    "unrelated",
    [
        f"\n- {OTHER}",
        f"\n* {OTHER}",
        f"\n  {OTHER}",
        f"none\n- {OTHER}",
        f"None\n- {OTHER}",
        f"`none`.\n- {OTHER}",
        f"\nsrc/x.py, {OTHER}",
    ],
)
def test_a_changed_path_listed_under_unrelated_voids_the_round(phase: Flow, unrelated: str) -> None:
    start, end = _with_other(phase)
    _check(phase, "checker-1", start, end, f"{phase.first} | fixed | {FIX}", unrelated=unrelated)
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    _refused(phase, resolve, "voids the review", f"calls changes unrelated: {OTHER}")
    _check(phase, "checker-2", start, end)
    _refused(phase, resolve, "voids the review", "checker-1")


@pytest.mark.parametrize(
    ("said", "instead"),
    [
        ("unrelated: none", "unrelated: the retry flag"),
        ("unrelated: none", f"unrelated: {OTHER}: a new flag"),
        ("unrelated: none", f"Unrelated: {OTHER}"),
        ("unrelated: none", f"- unrelated: {OTHER}"),
        ("unrelated: none", f"{OTHER} | unrelated\nunrelated: {OTHER}"),
        ("unrelated: none", f"{OTHER} | unrelated\nunrelated: none"),
        ("| fixed |", "| done |"),
    ],
)
def test_a_change_called_unrelated_holds_the_round_until_that_checker_corrects_it(
    flow: Flow, said: str, instead: str
) -> None:
    start, end = _with_other(flow)
    apart = OTHER if said.startswith("|") else "none"
    slip = flow.check_return(start, end, flow.obedient(start, end), unrelated=apart)
    flow.session.dispatch("checker-1", "general-purpose")
    flow.session.answer("checker-1", slip.replace(said, instead))

    def resolve():
        return flow.resolve(findings=_fixed(flow))

    refused = _refused(flow, resolve, SAYS["unclear"], "Send checker-1 back", "--abandoned")
    assert "fresh checker" not in refused
    _check(flow, "checker-2", start, end)
    assert "checker-2" not in _refused(flow, resolve, SAYS["unclear"], "checker-1")
    flow.session.resume("checker-1", "correct it")
    _answer(flow, "checker-1", start, end)
    _ok(resolve())


# --- "unrelated" in any form (spec 2026-12-batch-review-unrelated) -------------------------


def _wrote(flow: Flow, agent: str, *lines: str, closed: bool = True, resume: bool = False) -> None:
    """`agent` returns a fix-check block of `lines`, as it wrote them."""
    if resume:
        flow.session.resume(agent, "correct it")
    else:
        flow.session.dispatch(agent, "general-purpose")
    end = "```\n" if closed else ""
    body = "\n".join(lines).format(first=flow.first)
    flow.session.answer(
        agent, f"Checked.\n\n```fix-check\n{body}\n{end}\n```review-findings\nnone\n```\n"
    )


def _accepts(flow: Flow, agent: str, start: str, end: str, *, resume: bool = False) -> None:
    """A valid answer that gives every changed file to the finding."""
    _wrote(flow, agent, f"from: {start}", f"to: {end}", f"{{first}} | fixed | {FIX}, {OTHER}",
           "unrelated: none", resume=resume)  # fmt: skip


ACCEPTANCE = "docs/acceptance/x.yaml"
WARNINGS = {
    "a field": ["{first} | fixed | src/fix.py, src/other.py (unrelated)", "unrelated: none"],
    "a key with more words": ["{first} | fixed | src/fix.py", "unrelated files: src/other.py"],
    "a dash": ["{first} | fixed | src/fix.py", "unrelated - src/other.py"],
    "prose after none": [
        "{first} | fixed | src/fix.py", "unrelated: none", "src/other.py is unrelated",
    ],
    "capitals": ["{first} | fixed | src/fix.py", "UNRELATED: src/other.py"],
    "inline backticks": [
        "{first} | fixed | src/fix.py", "see ```git diff``` src/other.py is unrelated",
        "unrelated: none",
    ],
    "leading backticks": [
        "{first} | fixed | src/fix.py", "unrelated: none", "```src/other.py``` is unrelated",
    ],
    "a reason after a bar": [
        "{first} | fixed | src/fix.py", "unrelated:", "- src/other.py | a new flag",
    ],
    "a bold path and a bar": [
        "{first} | fixed | src/fix.py", "unrelated:", "- **src/other.py** | a new flag",
    ],
    "a number": ["{first} | fixed | src/fix.py", "unrelated: src/other.py sets it to 1000000"],
    "a date": ["{first} | fixed | src/fix.py", "unrelated files: src/other.py (dated 20261228)"],
    "a bar without a dash": [
        "{first} | fixed | src/fix.py", "unrelated: none", "src/other.py | open | a new flag",
    ],
    "own file and another": [
        "{first} | done | src/fix.py", f"unrelated: {ACCEPTANCE} and src/other.py",
    ],
    "own file, then a bar": [
        "{first} | done | src/fix.py", "unrelated:", f"- {ACCEPTANCE}", "- src/other.py | a flag",
    ],
    "a list in a malformed block": [
        "{first} | done | src/fix.py", "unrelated:", "- src/other.py",
    ],
    "capitals in prose": [
        "{first} | fixed | src/fix.py", "unrelated: none", "src/other.py is Unrelated",
    ],
    "a dated path": ["{first} | fixed | src/fix.py", "unrelated: db/20261228_add.py"],
}  # fmt: skip


BADLY = ("no to:", "to: HEAD", "six")


def _commits(start: str, end: str, form: str) -> list[str]:
    to = {"no to:": [], "to: HEAD": ["to: HEAD"], "six": [f"to: {end[:6]}"]}
    return [f"from: {start}", *to.get(form, [f"to: {end}"])]


@pytest.mark.parametrize(
    ("form", "commits"),
    [*((w, "") for w in WARNINGS if w not in ("a dated path", "a number")),
     *((w, c) for w in ("a field", "a dated path", "a number", "a date") for c in BADLY)],
)  # fmt: skip
def test_a_warning_in_any_form_holds_the_round(phase: Flow, form: str, commits: str) -> None:
    start, end = _opened(phase, {FIX: "1\n", OTHER: "retry = 1\n", ACCEPTANCE: "x: 1\n"})
    _wrote(phase, "checker-1", *_commits(start, end, commits), *WARNINGS[form])
    _accepts(phase, "checker-2", start, end)
    said = [line for line in WARNINGS[form] if line != "unrelated: none"]
    quoted = said[-1].format(first=phase.first)
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    _refused(phase, resolve, SAYS["unclear"], "checker-1", quoted)
    commit(phase.repo, {FIX: "2\n"})
    _refused(phase, lambda: phase.fix_check(phase.first), SAYS["unclear"], quoted)


def test_a_wider_round_does_not_release_a_held_warning(phase: Flow) -> None:
    phase.review("reviewer-1", f"{phase.first} | in | x", f"{_second(phase)} | in | y")
    start = phase.issue().product_head
    end = commit(phase.repo, {FIX: "1\n", OTHER: "retry = 1\n"})
    _ok(phase.fix_check(phase.first))
    _wrote(phase, "checker-1", f"from: {start}", f"to: {end}", *WARNINGS["a dash"])
    both = f"{phase.first},{_second(phase)}"
    said = _refused(phase, lambda: phase.fix_check(both), SAYS["unclear"], "--abandoned")
    assert both not in said


@pytest.mark.parametrize("then", ["another warns", "it slips"])
def test_a_wider_round_replaces_a_void_one_but_no_other_checkers_warning(
    phase: Flow, then: str
) -> None:
    phase.review("reviewer-1", f"{phase.first} | in | x", f"{_second(phase)} | in | y")
    start = phase.issue().product_head
    end = commit(phase.repo, {FIX: "1\n", OTHER: "retry = 1\n"})
    _ok(phase.fix_check(phase.first))
    _check(phase, "checker-1", start, end, f"{phase.first} | fixed | {FIX}", unrelated=OTHER)
    both = f"{phase.first},{_second(phase)}"
    if then == "it slips":
        _wrote(phase, "checker-1", *_slip("malformed", start, end), resume=True)
        _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), SAYS["void"], both)
        _ok(phase.fix_check(both))
    else:
        _wrote(phase, "checker-2", f"from: {start}", f"to: {end}", *WARNINGS["a dash"])
        assert both not in _refused(phase, lambda: phase.fix_check(both), SAYS["void"])


def test_a_forgotten_file_does_not_take_a_warning_back(phase: Flow) -> None:
    start, end = _with_other(phase)
    head = (f"from: {start}", f"to: {end}")
    _wrote(phase, "checker-1", *head, *WARNINGS["a key with more words"])
    _wrote(phase, "checker-1", *head, f"{{first}} | fixed | {FIX}", "unrelated: none", resume=True)
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    forgot = f"its newer answer does not take that back: changed paths given to no finding: {OTHER}"
    _refused(phase, resolve, SAYS["unclear"], forgot)
    _wrote(phase, "checker-1", *_slip("malformed", start, end), resume=True)
    _accepts(phase, "checker-2", start, end)
    _refused(phase, resolve, SAYS["unclear"], "checker-1")


@pytest.mark.parametrize(
    "commits",
    [
        ["from: {start}", "to: {other}"],
        ["from: {start}", "to: origin/{other}"],
        ["from: {start}", "to: main..{other}"],
        *(["commits: " + given] for given in ("{other}", "{start}^..{other}", "main..{other}")),
        ["checked {start}..{other}"],
    ],
)
def test_a_warning_about_another_commit_is_about_that_one(phase: Flow, commits: list[str]) -> None:
    start, end = _with_other(phase)
    head = [line.format(start=start, other=ELSEWHERE) for line in commits]
    _wrote(phase, "checker-1", *head, *WARNINGS["a field"])
    _accepts(phase, "checker-2", start, end)
    _ok(phase.resolve(findings=_fixed(phase)))


SLIPS = {
    "malformed": ["to: {end}", "{first} | still open | src/fix.py", "unrelated: none"],
    "another commit": ["to: {start}", "{first} | fixed | src/fix.py", "unrelated: none"],
}  # fmt: skip
ELSEWHERE = "1234567890ab"
"""A commit that is not the round's."""


def _slip(slip: str, start: str, end: str) -> list[str]:
    lines = [line.format(start=start, end=end, first="{first}") for line in SLIPS[slip]]
    return [f"from: {start}", *lines]


@pytest.mark.parametrize("slip", list(SLIPS))
@pytest.mark.parametrize("warned", ["held", "voided"])
def test_a_warning_stands_until_its_checker_answers_validly(
    phase: Flow, warned: str, slip: str
) -> None:
    start, end = _with_other(phase)
    said = "unrelated files: src/other.py" if warned == "held" else f"unrelated: {OTHER}"
    state = SAYS["unclear"] if warned == "held" else SAYS["void"]
    _wrote(phase, "checker-1", f"from: {start}", f"to: {end}", f"{{first}} | fixed | {FIX}", said)
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    _refused(phase, resolve, state, said)
    _wrote(phase, "checker-1", *_slip(slip, start, end), resume=True)
    newer = "still open" if slip == "malformed" else f"{start[:12]}..{start[:12]}"
    _refused(phase, resolve, state, said, "its newer answer", newer)
    _accepts(phase, "checker-2", start, end)
    _refused(phase, resolve, state, said)
    if warned == "held":  # it names the file this time: that voids
        _wrote(phase, "checker-1", f"from: {start}", f"to: {end}", f"{{first}} | fixed | {FIX}",
               f"unrelated: {OTHER}", resume=True)  # fmt: skip
        _refused(phase, resolve, SAYS["void"], f"calls changes unrelated: {OTHER}")
    _accepts(phase, "checker-1", start, end, resume=True)
    _ok(resolve())


@pytest.mark.parametrize("name", ["_none", "None"])
@pytest.mark.parametrize("form", ["unrelated: {name}", "unrelated:\n- {name}"])
def test_a_changed_file_named_like_none_is_a_warning(phase: Flow, name: str, form: str) -> None:
    start, end = _opened(phase, {FIX: "1\n", name: "1\n"})
    head = (f"from: {start}", f"to: {end}")
    said = form.format(name=name)
    _wrote(phase, "checker-1", *head, f"{{first}} | done | {FIX}", said)
    _wrote(phase, "checker-2", *head, f'{{first}} | fixed | {FIX}, "{name}"', "unrelated: none")
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    _refused(phase, resolve, SAYS["unclear"], "checker-1", said.replace("\n", " "))
    phase.session.resume("checker-1", "correct it")
    line = f'{phase.first} | fixed | {FIX}, "{name}"'
    phase.session.answer("checker-1", phase.check_return(start, end, [line]))
    _ok(resolve())


@pytest.mark.parametrize("form", ["unrelated: none", "unrelated:\n- none"])
def test_a_plain_none_stays_one_beside_a_file_named_like_it(phase: Flow, form: str) -> None:
    start, end = _opened(phase, {FIX: "1\n", "_none": "1\n"})
    head = (f"from: {start}", f"to: {end}")
    _wrote(phase, "checker-1", *head, f"{{first}} | done | {FIX}", form)
    _wrote(phase, "checker-2", *head, f'{{first}} | fixed | {FIX}, "_none"', form)
    _ok(phase.resolve(findings=_fixed(phase)))


@pytest.mark.parametrize("where", ["never closed", "opening line", "closing line"])
def test_a_warning_beside_a_fence_holds_the_round(phase: Flow, where: str) -> None:
    start, end = _with_other(phase)
    said = "src/other.py is unrelated"
    opening, inside, closing = {
        "never closed": ("", f"\n{said}", ""),
        "opening line": (f" {said}", "", "```\n"),
        "closing line": ("", "", f"``` {said}\n"),
    }[where]
    block = f"from: {start}\nto: {end}\n{phase.first} | fixed | {FIX}\nunrelated: none{inside}"
    phase.session.dispatch("checker-1", "general-purpose")
    phase.session.answer(
        "checker-1",
        f"Checked.\n\n```fix-check{opening}\n{block}\n{closing}\n```review-findings\nnone\n```\n",
    )
    _accepts(phase, "checker-2", start, end)
    _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), SAYS["unclear"], said)


@pytest.mark.parametrize(
    "line", ["unrelated: none\nsrc/other.py is unrelated", f"unrelated: {OTHER}"]
)
def test_a_warning_counts_whichever_checker_gives_it(phase: Flow, line: str) -> None:
    start, end = _with_other(phase)
    _accepts(phase, "checker-1", start, end)
    _wrote(phase, "checker-2", f"from: {start}", f"to: {end}", f"{{first}} | fixed | {FIX}", line)
    state = SAYS["unclear"] if "none" in line else SAYS["void"]
    said = _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), state, "checker-2: ")
    assert "checker-1: " not in said


@pytest.mark.parametrize("who", ["an executor", "an agent sent before the review"])
def test_a_warning_from_an_agent_that_may_not_check_holds_nothing(phase: Flow, who: str) -> None:
    if who != "an executor":
        phase.session.dispatch("other-1", "general-purpose")
        phase.session.answer("other-1", "Done.")
    start, end = _with_other(phase)
    if who == "an executor":
        phase.session.dispatch("other-1", "super-fr:fr-phase-executor")
        phase.session.answer("other-1", "Done.")
    _wrote(phase, "other-1", f"from: {start}", *WARNINGS["a field"], resume=True)
    _accepts(phase, "checker-1", start, end)
    _ok(phase.resolve(findings=_fixed(phase)))


@pytest.mark.parametrize("line", [f"unrelated: {OTHER}", "unrelated files: src/other.py"])
def test_a_commit_range_in_a_warning_does_not_undo_it(phase: Flow, line: str) -> None:
    """The warning names the round's commits, and one more beside them."""
    start, end = _with_other(phase)
    _wrote(phase, "checker-1", f"from: {start}", f"to: {end}", f"{{first}} | fixed | {FIX}",
           f"{line} came with 1234567..89abcde")  # fmt: skip
    _wrote(phase, "checker-1", f"from: {start}", f"to: {ELSEWHERE}", f"{{first}} | fixed | {FIX}",
           "unrelated: none", resume=True)  # fmt: skip
    _accepts(phase, "checker-2", start, end)
    state = SAYS["unclear"] if "files" in line else SAYS["void"]
    _refused(phase, lambda: phase.resolve(findings=_fixed(phase)), state, "checker-1")


@pytest.mark.parametrize(
    ("form", "ways"),
    [
        ("a dash", (SAYS["unclear"], "its last valid one")),
        ("voided", (SAYS["void"], "its last valid answer")),
    ],
)
def test_a_warning_is_released_by_taking_the_change_back(
    phase: Flow, form: str, ways: tuple[str, str]
) -> None:
    start, end = _with_other(phase)
    lines = WARNINGS.get(form, [f"{{first}} | fixed | {FIX}", f"unrelated: {OTHER}"])
    _wrote(phase, "checker-1", f"from: {start}", f"to: {end}", *lines)
    _wrote(phase, "checker-1", *_slip("malformed", start, end), resume=True)
    _refused(phase, phase.resolve, *ways, "ake the whole change back", "--abandoned")
    commit(phase.repo, {FIX: None, OTHER: None}, "undo")
    _ok(phase.resolve(findings=((phase.first, "in", "refuted"),)))


def test_an_earlier_valid_answer_changes_nothing_about_a_newer_one(phase: Flow) -> None:
    start, end = _with_other(phase)
    _accepts(phase, "checker-1", start, end)
    _wrote(phase, "checker-1", f"from: {start}", f"to: {start}", f"{{first}} | fixed | {FIX}",
           "unrelated: none", resume=True)  # fmt: skip
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    _refused(phase, resolve, SAYS["unanswered"], "about another commit")


UNRELATED_FILE = "src/unrelated.py"
SPACED = "src/my unrelated file.py"
OWN = "docs/acceptance/unrelated.yaml"


@pytest.mark.parametrize(
    ("files", "lines"),
    [
        *(({}, ["unrelated: " + none]) for none in ("none", "None", "`none`", "NONE.", "")),
        ({}, ["- unrelated: none"]),
        ({}, ["**unrelated:** none"]),
        (
            {UNRELATED_FILE: "1\n"},
            [f"{{first}} | still open | {UNRELATED_FILE}", "unrelated: none"],
        ),
        *(
            ({UNRELATED_FILE: "1\n"}, [f"note | {named}", "unrelated: none"])
            for named in (f"./{UNRELATED_FILE}", f"{UNRELATED_FILE}.", f"`{UNRELATED_FILE}`")
        ),
        *(
            ({}, ["unrelated: none", line])
            for line in (
                f"{{first}} | wide open | {FIX}",
                f"| {{first}} | fixed | {FIX} |",
                f"**{{first}}** | done | {FIX}",
                "note | all files belong to {first}",
            )
        ),
        ({}, ["unrelated:", f"p1-r9 | fixed | {FIX}"]),
        ({SPACED: "1\n"}, [f'{{first}} | still open | "{SPACED}"', "unrelated: none"]),
        ({"src/Unrelated.py": "1\n"}, ["note | src/Unrelated.py", "unrelated: none"]),
        ({OWN: "1\n"}, [f"note: {OWN} is fr's", "unrelated: none"]),
        ({OWN: "1\n"}, [f"unrelated: {OWN}"]),
    ],
)
def test_a_slip_that_never_warns_stays_curable_by_a_fresh_checker(
    phase: Flow, files: dict[str, str], lines: list[str]
) -> None:
    start, end = _opened(phase, {FIX: "1\n", **files})
    slip = f"{{first}} | still open | {FIX}"
    _wrote(phase, "checker-1", f"from: {start}", f"to: {end}", slip, *lines)
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    _refused(phase, resolve, SAYS["malformed"], "checker-1")
    _check(phase, "checker-2", start, end)
    _ok(resolve())


def test_an_unclosed_block_does_not_take_in_the_findings_after_it(phase: Flow) -> None:
    start, end = _opened(phase)
    phase.session.dispatch("checker-1", "general-purpose")
    block = (
        f"```fix-check\nfrom: {start}\nto: {end}\n{phase.first} | fixed | {FIX}\nunrelated: none"
    )
    rows = f"```review-findings\n{_second(phase)} | in | an unrelated race\n```\n"
    phase.session.answer("checker-1", f"Checked.\n\n{block}\n\n{rows}")
    resolve = lambda: phase.resolve(findings=_fixed(phase, (_second(phase), "in", "refuted")))  # noqa: E731
    _refused(phase, resolve, SAYS["malformed"], "not a closed")
    _check(phase, "checker-2", start, end)
    _ok(resolve())


@pytest.mark.parametrize(
    ("files", "line"),
    [
        ({UNRELATED_FILE: "1\n"}, f"{UNRELATED_FILE} is unrelated"),
        ({"unrelated": "1\n"}, "{first} | still open | src/fix.py, unrelated"),
        ({"a": "1\n"}, "a is unrelated"),
        ({UNRELATED_FILE: "1\n"}, "note | src/unrelated.pyx"),
        ({SPACED: "1\n"}, f"note | {SPACED}"),
        *(
            ({name: "1\n"}, f"src/other.py {name}")
            for name in ("unrelated files", "is unrelated", "unrelated.")
        ),
    ],
)
def test_a_path_with_the_word_hides_no_warning(
    phase: Flow, files: dict[str, str], line: str
) -> None:
    start, end = _opened(phase, {FIX: "1\n", **files})
    _wrote(phase, "checker-1", f"from: {start}", f"to: {end}", f"{{first}} | fixed | {FIX}",
           "unrelated: none", line)  # fmt: skip
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    _refused(phase, resolve, SAYS["unclear"], line.format(first=phase.first))
    _check(phase, "checker-2", start, end)
    _refused(phase, resolve, SAYS["unclear"], "checker-1")


WHERE_THE_WORD_GOES = (
    'The word "unrelated" belongs only on the `unrelated:` line: anywhere else in the block it '
    "holds the round."
)


def test_the_brief_and_a_held_round_say_where_the_word_belongs(phase: Flow) -> None:
    start, end = _with_other(phase)
    assert WHERE_THE_WORD_GOES in _ok(phase.fix_check(phase.first))
    _wrote(phase, "checker-1", f"from: {start}", f"to: {end}", *WARNINGS["a dash"])
    resolve = lambda: phase.resolve(findings=_fixed(phase))  # noqa: E731
    _refused(phase, resolve, SAYS["unclear"], WHERE_THE_WORD_GOES, "its last valid one")


def test_an_incomplete_answer_is_not_held_against_a_whole_one(flow: Flow) -> None:
    second = _second(flow)
    flow.review("reviewer-1", f"{flow.first} | in | a", f"{second} | in | b")
    start = flow.issue().product_head
    end = commit(flow.repo, {FIX: "1\n", "src/other.py": "1\n"})
    _ok(flow.fix_check(flow.first, second))
    _check(flow, "checker-1", start, end, f"{flow.first} | fixed | {FIX}")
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
        f"send checker-2 back to give its whole answer again, its own finding in the same words "
        f"under {free}",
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
