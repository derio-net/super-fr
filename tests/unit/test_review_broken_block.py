"""A findings block of a fix checker that fr cannot parse is named as soon as it stands, while
its agent can still correct it (spec 2026-12-batch-review-convergence R3, R5): before a further
round over the same commits opens, whose answer a correction would be taken for."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.unit.review_flows import KINDS, Flow, commit, git, held
from tests.unit.test_fix_check_answers import FIX, _check, _ok, _refused, _second
from tests.unit.test_review_limit import _next_second
from tests.unit.test_review_lineage import _third
from tests.unit.test_review_reissue_matrix import _named_commands_work

pytestmark = pytest.mark.own_artifacts

SLIP = "nothing to add"


@pytest.fixture(params=[*KINDS, "quiet"])
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    kind = "debug" if request.param == "quiet" else request.param
    return held(kind, tmp_path, monkeypatch, quiet=request.param == "quiet")


def _range(flow: Flow) -> tuple[str, str]:
    results = flow.issue().pending_round.results
    return results["from"], results["to"]


def _both(flow: Flow) -> tuple[tuple[str, str, str], ...]:
    return ((flow.first, "in", "fixed"), (_second(flow), "in", "fixed"))


def _slipped(flow: Flow, *, void: bool, new: str = SLIP, late: str = "") -> dict:
    """One commit fixes both findings, the round names the first, and its checker's findings
    block is `new`: the arguments of that checker's answer, to give it once more. `late`: what
    another reviewer returns while the round is open."""
    flow.review("reviewer-1", f"{flow.first} | in | a", f"{_second(flow)} | in | b")
    commit(flow.repo, {FIX: "1\n", "src/b.py": "b\n"})
    _ok(flow.fix_check(flow.first))
    start, end = _range(flow)
    files = FIX if void else f"{FIX}, src/b.py"
    said = {
        "start": start, "end": end, "lines": [f"{flow.first} | fixed | {files}"],
        "unrelated": "src/b.py" if void else "none",
    }  # fmt: skip
    if late:
        flow.review("reviewer-2", late)
        _next_second()
    flow.session.dispatch("checker-1", "general-purpose")
    flow.session.answer("checker-1", flow.check_return(**said, new=new))
    return said


def _whole_round(flow: Flow, agent: str) -> None:
    lines = [f"{flow.first} | fixed | {FIX}", f"{_second(flow)} | fixed | src/b.py"]
    flow.session.dispatch(agent, "general-purpose")
    flow.session.answer(agent, flow.check_return(*_range(flow), lines))


@pytest.mark.parametrize("void", [False, True])
def test_a_checkers_slip_is_named_and_corrected_before_the_next_round(
    flow: Flow, void: bool
) -> None:
    first, second = flow.first, _second(flow)
    said = _slipped(flow, void=void)
    _refused(flow, lambda: flow.resolve(findings=_both(flow)), SLIP, "Send checker-1 back")
    # A void round starts anew at HEAD, which fr's own commit moved unless it is on another branch.
    same = not void or git(flow.repo, "rev-parse", "HEAD").strip() == said["end"]
    if same:
        _refused(flow, lambda: flow.fix_check(first, second), SLIP, "Send checker-1 back")
    flow.session.resume("checker-1", "give your whole answer again")
    flow.session.answer("checker-1", flow.check_return(**said))
    if not void:
        left = _refused(flow, lambda: flow.resolve(findings=_both(flow)), f"{second} recorded")
        assert "checker-1" not in left
    _ok(flow.fix_check(first, second))
    _whole_round(flow, "checker-2")
    _ok(flow.resolve(findings=_both(flow)))
    assert flow.issue().answered_rounds[-1][1].results["checker"] == "checker-2"


@pytest.mark.parametrize("void", [False, True])
def test_the_way_named_works_when_the_checker_cannot_be_resumed(
    flow: Flow, void: bool, tmp_path: Path
) -> None:
    _slipped(flow, void=void)
    said = _refused(flow, lambda: flow.resolve(findings=_both(flow)), "cannot be resumed")
    # A quiet run's files are in another worktree, and a void round also names the check to open
    # once the block is corrected.
    if not void and (flow.repo / "docs").is_dir():
        _named_commands_work(flow, said, tmp_path)
    _next_second()
    _ok(flow.advance("--redispatch"))
    kept = [e for e in flow.journal() if e.kind == "finding" and SLIP in e.body]
    assert [e.state for e in kept] == ["open"]


@pytest.mark.parametrize("who", ["fresh", "same"])
def test_a_block_that_can_no_longer_be_corrected_sends_nobody_back(
    flow: Flow, who: str, monkeypatch
) -> None:
    """A later round over the same commits is open already: an fr before this rule opened it, or
    the session that holds the block could not be read then."""
    _slipped(flow, void=False)
    with monkeypatch.context() as older:
        older.setattr("fr.run.fix_check.uncorrected", lambda *a, **k: [])
        _ok(flow.fix_check(flow.first, _second(flow)))
    if who == "same":
        flow.session.resume("checker-1", "round 2")
        lines = [f"{flow.first} | fixed | {FIX}", f"{_second(flow)} | fixed | src/b.py"]
        flow.session.answer("checker-1", flow.check_return(*_range(flow), lines))
    else:
        _whole_round(flow, "checker-2")
    said = _refused(flow, lambda: flow.resolve(findings=_both(flow)), SLIP, "--redispatch")
    assert "back to give" not in said
    _next_second()
    _ok(flow.advance("--redispatch"))
    assert [e.state for e in flow.journal() if SLIP in e.body] == ["open"]


def test_an_id_used_twice_is_settled_before_the_next_round_too(flow: Flow) -> None:
    """The checker returns its finding again as an answer to its own round."""
    first, second, third = flow.first, _second(flow), _third(flow)
    late = f"{third} | in | the retry is lost"
    said = _slipped(flow, void=False, new=f"{third} | in | the cache never expires", late=late)
    _refused(flow, lambda: flow.fix_check(first, second), "send checker-1 back", third)
    fourth = third.replace("r3", "r4")
    flow.session.resume("checker-1", "return it under another id")
    again = f"{fourth} | in | the cache never expires"
    flow.session.answer("checker-1", flow.check_return(**said, new=again))
    _ok(flow.fix_check(first, second))
