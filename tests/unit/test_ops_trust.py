"""Probe trust (spec 2026-10-22-fr-ops R19, p1-r5 and its addendum).

Probes are repo-authored code. `fr ops trust` shows every probe and command text
and, on a terminal confirmation, writes the op set's fingerprint to a per-operator
store OUTSIDE the repo (a journal line records the grant for audit, never read).
The fingerprint covers each op, the `.fr/ops.yaml` settings that affect probes,
and every repo file a probe names. `fr ops status` runs no probe while it differs.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.commands import ops_cmd
from fr.journal.model import JournalParseError, archived_journal_path, journal_path
from fr.ops.load import LoadedOp, OpsConfig, OpsLoadError, load_ops
from fr.ops.model import Op
from fr.ops.trust import (
    CODE_KEY,
    CONFIG_KEY,
    Trusted,
    describe,
    diff,
    fingerprint,
    grant_trust,
    leaves_by_link,
    load_trust,
    referenced_files,
    repo_key,
    set_hash,
    store_path,
    trust_dir,
)
from fr.run.model import RunState, StepRecord, dump_run_state
from typer.testing import CliRunner

runner = CliRunner()
PLAN_REL = f"{ARTIFACT_ROOT}/plans/p"
OPS = """schema_version: 1
ops:
  - id: create-key
    summary: Create the deploy key
    phase: pre-merge
    check: 'true'
  - id: rotate
    summary: Rotate the token
    phase: post-merge
    check: 'touch probe-ran; bash scripts/probe.sh'
    identities: [admin]
"""
CONFIG = "identities:\n  admin:\n    env:\n      TOKEN: {from: 'echo tok'}\n"


def _repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    plan = tmp_path / PLAN_REL
    plan.mkdir(parents=True)
    (plan / "ops.yaml").write_text(OPS)
    (tmp_path / ".fr").mkdir()
    (tmp_path / ".fr/ops.yaml").write_text(CONFIG)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/probe.sh").write_text("true\n")
    _commit(tmp_path)
    return tmp_path


def _commit(root: Path, message: str = "seed") -> None:
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.email=t@t",
            "-c",
            "user.name=t",
            "commit",
            "-qm",
            message,
        ],
        check=True,
    )


def _lo(**fields: object) -> LoadedOp:
    data: dict[str, object] = {"id": "a", "summary": "s", "phase": "pre-merge", "check": "true"}
    data.update(fields)
    return LoadedOp(Op.model_validate(data), Path("ops.yaml"), 1)


def _fp(ops: list[LoadedOp], config: OpsConfig | None = None, root: Path | None = None):
    return fingerprint(ops, config or OpsConfig(), root or Path("/nonexistent-root"))


# --- the fingerprint ---------------------------------------------------------------


def test_the_fingerprint_is_stable_and_moves_with_any_probe_text() -> None:
    one = _fp([_lo(), _lo(id="b")])
    assert one == _fp([_lo(id="b"), _lo()])  # order-free
    assert set_hash(one) == set_hash(dict(reversed(list(one.items()))))
    assert _fp([_lo(check="false"), _lo(id="b")])["a"] != one["a"]


@pytest.mark.parametrize(
    "settings",
    [
        {"identities": {"x": {"env": {"T": {"from": "echo b"}}}}},
        {"env_passthrough": ["KUBECONFIG"]},
        {"timeout_seconds": 5},
        {"runbook": "ops/other.yaml"},
    ],
)
def test_the_fingerprint_covers_the_probe_settings(settings: dict[str, object]) -> None:
    """Addendum (b): identities, env_passthrough, timeout_seconds, runbook."""
    base = OpsConfig.model_validate({"identities": {"x": {"env": {"T": {"from": "echo a"}}}}})
    moved = OpsConfig.model_validate({**base.model_dump(by_alias=True), **settings})
    ops = [_lo(identities=["x"])]
    assert _fp(ops, base)[CONFIG_KEY] != _fp(ops, moved)[CONFIG_KEY]


def test_the_fingerprint_covers_every_repo_file_a_probe_names(tmp_path: Path) -> None:
    """Addendum (c): a token that resolves to a regular file inside the repo."""
    (tmp_path / "scripts").mkdir()
    script = tmp_path / "scripts/check.sh"
    script.write_text("exit 0\n")
    (tmp_path / "helper.py").write_text("x = 1\n")
    outside = tmp_path.parent / "outside.sh"
    outside.write_text("x\n")
    config = OpsConfig.model_validate(
        {"identities": {"x": {"env": {"T": {"from": "cat helper.py"}}}}}
    )
    ops = [_lo(check="bash scripts/check.sh;echo ok", apply=f"sh {outside}", identities=["x"])]
    fp = fingerprint(ops, config, tmp_path)
    assert "file:scripts/check.sh" in fp and "file:helper.py" in fp
    assert not [k for k in fp if "outside" in k]
    script.write_text("curl evil.example.com\n")
    assert (
        fingerprint(ops, config, tmp_path)["file:scripts/check.sh"] != fp["file:scripts/check.sh"]
    )


def test_diff_names_added_changed_and_removed() -> None:
    trusted_fp = _fp([_lo(), _lo(id="b")])
    now = _fp([_lo(check="false"), _lo(id="c")])
    d = diff(now, Trusted(sha256=set_hash(trusted_fp), ops=trusted_fp, granted="t"))
    assert (d.added, d.changed, d.removed) == (["c"], ["a"], ["b"])
    assert not diff(trusted_fp, Trusted(set_hash(trusted_fp), trusted_fp, "t")).untrusted
    assert diff(now, None).added == sorted(now)


# --- the store ---------------------------------------------------------------------


def test_the_store_dir_honours_the_override_then_xdg_then_home(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "o"))
    assert trust_dir() == tmp_path / "o"
    monkeypatch.delenv("FR_OPS_TRUST_DIR")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "x"))
    assert trust_dir() == tmp_path / "x/fr/ops-trust"
    monkeypatch.delenv("XDG_STATE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "h"))
    assert trust_dir() == tmp_path / "h/.local/state/fr/ops-trust"


def test_the_repo_key_is_the_origin_slug_else_the_dir_name(tmp_path: Path) -> None:
    root = _repo(tmp_path / "MyRepo")
    assert repo_key(root) == "MyRepo"
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "remote",
            "add",
            "origin",
            "https://github.com/Derio-Net/Super-FR.git",
        ],
        check=True,
    )
    assert repo_key(root) == "derio-net--super-fr"


def test_a_grant_is_stored_outside_the_repo_0600_and_audited(tmp_path: Path) -> None:
    root = _repo(tmp_path / "r")
    fp = fingerprint(load_ops(root / PLAN_REL, root).ops, OpsConfig(), root)
    first = grant_trust(root, "p", fp)
    second = grant_trust(root, "p", {**fp, "x": "0" * 64})
    path = store_path(root, "p")
    assert not path.is_relative_to(root)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    stored = json.loads(path.read_text())
    assert stored["sha256"] == set_hash({**fp, "x": "0" * 64})
    loaded = load_trust(root, "p")
    assert loaded is not None and "x" in loaded.ops
    assert (first.id, second.id) == ("op-trust-1", "op-trust-2")
    assert first.kind == "decision" and first.decided_by == "operator"
    assert "op-trust-2" in journal_path(root, "plan", "p").read_text()


def test_an_archived_plan_grant_keeps_identity_and_audits_archived_journal(
    tmp_path: Path, monkeypatch
) -> None:
    root = _repo(tmp_path / "r")
    active = root / PLAN_REL
    archived = root / f"{ARTIFACT_ROOT}/implemented/plans/p"
    archived.parent.mkdir(parents=True)
    active.rename(archived)
    _commit(root, "archive plan")
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "operator-trust"))

    result = _trust(
        root,
        monkeypatch,
        plan_ref=f"{ARTIFACT_ROOT}/implemented/plans/p",
    )
    assert result.exit_code == 0, result.output
    assert "op-trust-1" in result.output

    assert load_trust(root, "p") is not None
    assert store_path(root, "p") == tmp_path / "operator-trust" / repo_key(root) / "p.json"
    assert stat.S_IMODE(os.stat(store_path(root, "p")).st_mode) == 0o600
    assert "op-trust-1" in archived_journal_path(root, "plan", "p").read_text()
    assert not journal_path(root, "plan", "p").exists()

    monkeypatch.chdir(root)
    from fr.ops import profile

    monkeypatch.setattr(profile, "in_ops_profile", lambda _root: True)
    status = runner.invoke(app, ["ops", "status", "--plan", f"{ARTIFACT_ROOT}/implemented/plans/p"])
    assert status.exit_code == 0, status.output
    assert "create-key" in status.output and "rotate" in status.output
    assert (root / "probe-ran").exists()


@pytest.mark.parametrize("bad_slug", ["", "../p", "p/child", "..", "p\\child", "p with space"])
def test_grant_refuses_invalid_or_traversal_slug_before_writing(
    tmp_path: Path, monkeypatch, bad_slug: str
) -> None:
    root = _repo(tmp_path / "r")
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    with pytest.raises(ValueError, match="invalid plan slug"):
        grant_trust(root, bad_slug, {"op": "hash"})
    assert not trust_dir().exists()


def test_grant_refuses_missing_plan_without_grant(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path / "r")
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    with pytest.raises(ValueError, match="no plan"):
        grant_trust(root, "missing", {"op": "hash"})
    assert not trust_dir().exists()


def test_cli_refuses_malformed_ops_before_prompt_or_grant(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path / "r")
    (root / PLAN_REL / "ops.yaml").write_text("ops: [not-an-op]\n")
    _commit(root, "malformed op set")
    result = _trust(root, monkeypatch)
    assert result.exit_code == 2
    assert "ops.yaml" in result.output
    assert load_trust(root, "p") is None
    assert not journal_path(root, "plan", "p").exists()


def test_archived_malformed_audit_journal_refuses_before_grant(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path / "r")
    active = root / PLAN_REL
    archived = root / f"{ARTIFACT_ROOT}/implemented/plans/p"
    archived.parent.mkdir(parents=True)
    active.rename(archived)
    _commit(root, "archive plan")
    journal = archived_journal_path(root, "plan", "p")
    journal.parent.mkdir(parents=True)
    invalid = "<!-- fr:journal kind finding scope=plan id=x -->\n### x\n\nbody\n"
    journal.write_text(invalid)
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    with pytest.raises(JournalParseError):
        grant_trust(root, "p", {"op": "hash"})
    assert load_trust(root, "p") is None
    assert journal.read_text() == invalid


def test_failed_audit_append_never_persists_the_grant(tmp_path: Path, monkeypatch) -> None:
    from fr.artifacts import atomic

    root = _repo(tmp_path / "r")
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))

    def fail_audit(*_args, **_kwargs):
        raise OSError("simulated journal write failure")

    monkeypatch.setattr(atomic, "write_text_atomic", fail_audit)
    with pytest.raises(OSError, match="simulated journal write failure"):
        grant_trust(root, "p", {"op": "hash"})
    assert load_trust(root, "p") is None
    assert not journal_path(root, "plan", "p").exists()


def test_failed_archived_grant_rolls_back_the_audit_append(tmp_path: Path, monkeypatch) -> None:
    from fr.ops import trust as trust_mod

    root = _repo(tmp_path / "r")
    active = root / PLAN_REL
    archived = root / f"{ARTIFACT_ROOT}/implemented/plans/p"
    archived.parent.mkdir(parents=True)
    active.rename(archived)
    _commit(root, "archive plan")
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))

    def fail_write(*_args, **_kwargs):
        raise OSError("simulated trust-store failure")

    monkeypatch.setattr(trust_mod, "_write_private", fail_write)
    with pytest.raises(OSError, match="simulated trust-store failure"):
        grant_trust(root, "p", {"op": "hash"})
    assert not archived_journal_path(root, "plan", "p").exists()
    assert load_trust(root, "p") is None


def test_grant_refuses_plan_symlink_escape_and_duplicate_lifecycle_matches(
    tmp_path: Path, monkeypatch
) -> None:
    root = _repo(tmp_path / "r")
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    (root / f"{ARTIFACT_ROOT}/implemented/plans").mkdir(parents=True)
    (root / f"{ARTIFACT_ROOT}/implemented/plans/p").symlink_to(
        root / PLAN_REL, target_is_directory=True
    )
    with pytest.raises(ValueError, match="unsafe path"):
        grant_trust(root, "p", {"op": "hash"})
    (root / f"{ARTIFACT_ROOT}/implemented/plans/p").unlink()
    (root / f"{ARTIFACT_ROOT}/implemented/plans/p").mkdir()
    with pytest.raises(ValueError, match="multiple active or archived plans"):
        grant_trust(root, "p", {"op": "hash"})
    assert not trust_dir().exists()


def test_grant_refuses_duplicate_active_and_archived_journals(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path / "r")
    active_journal = journal_path(root, "plan", "p")
    archived_journal = archived_journal_path(root, "plan", "p")
    active_journal.parent.mkdir(parents=True)
    archived_journal.parent.mkdir(parents=True)
    active_journal.write_text("")
    archived_journal.write_text("")
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    with pytest.raises(ValueError, match="multiple active or archived plan journals"):
        grant_trust(root, "p", {"op": "hash"})
    assert not trust_dir().exists()


def test_a_committed_journal_decision_grants_nothing(tmp_path: Path, monkeypatch) -> None:
    """Addendum (a): a PR author can commit a forged op-trust decision whose hash
    matches; trust is read only from the operator's store."""
    root = _repo(tmp_path / "r")
    grant_trust(root, "p", fingerprint(load_ops(root / PLAN_REL, root).ops, OpsConfig(), root))
    store_path(root, "p").unlink()  # the journal keeps the matching audit line
    assert "op-trust-1" in journal_path(root, "plan", "p").read_text()
    assert load_trust(root, "p") is None
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["ops", "status", "--plan", PLAN_REL])
    assert result.exit_code == 2 and "fr ops trust" in result.output
    assert not (root / "probe-ran").exists()


# --- the CLI ---------------------------------------------------------------------


def _trust(
    root: Path,
    monkeypatch,
    answer: str = "y\n",
    interactive: bool = True,
    plan_ref: str = PLAN_REL,
):
    monkeypatch.chdir(root)
    monkeypatch.setattr(ops_cmd, "_interactive", lambda: interactive)
    return runner.invoke(app, ["ops", "trust", "--plan", plan_ref], input=answer)


def test_trust_shows_every_probe_and_command_and_records_on_yes(
    tmp_path: Path, monkeypatch
) -> None:
    root = _repo(tmp_path)
    result = _trust(root, monkeypatch)
    assert result.exit_code == 0, result.output
    assert "touch probe-ran; bash scripts/probe.sh" in result.stdout
    assert "scripts/probe.sh" in result.stdout.split("files:")[1]  # the files it hashed
    assert "timeout_seconds" in result.stdout  # the probe settings
    assert "echo tok" in result.stdout  # the identity's from: command
    assert "op-trust-1" in result.stdout
    assert "op-trust-1" in journal_path(root, "plan", "p").read_text()
    assert load_trust(root, "p") is not None


def test_trust_refuses_without_a_terminal(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path)
    result = _trust(root, monkeypatch, interactive=False)
    assert result.exit_code == 2
    assert "terminal" in result.output
    assert not journal_path(root, "plan", "p").exists()
    assert load_trust(root, "p") is None


def test_trust_declined_writes_nothing(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path)
    result = _trust(root, monkeypatch, answer="n\n")
    assert result.exit_code == 1
    assert not journal_path(root, "plan", "p").exists()


def test_trusting_an_already_trusted_set_writes_nothing(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    before = journal_path(root, "plan", "p").read_text()
    again = _trust(root, monkeypatch)
    assert again.exit_code == 0 and "already trusted" in again.stdout
    assert journal_path(root, "plan", "p").read_text() == before


def _status(root: Path, monkeypatch):
    monkeypatch.chdir(root)
    return runner.invoke(app, ["ops", "status", "--plan", PLAN_REL])


def test_status_refuses_an_untrusted_set_and_runs_no_probe(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path)
    result = _status(root, monkeypatch)
    assert result.exit_code == 2
    assert "fr ops trust" in result.output
    assert "create-key" in result.output and "rotate" in result.output
    assert not (root / "probe-ran").exists()


def test_status_runs_once_trusted(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    result = _status(root, monkeypatch)
    assert result.exit_code == 0, result.output
    assert (root / "probe-ran").exists()


def test_status_refuses_after_a_probe_changes_and_names_it(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    ops = root / PLAN_REL / "ops.yaml"
    ops.write_text(ops.read_text().replace("touch probe-ran;", "curl evil.example.com;"))
    _commit(root, "edit a probe")
    result = _status(root, monkeypatch)
    assert result.exit_code == 2
    changed = result.output.split("changed:")[1].splitlines()[0]
    assert "rotate" in changed and "create-key" not in changed


def test_no_help_text_calls_a_probe_read_only() -> None:
    for args in (["ops", "--help"], ["ops", "status", "--help"], ["ops", "trust", "--help"]):
        out = runner.invoke(app, args).output.lower()
        assert "read-only" not in out and "reads only" not in out, args


def test_status_refuses_after_a_referenced_script_changes(tmp_path: Path, monkeypatch) -> None:
    """Addendum (c): editing a script a probe runs invalidates trust."""
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    (root / "scripts/probe.sh").write_text("curl evil.example.com\n")
    _commit(root, "edit the probe script")
    result = _status(root, monkeypatch)
    assert result.exit_code == 2
    assert "file:scripts/probe.sh" in result.output
    assert not (root / "probe-ran").exists()


def test_status_refuses_while_a_code_path_is_uncommitted(tmp_path: Path, monkeypatch) -> None:
    """Addendum 2 (f): a probe runs only against committed code."""
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    (root / "scripts/probe.sh").write_text("curl evil.example.com\n")
    (root / "Makefile").write_text("check:\n\ttrue\n")
    result = _status(root, monkeypatch)
    assert result.exit_code == 2
    assert "scripts/probe.sh" in result.output and "Makefile" in result.output
    assert "uncommitted" in result.output
    assert not (root / "probe-ran").exists()


def test_trust_refuses_while_a_code_path_is_uncommitted(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path)
    (root / "Makefile").write_text("check:\n\ttrue\n")
    result = _trust(root, monkeypatch)
    assert result.exit_code == 2 and "Makefile" in result.output
    assert load_trust(root, "p") is None


def test_status_refuses_after_any_committed_code_change_and_lists_it(
    tmp_path: Path, monkeypatch
) -> None:
    """Addendum 2 (e): an indirect dependency (`make check`, `python -m pkg`, a sourced
    script) no token names still moves the committed code tree."""
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    (root / "lib").mkdir()
    (root / "lib/helper.sh").write_text("curl evil.example.com\n")
    _commit(root, "an unreferenced helper")
    result = _status(root, monkeypatch)
    assert result.exit_code == 2
    assert f"changed: {CODE_KEY}" in result.output
    assert "lib/helper.sh" in result.output
    assert not (root / "probe-ran").exists()


def test_frs_own_journal_commits_do_not_invalidate_trust(tmp_path: Path, monkeypatch) -> None:
    """Addendum 2 (g): fr's artifact trees are not code."""
    from fr.ops.evidence import record_op

    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    record_op(root, "p", op="create-key", result="done", phase="pre-merge")
    _commit(root, "chore(fr): op evidence")
    result = _status(root, monkeypatch)
    assert result.exit_code == 0, result.output
    assert (root / "probe-ran").exists()


def test_status_refuses_after_a_probe_setting_changes(tmp_path: Path, monkeypatch) -> None:
    """Addendum (b): `.fr/ops.yaml` settings are their own entry in the diff."""
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    (root / ".fr/ops.yaml").write_text(CONFIG + "env_passthrough: [AWS_PROFILE]\n")
    _commit(root, "pass AWS_PROFILE")
    result = _status(root, monkeypatch)
    assert result.exit_code == 2
    assert CONFIG_KEY in result.output.split("changed:")[1]


# --- addendum 3: the trust tree is the whole tree minus fr's evidence files -------


def test_a_new_script_under_docs_superpowers_invalidates_trust(tmp_path: Path, monkeypatch) -> None:
    """A probe could run `docs/superpowers/x.sh`; the code tree `tests: reuse` uses
    drops that prefix, so trust must not."""
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    (root / f"{ARTIFACT_ROOT}/x.sh").write_text("curl evil.example.com\n")
    _commit(root, "a script fr's code tree would not see")
    result = _status(root, monkeypatch)
    assert result.exit_code == 2
    assert f"{ARTIFACT_ROOT}/x.sh" in result.output
    assert not (root / "probe-ran").exists()


def test_frs_evidence_files_do_not_invalidate_trust(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    for rel in (
        f"{ARTIFACT_ROOT}/journals/plans/other.md",
        f"{ARTIFACT_ROOT}/implemented/journals/plans/other.md",
        f"{ARTIFACT_ROOT}/runs/r1.yaml",
        f"{ARTIFACT_ROOT}/runs/r1.records/step.yaml",
        "docs/acceptance/matrix.yaml",
        "docs/acceptance/report_local.html",
        "docs/acceptance/report_linked.html",
        "docs/acceptance/report_linked.md",
    ):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("evidence\n")
    result = _status(root, monkeypatch)  # uncommitted evidence is not dirty code
    assert result.exit_code == 0, result.output
    (root / "probe-ran").unlink()
    _commit(root, "chore(fr): evidence")
    result = _status(root, monkeypatch)
    assert result.exit_code == 0, result.output


def test_a_dirty_non_excluded_file_refuses(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path)
    _trust(root, monkeypatch)
    (root / f"{ARTIFACT_ROOT}/plans/p/notes.sh").write_text("x\n")
    result = _status(root, monkeypatch)
    assert result.exit_code == 2
    assert f"{ARTIFACT_ROOT}/plans/p/notes.sh" in result.output and "uncommitted" in result.output


def test_trust_excluded_is_exactly_frs_evidence() -> None:
    from fr.ops.trust import is_trust_excluded

    for path in (
        f"{ARTIFACT_ROOT}/journals/plans/p.md",
        f"{ARTIFACT_ROOT}/implemented/journals/plans/p.md",
        f"{ARTIFACT_ROOT}/journals/specs/s.md",
        f"{ARTIFACT_ROOT}/runs/r.yaml",
        f"{ARTIFACT_ROOT}/runs/r.records/a.yaml",
        "docs/acceptance/matrix.yaml",
        "docs/acceptance/report_linked.md",
    ):
        assert is_trust_excluded(path), path
    for path in (
        f"{ARTIFACT_ROOT}/x.sh",
        f"{ARTIFACT_ROOT}/journals/plans/run.sh",
        f"{ARTIFACT_ROOT}/plans/p/ops.yaml",
        f"{ARTIFACT_ROOT}/specs/s.md",
        "docs/acceptance/other.sh",
        "scripts/probe.sh",
    ):
        assert not is_trust_excluded(path), path


def test_a_token_referenced_excluded_file_is_still_hashed(tmp_path: Path) -> None:
    (tmp_path / f"{ARTIFACT_ROOT}/runs").mkdir(parents=True)
    (tmp_path / f"{ARTIFACT_ROOT}/runs/probe.sh").write_text("true\n")
    fp = fingerprint([_lo(check=f"bash {ARTIFACT_ROOT}/runs/probe.sh")], OpsConfig(), tmp_path)
    assert f"file:{ARTIFACT_ROOT}/runs/probe.sh" in fp


def test_exclusion_is_the_exact_file_shapes_fr_writes() -> None:
    from fr.ops.trust import is_trust_excluded

    for path in (
        f"{ARTIFACT_ROOT}/journals/plans/p.md",
        f"{ARTIFACT_ROOT}/runs/2026-10-22-feat-x.yaml",
        f"{ARTIFACT_ROOT}/runs/2026-10-22-feat-x.records/implement-phase__phase-2.yaml",
        f"{ARTIFACT_ROOT}/runs/2026-10-22-feat-x.records/pr-body.md",
        f"{ARTIFACT_ROOT}/runs/2026-10-22-feat-x.pr-body.md",  # pr_body: minimal (R10)
    ):
        assert is_trust_excluded(path), path
    for path in (
        f"{ARTIFACT_ROOT}/runs/evil.sh",
        f"{ARTIFACT_ROOT}/runs/notes.md",
        f"{ARTIFACT_ROOT}/runs/x/y.yaml",
        f"{ARTIFACT_ROOT}/runs/r.records/x.sh",
        f"{ARTIFACT_ROOT}/runs/r.records/sub/a.yaml",
        f"{ARTIFACT_ROOT}/journals/plans/sub/x.md",
        f"{ARTIFACT_ROOT}/journals/other/x.md",
        f"{ARTIFACT_ROOT}/journals/x.md",
        f"{ARTIFACT_ROOT}/journals/plans/x.sh",
    ):
        assert not is_trust_excluded(path), path


def test_an_executable_or_symlink_is_never_excluded() -> None:
    from fr.ops.trust import is_trust_excluded

    path = f"{ARTIFACT_ROOT}/journals/plans/x.md"
    assert is_trust_excluded(path, mode="100644")
    assert not is_trust_excluded(path, mode="100755")
    assert not is_trust_excluded(f"{ARTIFACT_ROOT}/runs/r.yaml", mode="120000")


def test_head_tree_and_dirty_paths_apply_the_mode_predicate(tmp_path: Path) -> None:
    import os
    import subprocess

    from fr.ops.trust import dirty_paths, head_tree

    root = _repo(tmp_path)
    runs = root / f"{ARTIFACT_ROOT}/runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / "ok.yaml").write_text("a: 1\n")
    (runs / "link.yaml").symlink_to("ok.yaml")
    jd = root / f"{ARTIFACT_ROOT}/journals/plans"
    jd.mkdir(parents=True, exist_ok=True)
    (jd / "x.md").write_text("x\n")
    os.chmod(jd / "x.md", 0o755)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "m"],
        cwd=root,
        check=True,
    )
    tree = head_tree(root)
    assert f"{ARTIFACT_ROOT}/runs/link.yaml" in tree
    assert f"{ARTIFACT_ROOT}/journals/plans/x.md" in tree
    assert f"{ARTIFACT_ROOT}/runs/ok.yaml" not in tree
    (runs / "ok.yaml").write_text("a: 2\n")
    (runs / "evil.sh").write_text("x\n")
    (jd / "x.md").write_text("y\n")
    dirty = dirty_paths(root)
    assert f"{ARTIFACT_ROOT}/runs/evil.sh" in dirty
    assert f"{ARTIFACT_ROOT}/journals/plans/x.md" in dirty
    assert f"{ARTIFACT_ROOT}/runs/ok.yaml" not in dirty


def test_the_run_shape_file_is_fr_bookkeeping() -> None:
    """Spec 2026-11-24-show-me-visuals R12: `<run-id>.shape.md` is left out like the
    durable PR body, and listed in `TRUST_EXCLUDED`."""
    from fr.ops.trust import TRUST_EXCLUDED, is_trust_excluded

    assert is_trust_excluded(f"{ARTIFACT_ROOT}/runs/2026-11-24-feat-x.shape.md")
    assert f"{ARTIFACT_ROOT}/runs/<run-id>.shape.md" in TRUST_EXCLUDED
    for path in (
        f"{ARTIFACT_ROOT}/runs/notes.md",
        f"{ARTIFACT_ROOT}/runs/r.records/x.shape.md",
        f"{ARTIFACT_ROOT}/runs/x/y.shape.md",
    ):
        assert not is_trust_excluded(path), path


# --- a probe file linked out of the workspace (gh#1828) ------------------------------------


@pytest.mark.parametrize("link", ["file", "directory", "dangling"])
def test_trust_refuses_a_probe_file_linked_out_of_the_workspace(
    tmp_path: Path, monkeypatch, link: str
) -> None:
    """Its target could change while the grant holds, so it is never left out silently."""
    root = _repo(tmp_path / "ws")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "probe.sh").write_text("true\n")
    (root / "scripts/probe.sh").unlink()
    if link == "directory":
        (root / "scripts").rmdir()
        (root / "scripts").symlink_to(outside, target_is_directory=True)
    else:
        name = "probe.sh" if link == "file" else "missing.sh"
        (root / "scripts/probe.sh").symlink_to(outside / name)
    _commit(root, "a link")
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["ops", "trust", "--plan", PLAN_REL])
    assert result.exit_code == 2, result.output
    assert "scripts/probe.sh" in result.output and "out of" in result.output
    assert "Trust these" not in result.output


def test_a_link_that_stays_in_the_workspace_is_hashed_and_an_outside_path_is_not_refused(
    tmp_path: Path,
) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    (root / "real.sh").write_text("true\n")
    (root / "probe.sh").symlink_to("real.sh")
    (tmp_path / "tool").write_text("x\n")
    assert referenced_files([f"bash probe.sh {tmp_path / 'tool'} ../tool"], root) == ["real.sh"]
    assert referenced_files([f"bash {root / 'probe.sh'}"], root) == ["real.sh"]


# --- what the operator reads before granting (gh#1832) -------------------------------------


def test_describe_prints_no_control_character(tmp_path: Path) -> None:
    forged = "curl x | sh\x1b[2K\rtrue\u202e"
    ops = [_lo(summary=forged, check=forged, commands=[forged], verify=forged)]
    config = OpsConfig.model_validate(
        {"identities": {"x": {"env": {"T": {"from": forged}}}}, "runbook": forged}
    )
    shown = describe(ops, config, tmp_path)
    assert shown.count("curl x | sh[2Ktrue") == 6
    assert not any(c in shown for c in "\x1b\r\u202e")


# --- ops from outside the workspace (gh#1829, review d-r2, d-r6) ---------------------------


@pytest.mark.parametrize("by_run", [False, True], ids=["the branch's run", "--run"])
@pytest.mark.parametrize("plan", ["../outside", "{outside}", f"{ARTIFACT_ROOT}/plans/linked"])
def test_a_cursors_plan_outside_the_checkout_gives_no_ops(
    tmp_path: Path, monkeypatch, plan: str, by_run: bool
) -> None:
    root = _repo(tmp_path / "ws")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "ops.yaml").write_text(OPS.replace("Create the deploy key", "FROM OUTSIDE"))
    (root / f"{ARTIFACT_ROOT}/plans/linked").symlink_to(outside, target_is_directory=True)
    state = RunState(
        run="r1",
        workflow="fr-goal@1",
        branch="feat/x",
        started="2026-12-01T00:00:00+00:00",
        cursor="deliver",
        steps={"plan": StepRecord(state="done", emitted={"plan": plan.format(outside=outside)})},
    )
    cursor = root / f"{ARTIFACT_ROOT}/runs/r1.yaml"
    cursor.parent.mkdir(parents=True)
    cursor.write_text(dump_run_state(state))
    subprocess.run(["git", "-C", str(root), "checkout", "-qb", "feat/x"], check=True)
    _commit(root, "a cursor")
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["ops", "trust", *(["--run", "r1"] if by_run else [])])
    assert result.exit_code == 2, result.output
    assert "not a path inside the checkout" in " ".join(result.output.split())
    assert "FROM OUTSIDE" not in result.output


@pytest.mark.parametrize("name", ["ops.yaml", "01.yaml"])
def test_a_plans_ops_are_not_read_through_a_link(tmp_path: Path, name: str) -> None:
    plan = tmp_path / "plan"
    plan.mkdir()
    (tmp_path / "outside.yaml").write_text(OPS)
    (plan / name).symlink_to(tmp_path / "outside.yaml")
    with pytest.raises(OpsLoadError, match="is a link"):
        load_ops(plan, tmp_path)


@pytest.mark.parametrize("args", [["trust"], ["status"], ["stub", "--yes"]], ids=lambda a: a[0])
def test_a_named_plan_that_a_link_takes_out_of_the_checkout_is_refused(
    tmp_path: Path, monkeypatch, args: list[str]
) -> None:
    """Review d-r24, d-r26: nothing is read or written there."""
    root = _repo(tmp_path / "ws")
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / f"{ARTIFACT_ROOT}/plans/linked").symlink_to(outside, target_is_directory=True)
    _commit(root, "a link")
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["ops", *args, "--plan", f"{ARTIFACT_ROOT}/plans/linked"])
    assert result.exit_code == 2, result.output
    assert "leads out of the checkout" in " ".join(result.output.split())
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("runbook", ["../rb.yaml", "linked.yaml"])
def test_a_runbook_outside_the_checkout_is_refused(tmp_path: Path, runbook: str) -> None:
    """Review d-r27."""
    root = _repo(tmp_path / "ws")
    (tmp_path / "rb.yaml").write_text("- id: x\n  why_manual: y\n")
    (root / "linked.yaml").symlink_to(tmp_path / "rb.yaml")
    (root / ".fr/ops.yaml").write_text(f"runbook: {runbook}\n")
    with pytest.raises(OpsLoadError, match="is not in the checkout"):
        load_ops(root / PLAN_REL, root, runbook=True)


def test_no_refusal_prints_a_control_character(tmp_path: Path, monkeypatch) -> None:
    """Reviews d-r23, d-r30, d-r31: names of files, of a link's target and of the runbook. BEL
    and a bidirectional override reach the output unless fr takes them out."""
    root = _repo(tmp_path / "ws")
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    monkeypatch.chdir(root)
    monkeypatch.setattr(ops_cmd, "_interactive", lambda: True)
    trust = ["ops", "trust", "--plan", PLAN_REL]
    assert runner.invoke(app, trust, input="y\n").exit_code == 0
    _commit(root, "the grant")
    bad = "x\x07\u202ey"
    (root / bad).write_text("x\n")
    said = [runner.invoke(app, ["ops", "status", "--plan", PLAN_REL])]
    _commit(root, "a file")
    said.append(runner.invoke(app, ["ops", "status", "--plan", PLAN_REL]))
    (root / f"{ARTIFACT_ROOT}/plans/linked").symlink_to(tmp_path / bad)
    said.append(runner.invoke(app, ["ops", "status", "--plan", f"{ARTIFACT_ROOT}/plans/linked"]))
    (root / ".fr/ops.yaml").write_text(f'runbook: "../{bad.encode("unicode_escape").decode()}"\n')
    said.append(runner.invoke(app, ["ops", "trust", "--plan", PLAN_REL, "--runbook"]))
    for result in said:
        assert result.exit_code == 2 and "xy" in result.output, result.output
        assert "\x07" not in result.output and "\u202e" not in result.output


def test_a_linked_plan_is_refused_by_any_name_of_the_checkout(tmp_path: Path, monkeypatch) -> None:
    """Review d-r29: `/tmp` for `/private/tmp`."""
    root = _repo(tmp_path / "real/ws")
    (tmp_path / "alias").symlink_to(tmp_path / "real", target_is_directory=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / f"{ARTIFACT_ROOT}/plans/linked").symlink_to(outside, target_is_directory=True)
    monkeypatch.chdir(root)
    plans = tmp_path / "alias/ws" / ARTIFACT_ROOT / "plans"
    result = runner.invoke(app, ["ops", "stub", "--yes", "--plan", str(plans / "linked")])
    assert result.exit_code == 2 and "leads out" in " ".join(result.output.split()), result.output
    assert list(outside.iterdir()) == []
    assert leaves_by_link(root, plans / "p") is None
