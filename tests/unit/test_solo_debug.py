"""Planless declarations: a reason, or typed work, never an implicit empty set."""

from pathlib import Path

import pytest
from fr.artifacts.layout import layout_for
from fr.record.model import RecordError, parse_record
from fr.run.followup import Followup, declaration_path, parse_followup

from tests.unit.settings_repo import land_on_main, make_repo

MIXED = """schema_version: 1
environments: [stage, prod]
ops:
  - {id: prepare, phase: pre-merge, summary: Enable, check: proof}
  - {id: publish, phase: post-merge, env: prod, summary: Deploy, needs: [prepare]}
tester:
  - {id: switch, phase: pre-merge, action: Switch, expect: Reconnect}
  - {id: inspect, phase: post-merge, env: stage, action: Inspect, expect: Ready}
"""


def test_proven_absence_or_typed_obligations(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    empty = parse_followup("schema_version: 1\nnone: Only a spelling correction")
    assert empty.none and not empty.gates
    mixed = parse_followup(MIXED)
    land_on_main(
        repo, "schema: 4\nenvironments: {stage: {holds_final: false}, prod: {holds_final: true}}\n"
    )
    mixed.policy(repo)
    assert mixed.gates == {"ops-pre", "ops-post@prod", "tester@stage"}
    assert [s.id for s in mixed.pre] == ["switch"]
    land_on_main(repo, "artifacts:\n  gates: off\n")
    with pytest.raises(ValueError, match="gates"):
        mixed.policy(repo)
    empty.policy(repo)
    # p4-r2: a pre-merge human check bears no gate, so gates off does not refuse it.
    pre_only = parse_followup(
        "schema_version: 1\ntester:\n"
        "  - {id: a, phase: pre-merge, action: Switch, expect: Reconnect}\n"
    )
    assert not pre_only.gates
    pre_only.policy(repo)


@pytest.mark.parametrize(
    "bad",
    [
        'none: " "',
        "none: reason\nops: []",
        "ops: []",
        "none: a\nnone: b",
        "none: reason\nrun: other",
        "ops: [{id: foo, summary: x, phase: pre-merge, env: prod}]",
        'tester: [{id: x, phase: pre-merge, action: click, expect: ""}]',
    ],
)
def test_cannot_infer_absence_from_malformed_work(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_followup("schema_version: 1\n" + bad)
    with pytest.raises(RecordError):
        parse_record("followup:\n  schema_version: 1\n  " + bad.replace("\n", "\n  "))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("id: inspect", "id: publish"),
        ("env: stage", "env: other"),
        ("check: proof", "check: TODO"),
        ("check: proof", "apply: echo hello"),
        ("needs: [prepare]", "needs: [external-runbook]"),
        ("check: proof", "needs: [publish]"),
        ("[stage, prod]", "[stage, stage]"),
        (
            "phase: pre-merge, summary: Enable, check: proof",
            "phase: post-merge, env: prod, summary: Enable, needs: [publish]",
        ),
    ],
)
def test_invalid_declaration_and_impossible_order(old: str, new: str) -> None:
    with pytest.raises(ValueError):
        parse_followup(MIXED.replace(old, new))


def test_links_and_foreign_paths_are_not_run_artifacts(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    layout = layout_for(repo)
    owned = declaration_path(layout, "fix")
    owned.parent.mkdir(parents=True, exist_ok=True)
    owned.symlink_to(tmp_path / "other")
    with pytest.raises(ValueError, match="link"):
        declaration_path(layout, "fix")
    with pytest.raises(ValueError):
        declaration_path(layout, "../other")


def test_later_environment_cannot_be_a_prerequisite(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="later"):
        parse_followup(
            MIXED.replace(
                "  - {id: prepare, phase: pre-merge",
                "  - {id: prepare, phase: post-merge, env: prod",
            ).replace("env: prod, summary: Deploy", "env: stage, summary: Deploy")
        )
    repo = make_repo(tmp_path)
    land_on_main(repo, "schema: 4\nenvironments: {stage: {holds_final: false}}\n")
    with pytest.raises(ValueError, match="prod"):
        Followup.model_validate(parse_followup(MIXED)).policy(repo)


SHAPE = """workflow: fr-debugging
schema: 2
unit: run
continuation: delivery
steps:
  - {id: debug, station: developer, kind: agent, skill: debug,
     emits: [debug, journal:debug, followup]}
  - {id: review, station: reviewer, kind: agent, skill: review, needs: [debug, followup],
     emits: [journal:debug], evidence: [review, reviewer, findings]}
  - {id: deliver, station: developer, kind: agent, skill: deliver, needs: [debug, followup],
     emits: [pr], evidence: [tests, docs, settle]}
"""


def _delivering(tmp_path, monkeypatch, declaration=None, *, shape=SHAPE, leftovers=()):
    import yaml
    from fr.artifacts.layout import repo_rel
    from fr.journal.model import append_journal_entry
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path

    from tests.unit.test_fr_debugging_shape import _entry
    from tests.unit.test_run_cli import _brief_of, _invoke, _repo, _write_shape

    def write_record(root, fields):
        path = record_path(root, fields["run"], fields["step"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(fields))
        return path

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    monkeypatch.chdir(root)
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    _write_shape(shipped, "fr-debugging", shape)
    from tests.unit.shipped_env import defaults_root

    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "workflows")))

    def cli(*args):
        return _invoke(root, shipped, list(args))

    def ok(*args):
        result = cli(*args)
        assert result.exit_code == 0, (result.output, result.exception)
        return result.output

    ok("run", "start", "fr-debugging", "--branch", "b", "--run-id", "r")
    for step in ("debug", "review"):
        ticket = _brief_of(ok("run", "advance", "r"))["unit"]["ticket"]
        fields = dict(
            schema_version=RECORD_SCHEMA_VERSION, run="r", step=step, ticket=ticket, outcome="done"
        )
        if step == "debug":
            journal = repo_rel("journal-debug", "bug")
            append_journal_entry(root / journal, "bug", _entry("root-cause", "cause"))
            append_journal_entry(root / journal, "bug", _entry("finding", "defect", state="fixed"))
            fields.update(emitted={"debug": journal})
            record = write_record(root, fields)
            assert "defect" in ok("ops", "stub", "--run", "r")
            assert cli("ops", "stub", "--run", "r", "--yes").exit_code == 2
            refused = cli("run", "resolve", "r", "--step", step, "--record", str(record))
            assert refused.exit_code == 2 and "followup" in refused.output, refused.output
            fields["followup"] = declaration or {
                "schema_version": 1,
                "tester": [
                    {"id": sid, "phase": "pre-merge", "action": "connect", "expect": "online"}
                    for sid in ("one", "two")
                ],
            }
        else:
            fields.update(
                journal=[
                    {"kind": "review", "id": "d-review", "title": "review", "body": "no findings"},
                    *(
                        {"kind": "finding", "id": fid, "title": fid, "review_scope": "out"}
                        for fid in leftovers
                    ),
                ],
                resolves=[
                    {"id": fid, "state": "out-of-scope", "body": "predates this fix"}
                    for fid in leftovers
                ],
                evidence={"review": "d-review", "reviewer": "independent"},
            )
        record = write_record(root, fields)
        ok("run", "resolve", "r", "--step", step, "--record", str(record), "--no-advance")
    ok("run", "advance", "r")
    return root, cli


def test_explicit_absence_is_reviewed_and_cannot_be_substituted(tmp_path, monkeypatch):
    from fr.record.pr_body import PrBodyRefused, render_pr_body
    from fr.run import units
    from fr.run.followup import obligations
    from fr.run.model import load_run_state
    from fr.tester.pre import witness
    from fr.verification.exit import run_exit

    root, cli = _delivering(tmp_path, monkeypatch, {"schema_version": 1, "none": "Copy only"})
    state = load_run_state(root, "r")
    source = obligations(root, state, reviewed=True)
    assert witness(root, state, source) == f"none:{source.digest}"
    assert "No follow-up: Copy only" in render_pr_body(root, state)
    attempt = units.open_attempt(state.steps["deliver"], "step/deliver")
    forged = cli(
        "run",
        "resolve",
        "r",
        "--step",
        "deliver",
        "--ticket",
        attempt.ticket.id,
        "--state",
        "done",
        "--evidence",
        "tester-pre=none:forged",
    )
    assert forged.exit_code == 2 and "tester-pre" in forged.output, forged.output
    assert not run_exit(root, state).gates
    source.source.write_text("schema_version: 1\nnone: Edited after review\n")
    held = run_exit(root, state)
    assert held.promotion_unknown and {"ops-pre", "ops-post"} <= held.gates
    with pytest.raises(PrBodyRefused, match="followup"):
        render_pr_body(root, state)
    brief = cli("pickup", "--run", "r", "--json")
    assert "followup" in brief.output and "unreadable" in brief.output, brief.output


# A deliver that opens no PR and owes no suite, docs or settle evidence: what is under
# test is its debug-journal input, which every deliver of this shape reads the same way.
_PLAIN_DELIVER = SHAPE.replace(
    "needs: [debug, followup],\n     emits: [pr], evidence: [tests, docs, settle]}",
    "needs: [debug, followup]}",
).replace("continuation: delivery\n", "")


def _filing_at_deliver(tmp_path, monkeypatch):
    from fr import archive_followups
    from fr.commands import journal_cmd

    from tests.unit.fakes import FakeGhClient

    root, cli = _delivering(
        tmp_path,
        monkeypatch,
        {"schema_version": 1, "none": "Copy only"},
        shape=_PLAIN_DELIVER,
        leftovers=("d-r1", "d-r2"),
    )
    forge = FakeGhClient()
    monkeypatch.setattr(journal_cmd, "_make_gh_client", lambda: forge)
    monkeypatch.setattr(archive_followups, "owed_identity", lambda root: ("t/t", None))
    return root, cli, forge


def _deliver_decision(root):
    from fr.run import steps, tickets
    from fr.run.model import load_run_state
    from fr.run.ticket_source import checkout

    state = load_run_state(root, "r")
    return state, tickets.decide(
        checkout(root), state, steps.resolve_manifest_for_state(root, state)
    )


def test_filing_and_resolving_at_a_debug_deliver_are_transitions_of_its_attempt(
    tmp_path, monkeypatch
):
    """spec §C: deliver reads the debug journal; fr's own closing appends to it are
    recorded as same-attempt transitions, so the documented leftover filing works."""
    from fr.journal.model import effective_finding_states, journal_path, parse_journal
    from fr.run import units
    from fr.run.model import load_run_state

    root, cli, forge = _filing_at_deliver(tmp_path, monkeypatch)
    filed = cli("journal", "file", "--scope", "debug", "--slug", "bug", "--id", "d-r1")
    assert filed.exit_code == 0, (filed.output, filed.exception)
    assert [name for name, _ in forge.calls].count("create_issue") == 1
    args = ("--scope", "debug", "--slug", "bug", "--id", "d-r2", "--state", "deferred")
    resolved = cli("journal", "resolve", *args, "--tracked-by", "#9", "--note", "later")
    assert resolved.exit_code == 0, (resolved.output, resolved.exception)
    states = effective_finding_states(parse_journal(journal_path(root, "debug", "bug").read_text()))
    assert states["d-r1"] == states["d-r2"] == "deferred"

    state, decision = _deliver_decision(root)
    assert decision.terms["wake"] != "restore or abandon", decision.terms["blockers"]
    attempt = units.open_attempt(state.steps["deliver"], "step/deliver")
    assert [t.event for t in attempt.ticket.transitions] == ["journal", "journal"]
    ticket = attempt.ticket.id
    done = cli("run", "resolve", "r", "--step", "deliver", "--ticket", ticket, "--state", "done")
    assert done.exit_code == 0, (done.output, done.exception)
    assert load_run_state(root, "r").steps["deliver"].state == "done"


def test_a_delivered_fix_whose_head_moved_is_reviewed_and_delivered_again(tmp_path, monkeypatch):
    """gh#2174, through the CLI: deliver, move the code, reopen, declare, review, deliver."""
    import yaml
    from fr.artifacts.layout import repo_rel
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path
    from fr.run.code_tree import code_tree
    from fr.run.followup import obligations
    from fr.run.model import load_run_state

    from tests.unit.settings_repo import git
    from tests.unit.test_run_cli import _brief_of

    none = {"schema_version": 1, "none": "Copy only"}
    root, cli = _delivering(tmp_path, monkeypatch, none, shape=_PLAIN_DELIVER)

    def ok(*args):
        result = cli(*args)
        assert result.exit_code == 0, (result.output, result.exception)
        return result.output

    def ticket():
        return _brief_of(ok("run", "advance", "r"))["unit"]["ticket"]

    def deliver(issued):
        ok("run", "resolve", "r", "--step", "deliver", "--ticket", issued, "--state", "done")

    from fr.run import units

    held = units.open_attempt(load_run_state(root, "r").steps["deliver"], "step/deliver")
    deliver(held.ticket.id)
    first = load_run_state(root, "r")
    (root / "code.py").write_text("resolved = True\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "Merge main")
    with pytest.raises(ValueError, match="stale independent review"):
        obligations(root, first, reviewed=True, tree=code_tree(root))

    assert "reopen debug" in ok("run", "reshape", "r", "--reopen-debug")
    assert load_run_state(root, "r") == first  # a preview writes nothing
    ok("run", "reshape", "r", "--reopen-debug", "--yes")
    opened = load_run_state(root, "r")
    assert opened.cursor == "debug" and opened.reshape_history[-1].steps == first.steps
    entry = {"kind": "review", "id": "d-review-2", "title": "review", "body": "no findings"}
    for step, fields in (
        ("debug", {"emitted": {"debug": repo_rel("journal-debug", "bug")}, "followup": none}),
        ("review", {"journal": [entry],
                    "evidence": {"review": "d-review-2", "reviewer": "another"}}),
    ):  # fmt: skip
        path = record_path(root, "r", step)
        path.parent.mkdir(parents=True, exist_ok=True)
        head = dict(schema_version=RECORD_SCHEMA_VERSION, run="r", step=step, outcome="done")
        path.write_text(yaml.safe_dump({**head, "ticket": ticket(), **fields}))
        ok("run", "resolve", "r", "--step", step, "--record", str(path), "--no-advance")
    deliver(ticket())
    again = load_run_state(root, "r")
    assert again.steps["deliver"].state == "done"
    assert obligations(root, again, reviewed=True, tree=code_tree(root)).declaration.none


def test_a_foreign_edit_of_the_debug_journal_still_holds_the_deliver(tmp_path, monkeypatch):
    from fr.journal.model import journal_path
    from fr.run import units

    root, cli, _forge = _filing_at_deliver(tmp_path, monkeypatch)
    journal = journal_path(root, "debug", "bug")
    filed = cli("journal", "file", "--scope", "debug", "--slug", "bug", "--id", "d-r1")
    assert filed.exit_code == 0, filed.output
    with journal.open("a") as handle:
        handle.write("\nA hand-written line.\n")
    state, decision = _deliver_decision(root)
    assert decision.terms["wake"] == "restore or abandon"
    assert "changed inputs" in decision.terms["blockers"]
    before = journal.read_text()
    args = ("--scope", "debug", "--slug", "bug", "--id", "d-r2", "--state", "deferred")
    refused = cli("journal", "resolve", *args, "--tracked-by", "#9", "--note", "later")
    assert refused.exit_code == 2 and "cannot amend this input" in refused.output, refused.output
    assert journal.read_text() == before
    ticket = units.open_attempt(state.steps["deliver"], "step/deliver").ticket.id
    held = cli("run", "resolve", "r", "--step", "deliver", "--ticket", ticket, "--state", "done")
    assert held.exit_code == 2 and "input changed outside this attempt" in held.output, held.output


def test_pr_and_exit_show_actual_work_without_a_plan(tmp_path, monkeypatch):
    import yaml
    from fr.record.pr_body import render_pr_body
    from fr.run.model import load_run_state
    from fr.verification.exit import run_exit

    declaration = yaml.safe_load(
        MIXED.replace("environments: [stage, prod]", "")
        .replace("env: stage, ", "")
        .replace("env: prod, ", "")
    )
    root, _ = _delivering(tmp_path, monkeypatch, declaration)
    state = load_run_state(root, "r")
    assert run_exit(root, state).gates == {"ops-pre", "ops-post", "tester"}
    text = render_pr_body(root, state)
    for word in ("Reconnect", "Ready", "Enable", "Deploy"):
        assert word in text


def test_pre_requires_a_live_human_and_receipt(tmp_path, monkeypatch):
    from fr.commands import tester_cmd
    from fr.run.followup import obligations
    from fr.run.model import load_run_state
    from fr.tester.pre import witness

    from tests.unit.record_support import snapshot

    root, cli = _delivering(tmp_path, monkeypatch)
    args = ("tester", "gate", "--run", "r", "--phase", "pre-merge")
    before = snapshot(root)
    monkeypatch.setattr(tester_cmd, "_interactive", lambda: False)
    preview = cli(*args)
    assert preview.exit_code == 0 and "online" in preview.output, preview.output
    assert cli(*args, "--yes").exit_code == 2
    assert snapshot(root) == before
    from fr.record.pr_body import render_pr_body
    from fr.verification.exit import run_exit

    pending = load_run_state(root, "r")
    assert not run_exit(root, pending).gates
    assert "connect" in render_pr_body(root, pending)
    state = load_run_state(root, "r")
    source = obligations(root, state, reviewed=True)
    assert not source.gates
    with pytest.raises(ValueError, match="review"):
        obligations(root, state, reviewed=True, tree="another")
    with pytest.raises(ValueError, match="tester-pre"):
        witness(root, state, source)

    class Terminal:
        answers = iter(("ran connected", "fail timeout", "na optional", "ran ready"))

        def ask(self, question):
            return next(self.answers)

        def confirm(self, question):
            return True

    monkeypatch.setattr(tester_cmd, "_interactive", lambda: True)
    monkeypatch.setattr(tester_cmd, "_prompt", Terminal)
    first = cli(*args, "--yes")
    assert first.exit_code == 1, (first.output, first.exception)
    with pytest.raises(ValueError, match="two"):
        witness(root, load_run_state(root, "r"), source)
    second = cli(*args, "--yes")
    assert second.exit_code == 0, (second.output, second.exception)
    state = load_run_state(root, "r")
    proof = witness(root, state, source)
    results = declaration_path(layout_for(root), "r", "tester-results")
    assert "timeout" in results.read_text() and "ready" in results.read_text()
    results.write_text(results.read_text().replace("ready", "forged"))
    with pytest.raises(ValueError):
        witness(root, state, source)
    results.write_text(results.read_text().replace("forged", "ready"))
    assert witness(root, state, source) == proof
    monkeypatch.setenv("HOME", str(tmp_path / "other-host"))
    with pytest.raises(ValueError, match="receipt"):
        witness(root, state, source)
    (root / "edit").write_text("different code")
    assert cli(*args, "--yes").exit_code == 2
    # lens-batch-stale-fix-test: the changed fix committed, so the clean-tree check passes; the
    # recorded results were for another fix, which a changed fix must renew
    from tests.unit.settings_repo import git

    git(root, "add", "edit")
    git(root, "commit", "-qm", "fix: a different fix")
    with pytest.raises(ValueError, match="stale fix"):
        witness(root, load_run_state(root, "r"), source)
    renewed = cli(*args, "--yes")
    assert renewed.exit_code == 2 and "stale independent review" in renewed.output, renewed.output
