"""One executed unit, one durable result, even if its acknowledgement is lost."""

import subprocess

import pytest
import yaml
from fr.artifacts.commit import CommitOutcome
from fr.run import writes
from fr.run.model import load_run_state, run_path

from tests.unit.test_run_cli import _brief_of
from tests.unit.test_solo_stops import CLI
from tests.unit.test_solo_tickets import start, status


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def record(root, run):
    brief = _brief_of(run("run", "advance", "r").output)
    path = root / brief["record"]["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(brief["record"]["template"])
    return path, ["run", "resolve", "r", "--step", "edit", "--record", str(path)]


def refuse(*args, **kwargs):
    return CommitOutcome(committed=False, reason="injected refusal")


@pytest.mark.parametrize("tracked", [False, True])
def test_refusal_restores_issued_record_and_never_chains(tmp_path, monkeypatch, tracked):
    root, _, run = start(tmp_path)
    path, args = record(root, run)
    if tracked:
        git(root, "add", str(path))
        git(root, "commit", "-qm", "partial record")
    before = path.read_bytes(), run_path(root, "r").read_bytes()
    monkeypatch.setattr(writes, "commit_records", refuse)
    result = run(*args)
    assert result.exit_code == 2 and "not committed" in result.output, result.output
    assert "edit: done" not in result.output
    assert (path.read_bytes(), run_path(root, "r").read_bytes()) == before
    assert status(run)["wake"] == "return or abandon"


def test_cursor_replaced_before_commit_is_neither_published_nor_restored(tmp_path, monkeypatch):
    root, _, run = start(tmp_path)
    path, args = record(root, run)
    cursor = run_path(root, "r")
    other = cursor.read_bytes() + b"# another writer\n"
    original = writes.boundary.prepare
    head = git(root, "rev-parse", "HEAD")

    def compete(*args):
        cursor.write_bytes(other)
        return original(*args)

    monkeypatch.setattr(writes.boundary, "prepare", compete)
    result = run(*args)
    assert result.exit_code == 2 and "cursor bytes" in result.output
    assert path.exists() and cursor.read_bytes() == other
    assert git(root, "rev-parse", "HEAD") == head


def test_interruption_after_commit_is_not_rolled_back(tmp_path, monkeypatch):
    root, _, run = start(tmp_path)
    path, args = record(root, run)
    raw = path.read_bytes()
    original = writes.commit_records

    def lose_ack(*args, **kwargs):
        assert original(*args, **kwargs).committed
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(writes, "commit_records", lose_ack)
        assert run(*args).exit_code != 0
    assert status(run)["step"] == "publish"
    assert not path.exists()
    head = git(root, "rev-parse", "HEAD")
    path.write_bytes(raw)
    assert "already recorded" in run(*args).output
    changed = yaml.safe_load(raw)
    changed["outcome"] = "failed"
    path.write_text(yaml.safe_dump(changed))
    assert run(*args).exit_code == 2
    assert git(root, "rev-parse", "HEAD") == head


def test_failed_cli_completion_leaves_only_uncertain_intent(tmp_path, monkeypatch):
    root, _, run = start(tmp_path, CLI.replace("echo edited", "echo edited >> ../count"))
    commit = writes.commit_records

    def reject_result(*args, **kwargs):
        if (tmp_path / "count").exists():
            return refuse()
        return commit(*args, **kwargs)

    monkeypatch.setattr(writes, "commit_records", reject_result)
    result = run("run", "advance", "r")
    assert result.exit_code == 2 and "done (exit 0)" not in result.output
    assert status(run)["wake"] == "inspect command effect"
    assert run("run", "advance", "r").exit_code == 2
    assert (tmp_path / "count").read_text() == "edited\n"
    assert load_run_state(root, "r").steps["check"].state == "pending"


def test_dirty_product_cannot_be_recorded_as_success(tmp_path):
    root, _, run = start(tmp_path)
    path, args = record(root, run)
    (root / "seed.md").write_text("uncommitted")
    git(root, "add", "seed.md")
    result = run(*args)
    assert result.exit_code == 2 and "uncommitted" in result.output
    assert path.exists() and status(run)["step"] == "edit"
    assert git(root, "diff", "--cached", "--name-only") == "seed.md"


def test_refused_flag_return_does_not_report_success(tmp_path, monkeypatch):
    _, _, run = start(tmp_path)
    ticket = _brief_of(run("run", "advance", "r").output)["unit"]["ticket"]
    monkeypatch.setattr(writes, "commit_records", refuse)
    result = run("run", "resolve", "r", "--step", "edit", "--ticket", ticket, "--state", "done")
    assert result.exit_code == 2 and "edit: done" not in result.output
    assert status(run)["ticket"] == ticket


def test_blocked_record_keeps_its_reason(tmp_path):
    from fr.run import units

    root, _, run = start(tmp_path)
    path, args = record(root, run)
    data = yaml.safe_load(path.read_bytes())
    data.update(outcome="blocked", reason="waiting on an editor")
    path.write_text(yaml.safe_dump(data))
    result = run(*args)
    assert result.exit_code == 0, (result.exception, result.output)
    ticket = units.last_attempt(load_run_state(root, "r"), "step/edit").ticket
    assert ticket.refusal == "blocked" and ticket.reason == "waiting on an editor"


def test_each_command_has_a_distinct_completed_boundary(tmp_path):
    root, _, run = start(tmp_path, CLI.replace("touch ../second", "echo checked"))
    before = git(root, "rev-parse", "HEAD")
    result = run("run", "advance", "r")
    assert result.exit_code == 0, result.output
    boundaries = git(
        root, "log", "--grep=^Fr-Commit: boundary$", "--format=%H", f"{before}..HEAD"
    ).splitlines()
    assert len(boundaries) == 2
    cursor = run_path(root, "r").relative_to(root)
    for commit, step in zip(boundaries, ["check", "edit/one"], strict=True):
        data = yaml.safe_load(git(root, "show", f"{commit}:{cursor}"))
        assert data["steps"][step]["state"] == "done"
        assert data["handoff"]
