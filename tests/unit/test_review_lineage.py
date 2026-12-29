"""A finding keeps its identity when a held review is abandoned or issued again (spec
2026-12-batch-review-convergence R14, R15), on the phase review, the lens review and
fr-debugging's review."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from fr.run.model import load_run_state

from tests.unit.review_flows import KINDS, Flow, commit, git, held
from tests.unit.test_fix_check_answers import _check, _ok, _opened, _refused, _second
from tests.unit.test_review_limit import _next_second

pytestmark = pytest.mark.own_artifacts


@pytest.fixture(params=KINDS)
def flow(request, tmp_path: Path, monkeypatch) -> Flow:
    return held(request.param, tmp_path, monkeypatch)


@pytest.fixture
def phase(tmp_path: Path, monkeypatch) -> Flow:
    return held("phase", tmp_path, monkeypatch)


def _journal_file(flow: Flow) -> Path:
    from fr.run.evidence.journals import plan_journal_path

    if flow.kind == "debug":
        assert flow.debug_journal is not None
        return flow.debug_journal
    return plan_journal_path(load_run_state(flow.repo, flow.run), flow.repo)[1]


def _fail(flow: Flow) -> None:
    where = (*flow.where(), "--ticket", flow.ticket()[0])
    _ok(flow.cli("run", "resolve", flow.run, *where, "--state", "failed"))
    _next_second()


def _abandon(flow: Flow, way: str) -> None:
    if way == "claim":
        flow.abandon()
    elif way == "failed":  # returned as failed; a plain advance issues the next one
        _fail(flow)
        _ok(flow.advance())
    else:
        _ok(flow.advance("--redispatch"))


def _brief(out) -> dict:
    return json.loads(next(line for line in out.output.splitlines() if line.startswith("{")))


def _rule(flow: Flow, brief: dict) -> str:
    if flow.kind == "lens":
        return " ".join(brief["lens_review"]["set"][0]["return_rule"].split())
    return " ".join(brief["review_findings"].split())


def _draft(flow: Flow, *findings: tuple[str, str]) -> None:
    """The driver's draft step record: `(id, state)` findings, a fixed one resolved."""
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path

    where = (
        {"phase": 1} if flow.kind == "phase" else ({"global": True} if flow.kind == "lens" else {})
    )
    fields = {
        "schema_version": RECORD_SCHEMA_VERSION, "run": flow.run, "step": flow.step,
        "outcome": "done", "evidence": {},
        "journal": [
            {"kind": "finding", "id": fid, "title": f"drafted {fid}", "review_scope": "in", **where}
            for fid, _state in findings
        ],
        "resolves": [{"id": f, "state": s, "body": "x"} for f, s in findings if s != "open"],
        **({"item": flow.item} if flow.item else {}),
    }  # fmt: skip
    path = record_path(flow.repo, flow.run, flow.step, flow.item)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(fields))


# --- R15: what an abandoned review found is kept ----------------------------------------


@pytest.mark.parametrize("way", ["claim", "redispatch", "failed"])
def test_an_abandoned_review_keeps_its_open_and_its_checked_findings(flow: Flow, way: str) -> None:
    start, end = _opened(flow)
    second = _second(flow)
    _check(flow, "checker-1", start, end, new=f"{second} | in | the token is still logged")
    before = flow.journal()
    _abandon(flow, way)
    after = flow.journal()
    assert after[: len(before)] == before
    kept = {e.id: (e.state, e.review_scope) for e in after[len(before) :] if e.kind == "finding"}
    assert kept == {flow.first: ("fixed", "in"), second: ("open", "in")}
    journal = _journal_file(flow)
    sha = git(journal.parent, "log", "-1", "--format=%H", "--", journal.name).strip()
    changed = git(journal.parent, "show", "--name-only", "--format=", sha).split()
    assert any(path.endswith(f"runs/{flow.run}.yaml") for path in changed), changed


def test_a_failed_review_issued_again_over_changed_code_is_a_round(phase: Flow) -> None:
    from fr.run.fix_check import rounds_used

    phase.review()
    _fail(phase)
    commit(phase.repo, {"src/z.py": "z = 1\n"})
    _ok(phase.advance())
    now = load_run_state(phase.repo, phase.run)
    assert rounds_used(now, now.cursor, phase.key) == 1
    assert {e.id: e.state for e in phase.journal() if e.kind == "finding"} == {phase.first: "open"}


def test_a_fix_only_the_draft_claims_is_kept_open(flow: Flow) -> None:
    flow.review()
    _draft(flow, (flow.first, "fixed"))
    flow.abandon()
    assert {e.id: e.state for e in flow.journal() if e.kind == "finding"} == {flow.first: "open"}


def test_an_unreadable_return_keeps_the_drafts_findings_open_and_says_so(
    flow: Flow, monkeypatch
) -> None:
    flow.review()
    _draft(flow, (flow.first, "fixed"), (_second(flow), "open"))
    monkeypatch.setattr("fr.run.observed.observed_session", lambda *a, **k: None)
    token, revision = flow.ticket()
    out = flow.cli(
        "run", "claim", flow.run, *flow.where(), "--abandoned", "--ticket", token,
        "--revision", revision,
    )  # fmt: skip
    assert out.exit_code == 0, out.output
    assert "draft step record are kept as open" in " ".join(out.output.split())
    states = {e.id: e.state for e in flow.journal() if e.kind == "finding"}
    assert states == {flow.first: "open", _second(flow): "open"}


def test_a_crash_between_the_writes_leaves_nothing(phase: Flow, monkeypatch) -> None:
    phase.review()
    journal, cursor = _journal_file(phase), phase.cursor_bytes()
    before = journal.read_bytes() if journal.is_file() else None

    def crash(*_a, **_k):
        raise OSError("disk gone")

    monkeypatch.setattr("fr.run.writes.save_run_state", crash)
    token, revision = phase.ticket()
    out = phase.cli(
        "run", "claim", phase.run, *phase.where(), "--abandoned", "--ticket", token,
        "--revision", revision,
    )  # fmt: skip
    assert out.exit_code != 0
    assert (journal.read_bytes() if journal.is_file() else None) == before
    assert phase.cursor_bytes() == cursor


def test_keeping_twice_adds_nothing_twice(phase: Flow) -> None:
    """A crash nothing could undo (the process killed after the journal write) is healed by
    the next abandon, which adds nothing a second time and changes nothing recorded."""
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now

    phase.review()
    journal = _journal_file(phase)
    entry = JournalEntry(
        kind="finding", scope="plan", id=phase.first, created=journal_now(), phase=1,
        title="kept before", state="fixed", review_scope="in",
    )  # fmt: skip
    append_journal_entry(journal, journal.stem, entry)
    phase.abandon()
    found = [e for e in phase.journal() if e.id == phase.first]
    assert [(e.title, e.state) for e in found] == [("kept before", "fixed")]


# --- R14: the next free id, and an id used twice ----------------------------------------


@pytest.mark.parametrize("journaled", [True, False])
def test_the_next_brief_numbers_after_every_id_the_unit_returned(
    flow: Flow, monkeypatch, journaled: bool
) -> None:
    """Also after ids no journal holds: an abandon by an fr before this change kept none."""
    second = _second(flow)
    flow.review("reviewer-1", f"{flow.first} | in | a", f"{second} | out | b")
    if not journaled:
        monkeypatch.setattr("fr.run.review_lineage.keep", lambda *a, **k: None)
    flow.abandon()
    out = flow.advance()
    assert out.exit_code == 0, out.output
    assert f"from {flow.first.replace('r1', 'r3')}" in _rule(flow, _brief(out))


def test_the_phase_brief_gives_each_reviewers_series_its_next_free_id(phase: Flow) -> None:
    phase.review("reviewer-a", "p1a-r1 | in | a", "p1a-r2 | in | b")
    phase.review("reviewer-b", "p1b-r1 | in | c")
    phase.abandon()
    out = phase.advance()
    assert out.exit_code == 0, out.output
    rule = _rule(phase, _brief(out))
    assert "from p1-r1 on" in rule and "p1a-r3" in rule and "p1b-r2" in rule


def test_a_reissued_reviewer_that_numbers_from_one_again_is_refused(flow: Flow) -> None:
    flow.review("reviewer-1", f"{flow.first} | in | the token is logged")
    _next_second()
    flow.abandon()
    _ok(flow.advance())
    flow.review("reviewer-2", f"{flow.first} | in | another defect")
    # Its id is in the journal already, as the one kept: nothing tells the two apart but fr.
    said = _refused(flow, lambda: flow.resolve(reviewer="reviewer-2"), flow.first)
    assert flow.first.replace("r1", "r2") in said and "never used twice" in said


# --- R16: a finding that comes back is one finding --------------------------------------


def _entry(fid: str, state: str = "open", same_as: str | None = None, **kw):
    from fr.journal.model import JournalEntry

    return JournalEntry(
        kind="finding", scope="plan", id=fid, created="2026-12-27T00:00:00+00:00", phase=1,
        title=f"t {fid}", state=state, review_scope="in", same_as=same_as, **kw,
    )  # fmt: skip


def test_a_chain_of_links_is_one_finding_with_the_newest_state(tmp_path: Path) -> None:
    from fr.archive_followups import ends_of
    from fr.journal.model import (
        effective_finding_states,
        open_finding_ids,
        parse_journal,
        serialize_entry,
        superseded,
    )

    entries = [_entry("p1-r1"), _entry("p1-r2", "fixed", "p1-r1"), _entry("p1-r3", "open", "p1-r2")]
    assert superseded(entries) == {"p1-r1": "p1-r3", "p1-r2": "p1-r3"}
    assert set(effective_finding_states(entries).values()) == {"open"}
    assert open_finding_ids(entries) == ["p1-r3"]
    assert [e.id for e in ends_of("plan", "p", entries, tmp_path)] == ["p1-r3"]
    text = "".join(serialize_entry(e) + "\n" for e in entries)
    assert "same-as=p1-r2" in text and parse_journal(text) == entries


def test_a_link_to_a_later_finding_or_none_is_no_link() -> None:
    from fr.journal.model import effective_finding_states, superseded

    entries = [
        _entry("p1-r1", same_as="p1-r2"),
        _entry("p1-r2", "fixed"),
        _entry("p1-r3", same_as="x"),
    ]
    assert superseded(entries) == {}
    assert effective_finding_states(entries)["p1-r1"] == "open"


def test_a_marked_finding_that_came_back_is_one_known_open_defect() -> None:
    from fr.journal.model import MARKED_PREFIX, JournalEntry, known_open_defects

    at = "2026-12-27T00:00:00+00:00"
    decided = JournalEntry(
        kind="decision", scope="plan", id=f"{MARKED_PREFIX}x", created=at, title="marked",
        body="- p1-r1", decided_by="operator",
    )  # fmt: skip
    out = JournalEntry(
        kind="finding", scope="plan", id="p1-r2-out", created=at, title="marked", phase=1,
        resolves="p1-r2", state="open", out_of_scope=True, answered_by="operator",
    )  # fmt: skip
    entries = [_entry("p1-r1"), _entry("p1-r2", same_as="p1-r1"), decided, out]
    assert known_open_defects(entries) == ["p1-r2"]


def test_journal_check_lists_a_finding_that_came_back_once(tmp_path: Path, monkeypatch) -> None:
    """`fr journal check` names each out-of-scope line of findings once, as its newest."""
    import subprocess

    from fr.artifacts.paths import ARTIFACT_ROOT
    from fr.cli import app
    from fr.journal.model import JournalEntry, append_journal_entry
    from typer.testing import CliRunner

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    path = tmp_path / ARTIFACT_ROOT / "journals" / "plans" / "S.md"
    marked = JournalEntry(
        kind="finding", scope="plan", id="p1-r2-out", created="2026-12-27T00:00:01+00:00",
        title="marked", phase=1, resolves="p1-r2", state="open", out_of_scope=True,
        answered_by="operator",
    )  # fmt: skip
    for entry in (_entry("p1-r1"), _entry("p1-r2", same_as="p1-r1"), marked):
        append_journal_entry(path, "S", entry)
    out = CliRunner().invoke(app, ["journal", "check", "--scope", "plan", "--slug", "S"])
    assert "1 out-of-scope finding(s): p1-r2" in out.output, out.output


def _reissued(flow: Flow) -> None:
    flow.review(
        "reviewer-1", f"{flow.first} | in | the token is logged", f"{_second(flow)} | in | b"
    )
    _next_second()
    flow.abandon()
    _ok(flow.advance())


def _answers(flow: Flow, rows: list[str], prior: str = "") -> None:
    flow.session.dispatch("reviewer-2", "general-purpose")
    block = f"```prior-findings\n{prior}\n```\n" if prior else ""
    flow.session.answer("reviewer-2", flow.reviewer_return(*rows) + block)


def _third(flow: Flow) -> str:
    return flow.first.replace("r1", "r3")


def test_a_reissued_brief_lists_the_earlier_findings_with_their_states(flow: Flow) -> None:
    flow.review("reviewer-1", f"{flow.first} | in | the token is logged")
    _next_second()
    flow.abandon()
    out = flow.advance()
    assert out.exit_code == 0, out.output
    rule = _rule(flow, _brief(out))
    assert f"- {flow.first} [open] the token is logged" in rule and "(same as <id>)" in rule


def test_a_finding_that_came_back_resolves_as_one(flow: Flow) -> None:
    _reissued(flow)
    first, second, third = flow.first, _second(flow), _third(flow)
    _answers(flow, [f"{third} | in | still logged (same as {first})"], f"{second} | fixed | gone")
    state = "refuted"  # the reviewer's word for "the same, and no defect after all"
    out = flow.resolve(
        findings=((third, "in", state),), reviewer="reviewer-2", same_as={third: first},
        fixed=(second,),
    )  # fmt: skip
    assert out.exit_code == 0, out.output
    from fr.journal.model import effective_finding_states, open_finding_ids

    entries = flow.journal()
    assert effective_finding_states(entries)[first] == state
    assert open_finding_ids(entries) == ([third] if state == "open" else [])


@pytest.mark.parametrize(
    "case", ["not-returned", "left-out", "missing", "itself", "later", "unanswered", "unsaid-fix"]
)
def test_what_the_resolve_of_a_reissued_review_refuses(flow: Flow, case: str) -> None:
    _reissued(flow)
    first, second, third = flow.first, _second(flow), _third(flow)
    fourth = first.replace("r1", "r4")
    prior = f"{second} | fixed | gone"
    link = {
        "missing": first.replace("r1", "r9"), "itself": third, "later": fourth,
    }.get(case, first)  # fmt: skip
    said = "" if case == "not-returned" else f" (same as {link})"
    rows = [f"{third} | in | still logged{said}", f"{fourth} | in | other"]
    _answers(flow, rows, "" if case == "unanswered" else prior)
    findings = ((third, "in", "open"), (fourth, "in", "open"))
    same_as = {} if case == "left-out" else {third: first}
    fixed = (second,) if case != "unanswered" else ()
    if case == "unsaid-fix":
        _answers(flow, [f"{third} | in | still logged (same as {first})", f"{fourth} | in | o"])
    expected = {
        "not-returned": "did not return", "left-out": "leaves that out",
        "missing": "no earlier finding", "itself": "itself", "later": "no earlier finding",
        "unanswered": "no reviewer answered it", "unsaid-fix": "only a reviewer",
    }[case]  # fmt: skip
    resolve = flow.resolve
    _refused(
        flow,
        lambda: resolve(findings=findings, reviewer="reviewer-2", same_as=same_as, fixed=fixed),
        expected,
    )


def test_a_link_where_the_return_cannot_be_read_is_refused(phase: Flow, monkeypatch) -> None:
    _reissued(phase)
    third = _third(phase)
    _answers(phase, [f"{third} | in | still logged (same as {phase.first})"])
    monkeypatch.setattr("fr.run.observed.observed_session", lambda *a, **k: None)
    findings = ((third, "in", "open"),)
    _refused(
        phase,
        lambda: phase.resolve(
            findings=findings, reviewer="reviewer-2", same_as={third: phase.first}
        ),
        "cannot read a return that says so",
    )


# --- the stored shapes: journal 7, record 15 ---------------------------------------------


def test_the_journal_and_record_hops_only_move_the_stamp_and_refuse_a_link_before_them(
    tmp_path: Path,
) -> None:
    from fr.artifacts.record_questions import UnreadableRecordError
    from fr.artifacts.registry import artifact_kind
    from fr.artifacts.runner import MIGRATIONS
    from fr.journal.model import serialize_entry

    assert artifact_kind("journal").current_version == 7
    assert artifact_kind("record").current_version >= 15
    (journal_hop,) = MIGRATIONS.chain("journal", 6)
    record_hop = MIGRATIONS.chain("record", 14)[0]
    plain = tmp_path / "j.md"
    plain.write_text("<!-- fr:journal-schema=6 -->\n" + serialize_entry(_entry("p1-r1")))
    journal_hop.fn(plain)  # stamp only: nothing raised, nothing written
    linked = tmp_path / "k.md"
    linked.write_text(plain.read_text() + serialize_entry(_entry("p1-r2", same_as="p1-r1")))
    with pytest.raises(ValueError, match="same-as"):
        journal_hop.fn(linked)
    record = tmp_path / "r.yaml"
    item = {"kind": "finding", "id": "p1-r2", "title": "t", "same_as": "p1-r1"}
    record.write_text(yaml.safe_dump({"schema_version": 14, "step": "s", "journal": [item]}))
    with pytest.raises(UnreadableRecordError, match="same_as"):
        record_hop.fn(record)
