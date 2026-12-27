"""What the refusal over an open finding names works when it is done next (spec
2026-12-batch-review-convergence R17): the step record while the review's ticket holds the
journal, or while only the refused record has the finding, and else `fr journal resolve`."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest
import yaml

from tests.unit.review_flows import KINDS, Flow, commit, held
from tests.unit.test_fix_check_answers import FIX, _check, _ok, _opened
from tests.unit.test_review_limit import _next_second
from tests.unit.test_review_lineage import _answers, _journal_file
from tests.unit.test_review_reissue import _close, _commit_journal

pytestmark = pytest.mark.own_artifacts


@pytest.fixture(params=[*KINDS, "quiet"])
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    kind = "debug" if request.param == "quiet" else request.param
    return held(kind, tmp_path, monkeypatch, quiet=request.param == "quiet")


def _refusal(out) -> str:
    assert out.exit_code == 2, out.output
    return str(out.output)


def _obey(flow: Flow, said: str, *, second_way: bool = False):
    """Do what the refusal names, word for word: its record entries and the command that returns
    the record, or its journal commands and the same resolve again."""
    lines = [line.strip() for line in said.splitlines()]
    verbs = [line for line in lines if line.startswith("fr journal resolve ")]
    for command in verbs:
        _ok(flow.cli(*shlex.split(command)[1:]))
    if verbs:
        _commit_journal(flow)
    named = re.search(
        r"in the step record (\S+), under `resolves`.*then `fr (run resolve .*)`:", said
    )
    from fr.record.model import record_path

    path = record_path(flow.repo, flow.run, flow.step, flow.item)
    args = ["run", "resolve", flow.run, *flow.where(), "--record", str(path)]
    if named:
        assert flow.repo / named[1] == path
        record = yaml.safe_load(path.read_text())
        if second_way:
            (ways,) = [x for x in lines if x.startswith("or ")]
            entries = [yaml.safe_load(x)[0] for x in re.findall(r"`(- \{.*?\})`", ways)]
        else:
            entries = [yaml.safe_load(x)[0] for x in lines if x.startswith("- {id: ")]
        assert entries, said
        for entry in entries:
            if "kind" in entry:
                record["journal"].append(entry)
                continue
            others = [r for r in record["resolves"] if r["id"] != entry["id"]]
            record["resolves"] = [*others, entry]
        path.write_text(yaml.safe_dump(record))
        args = shlex.split(named[2])
    assert bool(named) != bool(verbs), said
    return flow.cli(*args, "--no-advance")


def test_a_finding_only_the_refused_record_has_is_closed_there(flow: Flow) -> None:
    flow.review()
    said = _refusal(flow.resolve(findings=((flow.first, "in", "open"),)))
    assert "fr journal resolve" not in said
    _ok(_obey(flow, said))


def test_the_same_after_a_fix_check(flow: Flow) -> None:
    start, end = _opened(flow)
    _check(flow, "checker-1", start, end)
    _ok(_obey(flow, _refusal(flow.resolve(findings=((flow.first, "in", "open"),)))))


def test_a_finding_kept_from_an_earlier_review_is_closed_as_named(flow: Flow) -> None:
    """The reissued phase and debug reviews hold the journal; the lens review does not."""
    flow.review()
    _next_second()
    flow.abandon()
    _next_second()
    _ok(flow.advance())
    _next_second()
    monkey = pytest.MonkeyPatch()
    # Where fr reads no return the record alone says it is fixed, so nothing else refuses first.
    monkey.setattr("fr.run.observed.observed_session", lambda *a, **k: None)
    try:
        said = _refusal(flow.resolve(reviewer="reviewer-2"))
        assert ("fr journal resolve" in said) is (flow.kind == "lens")
        _ok(_obey(flow, said))
    finally:
        monkey.undo()


def test_a_journal_a_first_review_does_not_hold_keeps_the_verb(tmp_path, monkeypatch) -> None:
    flow = held("phase", tmp_path, monkeypatch)
    _ok(flow.cli(
        "journal", "add", "--scope", "plan", "--slug", _journal_file(flow).stem, "--kind",
        "finding", "--id", "note-1", "--state", "open", "--phase", "1", "--title", "a note",
    ))  # fmt: skip
    _commit_journal(flow)
    flow.review("reviewer-1", "none")
    said = _refusal(flow.resolve())
    assert "--id note-1 --state fixed" in said
    _ok(_obey(flow, said))


@pytest.mark.parametrize("tag", ["in", "out"])
@pytest.mark.parametrize("kind", ["phase", "debug"])
def test_a_fix_without_the_operator_is_settled_in_the_record(
    tmp_path: Path, monkeypatch, kind, tag: str
) -> None:
    flow = held(kind, tmp_path, monkeypatch)
    flow.review("reviewer-1", f"{flow.first} | {tag} | x")
    _next_second()
    flow.abandon()
    _close(flow, flow.first, "out-of-scope")
    commit(flow.repo, {FIX: "1\n"})
    _next_second()
    _ok(flow.advance())
    _next_second()
    _answers(flow, [], f"{flow.first} | fixed | gone")
    said = _refusal(flow.resolve(reviewer="reviewer-2", fixed=(flow.first,)))
    assert "unauthorized fix" in said and "answered_by: operator}" in said
    assert "fr journal" not in said
    _ok(_obey(flow, said, second_way=True))
