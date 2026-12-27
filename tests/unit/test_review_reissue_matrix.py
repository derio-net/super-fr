"""Every state an earlier finding may have, against both ways a held review is given up and
every way its return may read (spec 2026-12-batch-review-convergence R3, R14 to R18): nothing
that was found is lost, each command a refusal names works when it is run next, and the reissued
review resolves."""

from __future__ import annotations

import re
import shlex
import shutil
from pathlib import Path

import pytest

from tests.unit.review_flows import KINDS, Flow, git, held
from tests.unit.test_fix_check_answers import FIX, _check, _ok, _opened, _said
from tests.unit.test_review_limit import MARK, _next_second
from tests.unit.test_review_lineage import _abandon, _draft, _journal_file
from tests.unit.test_review_reissue import UNREAD, _commit_journal, _states

pytestmark = pytest.mark.own_artifacts

STATES = ("open", "checked fixed", "out of scope", "marked", "refuted", "claimed fixed")
BROKEN = "the retry is lost, and no id"


def _in_state(flow: Flow, state: str, monkeypatch) -> None:
    """The held review, with its first finding in `state`: returned, and what followed."""
    if state in ("open", "checked fixed"):
        if state == "open":
            flow.review()
        else:
            _check(flow, "checker-1", *_opened(flow))
        return
    if state == "marked":
        monkeypatch.setattr("fr.run.fix_check.MAX_ROUNDS", 1)
        start, end = _opened(flow)
        _check(flow, "checker-1", start, end, f"{flow.first} | open | {FIX}")
        out = flow.resolve(findings=((flow.first, "in", "open"),))
        assert out.exit_code == 2, out.output
        flow.answer(out.output, MARK)
        return
    closed = {"out of scope": "out-of-scope", "claimed fixed": "fixed"}.get(state, state)
    tag = "out" if state == "out of scope" else "in"
    flow.review("reviewer-1", f"{flow.first} | {tag} | x")
    _next_second()
    flow.abandon()
    scope = "debug" if flow.kind == "debug" else "plan"
    _ok(flow.cli(
        "journal", "resolve", "--scope", scope, "--slug", _journal_file(flow).stem, "--id",
        flow.first, "--state", closed, "--note", "not ours",
    ))  # fmt: skip
    _commit_journal(flow)
    _next_second()
    _ok(flow.advance())


def _named_commands_work(flow: Flow, said: str, tmp_path: Path) -> None:
    """Each whole `fr run` command of a refusal, run in the state the refusal left."""
    kept = tmp_path / "kept"
    shutil.rmtree(kept, ignore_errors=True)
    shutil.copytree(flow.repo / "docs", kept)
    head = git(flow.repo, "rev-parse", "HEAD").strip()
    for command in dict.fromkeys(re.findall(r"`fr (run [^`]+)`", said)):
        if flow.run not in command.split() or "<ids>" in command:
            continue  # named in passing
        if command.startswith("run resolve "):
            continue  # it returns the record once edited: `test_review_open_findings_advice`
        out = flow.cli(*shlex.split(command))
        assert out.exit_code == 0, f"{command}: {out.output}"
        git(flow.repo, "reset", "-q", "--hard", head)
        shutil.rmtree(flow.repo / "docs")
        shutil.copytree(kept, flow.repo / "docs")


@pytest.mark.parametrize("returned", ["readable", "unreadable", "broken"])
@pytest.mark.parametrize("way", ["claim", "redispatch"])
@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("kind", KINDS)
def test_an_earlier_finding_is_kept_and_the_reissued_review_resolves(
    tmp_path: Path, monkeypatch, kind, state: str, way: str, returned: str
) -> None:
    flow = held(kind, tmp_path, monkeypatch)
    first = flow.first
    _in_state(flow, state, monkeypatch)
    if returned == "broken":
        _next_second()
        flow.review("reviewer-1b", BROKEN)
    blind = pytest.MonkeyPatch()
    if returned == "unreadable":
        _draft(flow, (first, "fixed"))
        blind.setattr(UNREAD, lambda *a, **k: None)
    try:
        _walk(flow, tmp_path, blind, state=state, way=way, returned=returned)
    finally:
        blind.undo()


def _walk(
    flow: Flow, tmp_path: Path, blind: pytest.MonkeyPatch, *, state: str, way: str, returned: str
) -> None:
    first = flow.first
    _next_second()
    _abandon(flow, way)
    if way == "claim":
        _next_second()
        _ok(flow.advance())
    # A check fr cannot read says nothing, and no draft stands in for it.
    kept = {
        "checked fixed": "open" if returned == "unreadable" else "fixed",
        "out of scope": "out-of-scope", "refuted": "refuted",
        "claimed fixed": "fixed",
    }.get(state, "open")  # fmt: skip
    states = _states(flow)
    assert states.pop(first) == kept
    quoted = [e for e in flow.journal() if e.kind == "finding" and BROKEN in e.body]
    assert len(quoted) == (returned == "broken")
    assert states == {e.id: "open" for e in quoted}
    still_open = [*([first] if kept == "open" else []), *(e.id for e in quoted)]
    # What only the driver recorded fixed is asked for too, where a return can be read.
    claimed = [first] if state == "claimed fixed" and returned != "unreadable" else []

    _next_second()
    flow.review("reviewer-2", "none")
    out = flow.resolve(reviewer="reviewer-2")
    if out.exit_code:
        assert still_open or claimed, out.output
        if way == "claim":  # what it says does not depend on how the review was given up
            _named_commands_work(flow, _said(out), tmp_path)
        lines = "\n".join(f"{fid} | fixed | gone" for fid in [*still_open, *claimed])
        flow.session.resume("reviewer-2", "answer the earlier findings")
        block = f"```prior-findings\n{lines}\n```\n"
        flow.session.answer("reviewer-2", flow.reviewer_return() + block)
        out = flow.resolve(reviewer="reviewer-2", fixed=tuple(still_open))
    else:
        assert state == "marked" or not (still_open or claimed), out.output
    _ok(out)
    assert "open" not in _states(flow).values()
