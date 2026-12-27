"""What a refusal of returned findings asks for is accepted once it is done (spec
2026-12-batch-review-convergence R13 to R16), on the phase review, the lens review and
fr-debugging's review: each test does what the refusal says and goes on to the resolve."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.unit.review_flows import KINDS, Flow, commit, held
from tests.unit.test_fix_check_answers import FIX, _check, _ok, _refused, _second
from tests.unit.test_review_limit import _next_second
from tests.unit.test_review_lineage import _abandon, _third

pytestmark = pytest.mark.own_artifacts

LOGGED = "the token is logged"
RETRY = "the retry is lost"


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


def _reissued(flow: Flow) -> None:
    """The first review returned one finding; it was abandoned and issued again."""
    flow.review("reviewer-1", f"{flow.first} | in | {LOGGED}")
    _next_second()
    flow.abandon()
    _next_second()
    _ok(flow.advance())
    _next_second()


def _again(flow: Flow, agent: str, *rows: str, prior: str = "") -> None:
    """`agent` is sent back, and gives its whole answer again."""
    block = f"```prior-findings\n{prior}\n```\n" if prior else ""
    flow.session.resume(agent, "give your whole answer again")
    flow.session.answer(agent, flow.reviewer_return(*rows) + block)


def _free(said: str, fid: str, agent: str) -> str:
    """The id the refusal names for `agent`'s finding `fid`."""
    found = re.search(rf"{fid} [^:]*: send {agent} back [^:]*? under (\S+), the next free id", said)
    assert found, said
    return found[1]


def _kept(flow: Flow) -> dict[str, str]:
    return {e.id: e.title for e in flow.journal() if e.kind == "finding" and not e.resolves}


# --- an earlier finding's id, used again ----------------------------------------------------


@pytest.mark.parametrize("come_back", [True, False])
def test_a_reused_id_corrected_as_asked_resolves(flow: Flow, come_back: bool) -> None:
    _reissued(flow)
    first, words = flow.first, LOGGED if come_back else RETRY
    flow.review("reviewer-2", f"{first} | in | {words}")
    said = _refused(flow, lambda: flow.resolve(reviewer="reviewer-2"), "never used twice")
    new = _free(said, first, "reviewer-2")
    assert new == _second(flow)
    if come_back:
        _again(flow, "reviewer-2", f"{new} | in | {words} (same as {first})")
        how = {"same_as": {new: first}}
    else:
        _again(flow, "reviewer-2", f"{new} | in | {words}", prior=f"{first} | fixed | gone")
        how = {"fixed": (first,)}
    _ok(flow.resolve(findings=((new, "in", "refuted"),), reviewer="reviewer-2", **how))


def test_a_reused_id_corrected_as_asked_goes_through_a_fix_check(flow: Flow) -> None:
    _reissued(flow)
    first = flow.first
    flow.review("reviewer-2", f"{first} | in | {LOGGED}")
    start, end = flow.issue().product_head, commit(flow.repo, {FIX: "1\n"})
    said = _refused(flow, lambda: flow.fix_check(first), "never used twice")
    new = _free(said, first, "reviewer-2")
    _again(flow, "reviewer-2", f"{new} | in | {LOGGED} (same as {first})")
    _ok(flow.fix_check(new))
    _check(flow, "checker-1", start, end)
    linked = {new: first}
    _ok(flow.resolve(findings=((new, "in", "fixed"),), reviewer="reviewer-2", same_as=linked))


@pytest.mark.parametrize("way", ["claim", "redispatch"])
@pytest.mark.parametrize("words", [LOGGED, RETRY])
def test_an_abandon_after_the_correction_keeps_the_defect_once(
    flow: Flow, way: str, words: str
) -> None:
    from fr.journal.model import open_finding_ids

    _reissued(flow)
    first = flow.first
    flow.review("reviewer-2", f"{first} | in | {words}")
    said = _refused(flow, lambda: flow.resolve(reviewer="reviewer-2"), "never used twice")
    new = _free(said, first, "reviewer-2")
    link = f" (same as {first})" if words == LOGGED else ""
    _again(flow, "reviewer-2", f"{new} | in | {words}{link}")
    _next_second()
    _abandon(flow, way)
    assert _kept(flow) == {first: LOGGED, new: f"{words}{link}"}
    assert open_finding_ids(flow.journal()) == ([new] if link else [first, new])


def test_a_reused_ids_finding_the_newest_answer_drops_is_still_asked_for(flow: Flow) -> None:
    _reissued(flow)
    first, second = flow.first, _second(flow)
    flow.review("reviewer-2", f"{first} | in | {RETRY}")
    prior = f"{first} | fixed | gone"
    for rows in ([], [f"{second} | in | the cache never expires"]):
        _again(flow, "reviewer-2", *rows, prior=prior)
        findings = tuple((second, "in", "refuted") for _ in rows)
        said = _refused(
            flow,
            lambda f=findings: flow.resolve(findings=f, reviewer="reviewer-2", fixed=(first,)),
            f"{first} is the id of an earlier finding", RETRY,
        )  # fmt: skip
    _again(
        flow, "reviewer-2", f"{second} | in | the cache never expires",
        f"{_free(said, first, 'reviewer-2')} | in | {RETRY}", prior=prior,
    )  # fmt: skip
    findings = ((second, "in", "refuted"), (_third(flow), "in", "refuted"))
    _ok(flow.resolve(findings=findings, reviewer="reviewer-2", fixed=(first,)))


def test_two_reviewers_that_reuse_one_id_get_an_id_each(tmp_path: Path, monkeypatch) -> None:
    flow = held("phase", tmp_path, monkeypatch)
    _reissued(flow)
    first = flow.first
    flow.review("reviewer-2", f"{first} | in | {RETRY}")
    _next_second()
    flow.review("reviewer-3", f"{first} | in | the cache never expires")
    said = _refused(flow, lambda: flow.resolve(reviewer="reviewer-2"), "never used twice")
    two, three = _free(said, first, "reviewer-2"), _free(said, first, "reviewer-3")
    assert {two, three} == {_second(flow), _third(flow)}
    _again(flow, "reviewer-2", f"{two} | in | {RETRY}", prior=f"{first} | fixed | gone")
    _again(flow, "reviewer-3", f"{three} | in | the cache never expires")
    findings = ((two, "in", "refuted"), (three, "in", "refuted"))
    _ok(flow.resolve(findings=findings, reviewer="reviewer-2", fixed=(first,)))


# --- the neighbouring refusals ------------------------------------------------------------------

CASES = (
    "one id, two agents", "wrong scope", "broken block", "unanswered: fixed",
    "unanswered: fixed, that block alone", "unanswered: still there", "both: fixed",
    "both: still there", "link not returned", "link left out", "link to nothing",
    "link to itself", "prior names nothing", "broken prior line",
)  # fmt: skip


@pytest.mark.parametrize("case", CASES)
def test_what_a_refusal_of_returned_findings_asks_for_is_accepted(flow: Flow, case: str) -> None:
    """Each case: a wrong return or record, its refusal, what that says to do, and a resolve
    that passes."""
    first, second, third = flow.first, _second(flow), _third(flow)
    fixed, still = f"{first} | fixed | gone", f"{second} | in | still logged (same as {first})"
    linked = {
        "findings": ((second, "in", "refuted"),),
        "same_as": {second: first},
        "reviewer": "reviewer-2",
    }
    prior = {"fixed": (first,), "reviewer": "reviewer-2"}

    if case == "one id, two agents":
        if flow.kind == "lens":
            _clash_in_a_lens_review(flow)
            return
        flow.review("reviewer-1", f"{first} | in | {LOGGED}")
        _next_second()
        flow.review("reviewer-2", f"{first} | in | {RETRY}")
        one = ((first, "in", "refuted"),)
        said = _refused(flow, lambda: flow.resolve(findings=one), "returned by both")
        assert _free(said, first, "reviewer-2") == second
        _again(flow, "reviewer-2", f"{second} | in | {RETRY}")
        _ok(flow.resolve(findings=(*one, (second, "in", "refuted"))))
        return
    if case == "wrong scope":
        flow.review("reviewer-1", f"{first} | in | {LOGGED}")
        wrong = ((first, "out", "out-of-scope"),)
        _refused(flow, lambda: flow.resolve(findings=wrong), "keep the reviewer's tag")
        _ok(flow.resolve(findings=((first, "in", "refuted"),)))
        return
    if case == "broken block":
        flow.review("reviewer-1", f"{first} | in-scope | {LOGGED}")
        _refused(flow, lambda: flow.resolve(), "in-scope")
        _again(flow, "reviewer-1", f"{first} | in | {LOGGED}")
        _ok(flow.resolve(findings=((first, "in", "refuted"),)))
        return

    _reissued(flow)

    def refused(expected: str, *rows: str, prior: str = "", **record) -> str:
        block = f"```prior-findings\n{prior}\n```\n" if prior else ""
        flow.session.dispatch("reviewer-2", "general-purpose")
        flow.session.answer("reviewer-2", flow.reviewer_return(*rows) + block)
        given = {"reviewer": "reviewer-2", **record}
        return _refused(flow, lambda: flow.resolve(**given), expected)

    if case.startswith("unanswered"):
        refused("no reviewer answered it")
        if case.endswith("alone"):
            flow.session.resume("reviewer-2", "answer the earlier finding")
            flow.session.answer("reviewer-2", f"```prior-findings\n{fixed}\n```\n")
        elif case.endswith("fixed"):
            _again(flow, "reviewer-2", prior=fixed)
        else:
            _again(flow, "reviewer-2", still)
        _ok(flow.resolve(**(linked if case.endswith("there") else prior)))
    elif case.startswith("both"):
        refused("both fixed and come back", still, prior=fixed, **linked)
        if case.endswith("fixed"):
            _again(flow, "reviewer-2", prior=fixed)
            _ok(flow.resolve(**prior))
        else:
            _again(flow, "reviewer-2", still)
            _ok(flow.resolve(**linked))
    elif case == "link not returned":
        refused("keep the reviewer's words", f"{second} | in | {RETRY}", prior=fixed, **linked)
        _ok(flow.resolve(**{**linked, "same_as": {}, "fixed": (first,)}))
    elif case == "link left out":
        refused(f"`same_as: {first}`", still, **{**linked, "same_as": {}})
        _ok(flow.resolve(**linked))
    elif case in ("link to nothing", "link to itself"):
        old = second if case.endswith("itself") else first.replace("r1", "r9")
        said = refused("no such link", f"{second} | in | still logged (same as {old})", **linked)
        assert f"send reviewer-2 back to give its whole answer again, {second} " in said
        _again(flow, "reviewer-2", still)
        _ok(flow.resolve(**linked))
    elif case == "prior names nothing":
        said = refused(
            "no earlier finding of this review", prior=f"{third} | fixed | gone\n{fixed}", **prior
        )
        assert "back to give its whole answer again without that line" in said
        _again(flow, "reviewer-2", prior=fixed)
        _ok(flow.resolve(**prior))
    else:
        refused("is not `<id> | fixed | <evidence>`", prior=f"{first} | gone", **prior)
        flow.session.resume("reviewer-2", "that line again")
        flow.session.answer("reviewer-2", f"```prior-findings\n{fixed}\n```\n")
        _ok(flow.resolve(**prior))


def _clash_in_a_lens_review(flow: Flow) -> None:
    """There each lens has its own ids, so a clash is a checker's."""
    first, second, third = flow.first, _second(flow), _third(flow)
    flow.review("reviewer-1", f"{first} | in | {LOGGED}")
    start, end = flow.issue().product_head, commit(flow.repo, {FIX: "1\n"})
    _ok(flow.fix_check(first))
    flow.review("reviewer-2", f"{second} | in | {RETRY}")
    _next_second()
    _check(flow, "checker-1", start, end, new=f"{second} | in | the cache never expires")
    findings = ((first, "in", "fixed"), (second, "in", "refuted"))
    said = _refused(flow, lambda: flow.resolve(findings=findings), "returned by both")
    assert _free(said, second, "checker-1") == third
    flow.session.resume("checker-1", "give your whole answer again")
    lines = flow.obedient(start, end)
    new = f"{third} | in | the cache never expires"
    flow.session.answer("checker-1", flow.check_return(start, end, lines, new=new))
    _ok(flow.resolve(findings=(*findings, (third, "in", "refuted"))))


@pytest.mark.parametrize("block", ["findings", "lens"])
def test_a_lens_reviewer_sent_back_for_one_block_need_not_repeat_the_other(
    tmp_path: Path, monkeypatch, block: str
) -> None:
    from tests.unit.lens_review_support import CHANGED

    flow = held("lens", tmp_path, monkeypatch)
    seen = f"```review-lens\nlens: tests\nexamined: {', '.join(CHANGED)}\n```\n"
    rows = f"```review-findings\n{flow.first} | in | {LOGGED}\n```\n"
    bad = {
        "findings": seen + rows.replace("| in |", "| in-scope |"),
        "lens": seen.replace("tests", "errors") + rows,
    }[block]
    flow.session.dispatch("reviewer-1", "general-purpose")
    flow.session.answer("reviewer-1", bad)
    findings = ((flow.first, "in", "refuted"),)
    _refused(flow, lambda: flow.resolve(findings=findings), "reviewer-1")
    flow.session.resume("reviewer-1", "that block again")
    flow.session.answer("reviewer-1", rows if block == "findings" else seen)
    _ok(flow.resolve(findings=findings))
