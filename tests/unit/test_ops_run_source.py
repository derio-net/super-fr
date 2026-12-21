"""Planless operations run through `fr ops --run` against the pin the debug step recorded
(spec 2026-12-batch-workflow-solo §D): trust, status, apply, attest and prove read the run's
declaration, record in its debug journal, and refuse a changed declaration, a grant made for
another one or on another host, and evidence that is not this run's own."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.unit.test_solo_debug import _delivering

OPS = {
    "schema_version": 1,
    "ops": [
        {"id": "enable", "phase": "pre-merge", "summary": "Enable the flag", "check": "proof"},
        {
            "id": "deploy",
            "phase": "post-merge",
            "summary": "Deploy it",
            "check": "test -f ../deployed",
            "apply": "touch ../deployed",
            "needs": ["enable"],
        },
    ],
}


class Prompt:
    def has_terminal(self) -> bool:
        return True

    def confirm(self, text: str) -> bool:
        return True


def _commit(root: Path) -> None:
    for args in (["add", "-A"], ["commit", "-qm", "fixture", "--allow-empty"]):
        subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "-C", str(root), *args],
            check=True,
            capture_output=True,
        )


@pytest.fixture()
def fix(tmp_path, monkeypatch):
    from fr.commands import ops_cmd

    root, cli = _delivering(tmp_path, monkeypatch, OPS)
    _commit(root)
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    monkeypatch.setattr("fr.ops.profile.in_ops_profile", lambda *a, **k: True)
    monkeypatch.setattr(ops_cmd, "_prompt", Prompt)
    monkeypatch.setattr(ops_cmd, "_interactive", lambda: True)
    return root, cli


def _debug_journal(root: Path) -> str:
    from fr.artifacts.layout import repo_rel

    return (root / repo_rel("journal-debug", "bug")).read_text()


def _trust(cli) -> None:
    granted = cli("ops", "trust", "--run", "r")
    assert granted.exit_code == 0, granted.output
    assert "trusted: op-trust-1" in granted.output


def test_pre_and_post_ops_run_from_the_pinned_declaration(fix, monkeypatch) -> None:
    root, cli = fix
    untrusted = cli("ops", "status", "--run", "r")
    assert untrusted.exit_code == 2 and "fr ops trust --run r" in untrusted.output, untrusted.output
    monkeypatch.setattr("typer.confirm", lambda *a, **k: True)
    _trust(cli)
    assert "op-trust-1" in _debug_journal(root)
    _commit(root)
    status = cli("ops", "status", "--run", "r")
    assert "enable" in status.output and "deploy" in status.output, status.output
    proved = cli("ops", "prove", "enable", "--run", "r", "--note", "flag is on")
    assert proved.exit_code == 0, proved.output
    early = cli("ops", "apply", "deploy", "--run", "r", "--yes")  # review p5-r2: not merged
    assert early.exit_code == 2 and "only once it merged" in early.output, early.output
    assert not (root.parent / "deployed").exists()
    # the merge, its ops-pre pass and the landing order are `test_planless_post_merge.py`'s;
    # here the pinned post-merge op runs once they hold
    from fr.commands import ops_cmd

    monkeypatch.setattr(ops_cmd, "_require_post_merge_ready", lambda *a: None)
    applied = cli("ops", "apply", "deploy", "--run", "r", "--yes")
    assert applied.exit_code == 0, applied.output
    journal = _debug_journal(root)
    assert "op enable: proof" in journal and "op deploy: done" in journal
    assert "scope=debug" in journal and "scope=plan" not in journal
    assert (root.parent / "deployed").exists()
    again = cli("ops", "status", "--run", "r", "--json")
    assert again.exit_code == 0, again.output


def test_a_changed_declaration_at_the_same_head_runs_nothing(fix, monkeypatch) -> None:
    from fr.artifacts.layout import layout_for
    from fr.run.followup import declaration_path

    root, cli = fix
    monkeypatch.setattr("typer.confirm", lambda *a, **k: True)
    _trust(cli)
    _commit(root)
    path = declaration_path(layout_for(root), "r")
    path.write_text(path.read_text().replace("touch ../deployed", "touch ../elsewhere"))
    _commit(root)  # the head moves nothing the pin trusts but the declaration
    for verb in (("status",), ("apply", "deploy", "--yes"), ("trust",)):
        refused = cli("ops", *verb, "--run", "r")
        assert refused.exit_code == 2, (verb, refused.output)
        assert "followup" in refused.output, refused.output
    assert not (root.parent / "elsewhere").exists()


def test_the_ops_loaded_and_trusted_are_the_bytes_the_pin_checked(fix, monkeypatch) -> None:
    """l-security-r3: a declaration swapped after the pin check (the window between the check
    and the parse) is never what loads or what the trust tree fingerprints; the next check
    of the file refuses it."""
    from fr.ops import trust
    from fr.ops.source import OpsSource, SourceError, run_source

    root, _ = fix
    source = run_source(root, "r")
    assert source.carrier is not None and source.declaration is not None
    pinned_blob = trust._blob(source.declaration.encode())
    source.carrier.write_text(source.declaration.replace("touch ../deployed", "touch ../elsewhere"))
    with monkeypatch.context() as m:  # the check passed; the swap lands before the parse
        m.setattr(OpsSource, "check", lambda self: None)
        (deploy,) = [lo.op for lo in source.load().ops if lo.op.id == "deploy"]
        assert deploy.apply == "touch ../deployed"
        assert source.trust_tree()[f"{trust.ARTIFACT_PREFIX}followup"] == pinned_blob
    with pytest.raises(SourceError, match="followup changed"):
        source.load()


def test_a_fresh_host_or_another_runs_grant_is_no_trust(fix, monkeypatch, tmp_path) -> None:
    import json

    from fr.ops.trust import store_path

    root, cli = fix
    monkeypatch.setattr("typer.confirm", lambda *a, **k: True)
    _trust(cli)
    _commit(root)
    grant = json.loads(store_path(root, "run--r").read_text())
    assert grant["ops"]["source:followup"]
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "another-host"))
    fresh = cli("ops", "apply", "deploy", "--run", "r", "--yes")
    assert fresh.exit_code == 2 and "never trusted" in fresh.output, fresh.output
    # a plan's grant, or one keyed by another run, is never this run's
    other = store_path(root, "run--other")
    other.parent.mkdir(parents=True, exist_ok=True)
    other.write_text(json.dumps(grant))
    assert cli("ops", "status", "--run", "r").exit_code == 2
    assert not (root.parent / "deployed").exists()


def test_only_this_runs_own_journal_is_evidence(fix, monkeypatch) -> None:
    from fr.artifacts.layout import repo_rel
    from fr.journal.model import JournalEntry, append_journal_entry, op_body

    root, cli = fix
    monkeypatch.setattr("typer.confirm", lambda *a, **k: True)
    _trust(cli)
    foreign = JournalEntry(
        kind="op",
        scope="debug",
        id="op-enable-1",
        created="2026-12-20T00:00:00+00:00",
        title="op enable: proof",
        body=op_body(op="enable", result="proof", reason="someone else's"),
    )
    append_journal_entry(root / repo_rel("journal-debug", "other"), "other", foreign)
    _commit(root)
    rows = cli("ops", "status", "enable", "--run", "r", "--json")
    assert '"label": "DONE' not in rows.output, rows.output


def test_run_and_plan_are_one_source_each(fix) -> None:
    _, cli = fix
    both = cli("ops", "status", "--run", "r", "--plan", "x")
    assert both.exit_code == 2
    unknown = cli("ops", "status", "--run", "nope")
    assert unknown.exit_code == 2 and "nope" in unknown.output
    runbook = cli("ops", "status", "--run", "r", "--runbook")
    assert runbook.exit_code == 2 and "named plan" in runbook.output


def test_after_merge_debug_records_have_their_own_part() -> None:
    from fr.artifacts.clean_layout import _after_role, below

    fid = "2026-12-fix"
    rel = below("journal-debug", f"{fid}--bug", fid, "2026-12", None, after=True)
    assert rel == "after-merge/debug-journal-bug.md"
    assert _after_role(fid, "2026-12", rel.split("/")[1:]) == (
        "journal-debug",
        f"{fid}--bug",
        "",
    )
