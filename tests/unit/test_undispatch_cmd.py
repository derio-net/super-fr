"""`fr undispatch` — inverse of dispatch (2026-06-05 spec, Phase 6)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.commands import undispatch_cmd
from typer.testing import CliRunner

from tests.fixture_loader import unit_fixture
from tests.unit.fakes import FakeGhClient

FIXTURE = unit_fixture("v2_plan_minimal")
REPO = "derio-net/superpowers-for-vk"


def _dispatched_plan_repo(tmp_path: Path, settings: str | None = None) -> Path:
    """Plan with phase 1 dispatched to issue #7 (and *settings* as `.fr/settings.yaml`)."""
    if settings is not None:
        (tmp_path / ".fr").mkdir()
        (tmp_path / ".fr" / "settings.yaml").write_text(settings)
    plan_dir = tmp_path / ARTIFACT_ROOT / "plans" / "2026-05-09-fixture-minimal"
    shutil.copytree(FIXTURE, plan_dir)
    phase = plan_dir / "01.yaml"
    phase.write_text(
        phase.read_text().replace(
            "tracking_issue: null",
            f"tracking_issue: https://github.com/{REPO}/issues/7",
        )
    )
    for cmd in (
        ["git", "init", "-q"],
        ["git", "add", "-A"],
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x"],
    ):
        subprocess.run(cmd, cwd=tmp_path, check=True)
    return plan_dir


def _invoke(monkeypatch, tmp_path, gh, argv):
    monkeypatch.setattr(undispatch_cmd, "_make_gh_client", lambda: gh)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FR_REPO_ROOT", str(tmp_path))
    return CliRunner().invoke(app, argv)


def test_undispatch_dry_run_lists_actions_without_mutating(tmp_path, monkeypatch):
    plan_dir = _dispatched_plan_repo(tmp_path)
    gh = FakeGhClient()
    gh.add_issue(REPO, 7, state="OPEN")
    result = _invoke(monkeypatch, tmp_path, gh, ["undispatch", str(plan_dir.relative_to(tmp_path))])
    assert result.exit_code == 0, result.output
    assert "would close" in result.output
    assert "issues/7" in result.output
    assert gh.attempted_mutations == 0
    assert "tracking_issue: https" in (plan_dir / "01.yaml").read_text()
    assert "dry-run" in result.output


@pytest.mark.parametrize("args", [[], ["--yes"]])
def test_undispatch_retains_parent_without_comment(tmp_path, monkeypatch, args):
    from fr.issue_relations import QualifiedIssue

    plan_dir = _dispatched_plan_repo(tmp_path)
    gh = FakeGhClient()
    gh.add_issue(REPO, 7)
    gh.add_issue(REPO, 1191, parent=QualifiedIssue(REPO, 7))
    result = _invoke(monkeypatch, tmp_path, gh, ["undispatch", str(plan_dir), *args])
    assert result.exit_code == 4 and "#1191" in result.output, result.output
    assert "would close" not in result.output and "null tracking_issue" not in result.output
    assert gh.attempted_mutations == 0
    assert "tracking_issue: https" in (plan_dir / "01.yaml").read_text()


def test_undispatch_preview_cannot_promise_a_close_on_incomplete_reads(tmp_path, monkeypatch):
    plan_dir = _dispatched_plan_repo(tmp_path)
    gh = FakeGhClient()
    gh.add_issue(REPO, 7)

    def incomplete(repo, number):
        raise RuntimeError("child page unavailable")

    monkeypatch.setattr(gh, "list_sub_issues", incomplete)
    result = _invoke(monkeypatch, tmp_path, gh, ["undispatch", str(plan_dir)])
    assert result.exit_code == 4 and "#7" in result.output, result.output
    assert "would close" not in result.output and "null tracking_issue" not in result.output
    assert not gh.attempted_mutations
    assert "tracking_issue: https" in (plan_dir / "01.yaml").read_text()


def test_undispatch_yes_closes_with_comment_and_nulls_field(tmp_path, monkeypatch):
    plan_dir = _dispatched_plan_repo(tmp_path)
    gh = FakeGhClient()
    gh.add_issue(REPO, 7, state="OPEN")
    result = _invoke(
        monkeypatch,
        tmp_path,
        gh,
        ["undispatch", str(plan_dir.relative_to(tmp_path)), "--yes"],
    )
    assert result.exit_code == 0, result.output
    comments = [c for c in gh.calls if c[0] == "comment_issue"]
    assert len(comments) == 1
    assert "fr undispatch" in comments[0][1]["body"]
    assert "2026-05-09-fixture-minimal" in comments[0][1]["body"]
    closes = [c for c in gh.calls if c[0] == "edit_issue_state"]
    assert len(closes) == 1
    assert closes[0][1]["state"] == "CLOSED"
    assert closes[0][1]["reason"] == "not planned"
    assert "tracking_issue: null" in (plan_dir / "01.yaml").read_text()


def test_undispatch_is_idempotent(tmp_path, monkeypatch):
    """Re-run after success: already-closed Issue and already-null field
    are skipped, exit 0."""
    plan_dir = _dispatched_plan_repo(tmp_path)
    gh = FakeGhClient()
    gh.add_issue(REPO, 7, state="OPEN")
    first = _invoke(
        monkeypatch,
        tmp_path,
        gh,
        ["undispatch", str(plan_dir.relative_to(tmp_path)), "--yes"],
    )
    assert first.exit_code == 0
    second = _invoke(
        monkeypatch,
        tmp_path,
        gh,
        ["undispatch", str(plan_dir.relative_to(tmp_path)), "--yes"],
    )
    assert second.exit_code == 0, second.output
    assert "nothing to undispatch" in second.output.lower()
    # No second close/comment fired.
    assert len([c for c in gh.calls if c[0] == "edit_issue_state"]) == 1
    assert len([c for c in gh.calls if c[0] == "comment_issue"]) == 1


@pytest.mark.parametrize("deleted", [False, True])
def test_undispatch_previews_only_clear_for_a_settled_issue(tmp_path, monkeypatch, deleted):
    plan_dir = _dispatched_plan_repo(tmp_path)
    gh = FakeGhClient()
    if not deleted:
        gh.add_issue(REPO, 7, state="CLOSED")
    result = _invoke(monkeypatch, tmp_path, gh, ["undispatch", str(plan_dir)])
    assert result.exit_code == 0, result.output
    assert "null tracking_issue" in result.output and "would close" not in result.output
    assert not gh.attempted_mutations
    assert "tracking_issue: https" in (plan_dir / "01.yaml").read_text()


def test_undispatch_skips_already_closed_issue_but_nulls_field(tmp_path, monkeypatch):
    plan_dir = _dispatched_plan_repo(tmp_path)
    gh = FakeGhClient()
    gh.add_issue(REPO, 7, state="CLOSED")
    result = _invoke(
        monkeypatch,
        tmp_path,
        gh,
        ["undispatch", str(plan_dir.relative_to(tmp_path)), "--yes"],
    )
    assert result.exit_code == 0, result.output
    assert [c for c in gh.calls if c[0] == "edit_issue_state"] == []
    assert "tracking_issue: null" in (plan_dir / "01.yaml").read_text()


def test_undispatch_accumulates_gh_failures_exit_4(tmp_path, monkeypatch):
    plan_dir = _dispatched_plan_repo(tmp_path)
    gh = FakeGhClient()
    gh.add_issue(REPO, 7, state="OPEN")
    gh.fail_on_mutation = 0  # first mutation (the comment) raises
    result = _invoke(
        monkeypatch,
        tmp_path,
        gh,
        ["undispatch", str(plan_dir.relative_to(tmp_path)), "--yes"],
    )
    assert result.exit_code == 4, result.output
    assert "failure" in result.output.lower()
    # tracking_issue retained so the retry can find the Issue again.
    assert "tracking_issue: https" in (plan_dir / "01.yaml").read_text()


def test_undispatch_clears_field_when_issue_deleted(tmp_path, monkeypatch):
    """A DELETED upstream Issue is terminal — undispatch clears the field
    instead of looping at exit 4 forever (review finding, 2026-06-06)."""
    plan_dir = _dispatched_plan_repo(tmp_path)
    gh = FakeGhClient()  # issue #7 never added -> view_issue raises KeyError
    result = _invoke(
        monkeypatch,
        tmp_path,
        gh,
        ["undispatch", str(plan_dir.relative_to(tmp_path)), "--yes"],
    )
    assert result.exit_code == 0, result.output
    assert "no longer exists" in result.output
    assert "tracking_issue: null" in (plan_dir / "01.yaml").read_text()


def test_p3_r5_comments_off_closes_with_no_comment(tmp_path, monkeypatch):
    """R9: under `forge.comments: off` undispatch closes the issue and posts nothing."""
    plan_dir = _dispatched_plan_repo(tmp_path, settings="forge:\n  comments: 'off'\n")
    gh = FakeGhClient()
    gh.add_issue(REPO, 7, state="OPEN")
    result = _invoke(
        monkeypatch, tmp_path, gh, ["undispatch", str(plan_dir.relative_to(tmp_path)), "--yes"]
    )
    assert result.exit_code == 0, result.output
    assert [c for c in gh.calls if c[0] == "comment_issue"] == []
    (close,) = [c[1] for c in gh.calls if c[0] == "edit_issue_state"]
    assert close["state"] == "CLOSED" and close["reason"] == "not planned"
