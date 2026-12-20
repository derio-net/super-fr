"""#2123: verify and tear down against real local git histories, never a live forge."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fr.isolation.reap import ReapRefused
from fr.isolation.types import load_state

from tests.unit.test_isolation import (
    _ID,
    _commit_in_worktree,
    _git_out,
    _upped,
    _worktree_remove_calls,
)


def _land(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str):
    repo, runner, target, state = _upped(tmp_path, monkeypatch)
    wt = state.worktree
    if mode == "edit":
        _commit_in_worktree(wt, "README.md", "changed\n")
    else:
        _git_out(wt, "rm", "README.md")
        _git_out(wt, *_ID, "commit", "-qm", "delete")
    head = _git_out(wt, "rev-parse", "HEAD")
    _git_out(wt, "push", "origin", state.branch)
    if mode == "merge":
        _git_out(repo, *_ID, "merge", "--no-ff", "--no-edit", state.branch)
    elif mode == "discard":
        _git_out(repo, *_ID, "merge", "--no-ff", "--no-edit", "-s", "ours", state.branch)
    else:
        _git_out(repo, *_ID, "merge", "--squash", state.branch)
        _git_out(repo, *_ID, "commit", "-qm", "squash")
    landed = _git_out(repo, "rev-parse", "HEAD")
    if mode == "revert":
        _git_out(repo, *_ID, "revert", "--no-edit", "HEAD")
    if mode == "discard":
        _git_out(repo, "rm", "README.md")
        _git_out(repo, *_ID, "commit", "-qm", "unrelated deletion")
    _commit_in_worktree(repo, "README.md", "replacement\n")
    _git_out(repo, "push", "origin", "main")
    pr = {
        "state": "MERGED",
        "baseRefName": "main",
        "headRefName": state.branch,
        "headRefOid": head,
        "isCrossRepository": False,
        "mergeCommit": {"oid": landed},
    }
    runner.pr_by_branch = {state.branch: json.dumps(pr)}
    return repo, runner, target, state, pr


@pytest.mark.parametrize("mode", ["merge", "squash", "edit"])
def test_verify_live_and_reaped_distinguish_superseded(tmp_path, monkeypatch, mode):
    _, runner, target, state, _ = _land(tmp_path, monkeypatch, mode)
    if mode == "merge":  # No forge commit identity needed for a direct Git landing.
        runner.pr_by_branch = {state.branch: '{"state":"MERGED"}'}
    for result in (
        target.verify_merge(state, "main"),
        target.verify_merge_reaped(state.branch, "main"),
    ):
        assert result["verified"] and result["missing"] == []
        assert result["superseded"] == ["README.md"]


@pytest.mark.parametrize("mode", ["merge", "squash", "edit"])
def test_down_removes_only_the_clean_landed_workspace(tmp_path, monkeypatch, mode):
    repo, runner, target, state, _ = _land(tmp_path, monkeypatch, mode)
    if mode == "merge":
        runner.pr_by_branch = {}
    assert target.down_refusal(state) is None
    report = target.down(state)
    assert report.superseded == ["README.md"]
    assert not state.worktree.exists() and load_state(repo, state.branch) is None
    assert (repo / "README.md").read_text() == "replacement\n"


@pytest.mark.parametrize(
    "case",
    [
        "revert",
        "discard",
        "unrelated",
        "wrong-base",
        "fork",
        "wrong-name",
        "wrong-head",
        "wrong-commit",
        "old-pr",
        "local",
        "remote",
        "dirty",
        "edit-wrong-base",
        "reused",
    ],
)
def test_down_keeps_unproven_or_live_work(tmp_path, monkeypatch, case):
    mode = case if case in ("revert", "discard") else "squash"
    if case == "edit-wrong-base":
        mode = "edit"
    repo, runner, target, state, pr = _land(tmp_path, monkeypatch, mode)
    if case == "unrelated":
        pr = {"state": "MERGED"}  # An identical deletion alone proves nothing.
    elif case in ("wrong-base", "edit-wrong-base"):
        pr["baseRefName"] = "other"
    elif case == "fork":
        pr["isCrossRepository"] = True
    elif case == "wrong-name":
        pr["headRefName"] = "other"
    elif case == "wrong-head":
        pr["headRefOid"] = state.base_sha
    elif case == "wrong-commit":
        pr["mergeCommit"] = {"oid": _git_out(repo, "rev-parse", "HEAD")}
    elif case == "old-pr":
        pr["mergedAt"] = "2000-01-01T00:00:00Z"
    elif case == "reused":
        _git_out(state.worktree, *_ID, "commit", "--amend", "-qm", "different branch incarnation")
    elif case == "local":
        _commit_in_worktree(state.worktree, "late.txt")
    elif case == "remote":
        _git_out(repo, "checkout", "-qb", "other-clone", state.branch)
        _commit_in_worktree(repo, "remote.txt")
        _git_out(repo, "push", "origin", f"HEAD:refs/heads/{state.branch}")
    elif case == "dirty":
        (state.worktree / "untracked").write_text("keep\n")
    runner.pr_by_branch = {state.branch: json.dumps(pr)}
    if case != "dirty":
        result = target.verify_merge(state, "main")
        assert not result["verified"] and result["missing"]
        assert not set(result["superseded"]).intersection(result["missing"])
    with pytest.raises(ReapRefused):
        target.down(state)
    assert _worktree_remove_calls(runner) == []
    assert state.worktree.is_dir() and load_state(repo, state.branch) is not None
