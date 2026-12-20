"""#2123: verify and tear down against real local git histories, never a live forge."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.isolation import landing, local
from fr.isolation.reap import ReapRefused
from fr.isolation.runner import subprocess_runner
from fr.isolation.types import IsolationError, load_state

from tests.unit.test_isolation import (
    _ID,
    _commit_in_worktree,
    _git_out,
    _upped,
    _worktree_remove_calls,
)


@pytest.fixture(autouse=True)
def _product(monkeypatch):
    # The Git transport stays a local bare repository. Only the identity that
    # a real origin would supply to the forge comparison is synthetic.
    monkeypatch.setattr(
        landing, "_origin_url", lambda *args: "https://git.example.invalid/group/product.git"
    )


def _land(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str):
    repo, runner, target, state = _upped(tmp_path, monkeypatch)
    wt = state.worktree
    if mode == "edit":
        _commit_in_worktree(wt, "README.md", "changed\n")
    else:
        _git_out(wt, "rm", "README.md")
        _git_out(wt, *_ID, "commit", "-qm", "delete")
    if mode == "ff":
        _commit_in_worktree(wt, "other")
    head = _git_out(wt, "rev-parse", "HEAD")
    _git_out(wt, "push", "origin", state.branch)
    if mode == "ff":
        _git_out(repo, "merge", "--ff-only", state.branch)
    elif mode == "gitlab":
        _git_out(repo, "checkout", "-qb", "squashed")
        _git_out(repo, *_ID, "merge", "--squash", state.branch)
        _git_out(repo, *_ID, "commit", "-qm", "squash")
        _git_out(repo, "checkout", "-q", "main")
        _git_out(repo, *_ID, "merge", "--no-ff", "--no-edit", "squashed")
    elif mode == "merge":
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
        "url": "https://git.example.invalid/group/product/pull/42",
        "baseRefName": "main",
        "headRefName": state.branch,
        "headRefOid": head,
        "isCrossRepository": False,
        "mergeCommit": {"oid": landed},
    }
    if mode == "gitlab":
        pr["squashCommit"] = {"oid": _git_out(repo, "rev-parse", "squashed")}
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


@pytest.mark.parametrize("mode", ["merge", "squash", "edit", "ff", "gitlab"])
def test_down_removes_only_the_clean_landed_workspace(tmp_path, monkeypatch, mode):
    repo, runner, target, state, _ = _land(tmp_path, monkeypatch, mode)
    if mode == "merge":
        runner.pr_by_branch = {}
        # The close-out requires a MERGED PR even when Git proves enough for down.
        result = target.verify_merge(state, "main")
        assert not result["verified"] and result["pr_state"] is None
        assert result["superseded"] == ["README.md"]
    else:
        assert target.verify_merge(state, "main")["verified"]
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


@pytest.mark.parametrize("remote", [False, True])
def test_restoring_the_fork_does_not_hide_a_new_tip(tmp_path, monkeypatch, remote):
    repo, runner, target, state, _ = _land(tmp_path, monkeypatch, "squash")
    if remote:
        _git_out(repo, "checkout", "-qb", "other-clone", state.branch)
    _commit_in_worktree(repo if remote else state.worktree, "README.md", "x\n")
    if remote:
        _git_out(repo, "push", "origin", f"HEAD:refs/heads/{state.branch}")
    assert not target.verify_merge(state, "main")["verified"]
    with pytest.raises(ReapRefused):
        target.down(state)
    assert not _worktree_remove_calls(runner)


@pytest.mark.parametrize(
    "path", ["ordinary.txt", "*.txt", "a[1].txt", "a?.txt", ":gone", ":(literal)gone"]
)
def test_discarded_deletion_cannot_borrow_a_siblings_lines(tmp_path, monkeypatch, path):
    repo, runner, target, state = _upped(tmp_path, monkeypatch)
    _commit_in_worktree(repo, path, "shared\nextra\nunique\n")
    wt = state.worktree
    _git_out(wt, "merge", "--ff-only", "main")
    (wt / path).unlink()
    _commit_in_worktree(wt, "a1.txt", "shared\nextra\n")
    _git_out(repo, *_ID, "merge", "--no-ff", "--no-edit", "-s", "ours", state.branch)
    _commit_in_worktree(repo, "a1.txt", "shared\nextra\n")
    _git_out(repo, "push", "origin", "main")
    runner.pr_by_branch = {state.branch: '{"state":"MERGED"}'}
    assert target.verify_merge(state, "main")["missing"] == [path]
    with pytest.raises(ReapRefused):
        target.down(state)


@pytest.mark.parametrize("mode", ["discard", "squash", "merge", "directory"])
def test_only_the_landing_can_supply_a_superseded_edit(tmp_path, monkeypatch, mode):
    repo, runner, target, state = _upped(tmp_path, monkeypatch)
    _commit_in_worktree(state.worktree, "README.md", "topic\n")
    # Same blob, NOT the same commit even if the commits share a timestamp.
    _git_out(state.worktree, *_ID, "commit", "--amend", "-qm", "topic edit")
    if mode != "directory":
        _commit_in_worktree(repo, "README.md", "topic\n")
        _commit_in_worktree(repo, "README.md", "unrelated\n")
    if mode == "squash":
        _commit_in_worktree(repo, "other", "squash omitted the edit\n")
    else:
        strategy = ["-X", "theirs"] if mode == "merge" else ["-s", "ours"]
        _git_out(repo, *_ID, "merge", "--no-ff", "--no-edit", *strategy, state.branch)
    pr = {
        "state": "MERGED",
        "headRefName": state.branch,
        "baseRefName": "main",
        "url": "https://git.example.invalid/group/product/pull/42",
        "isCrossRepository": False,
        "headRefOid": _git_out(state.worktree, "rev-parse", "HEAD"),
        "mergeCommit": {"oid": _git_out(repo, "rev-parse", "HEAD")},
    }
    runner.pr_by_branch = {state.branch: json.dumps(pr)}
    if mode == "directory":
        (repo / "README.md").unlink()
        (repo / "README.md").mkdir()
        _commit_in_worktree(repo, "README.md/item", "topic\n")
        (repo / "README.md/item").unlink()
        (repo / "README.md").rmdir()
    _commit_in_worktree(repo, "README.md", "replacement\n")
    _git_out(repo, "push", "origin", "main")
    result = target.verify_merge(state, "main")
    assert result["verified"] is (mode == "merge")
    if mode == "merge":
        assert target.down(state).superseded == ["README.md"]
    else:
        assert result["missing"] == ["README.md"]
        with pytest.raises(ReapRefused):
            target.down(state)


def test_restored_rename_source_is_not_silently_skipped(tmp_path, monkeypatch):
    repo, runner, target, state = _upped(tmp_path, monkeypatch)
    (state.worktree / "README.md").rename(state.worktree / "moved")
    _commit_in_worktree(state.worktree, "moved", "x\n")
    _git_out(repo, *_ID, "merge", "--no-ff", "--no-edit", state.branch)
    _commit_in_worktree(repo, "README.md", "x\n")
    _git_out(repo, "push", "origin", "main")
    runner.pr_by_branch = {state.branch: '{"state":"MERGED"}'}
    assert target.verify_merge(state, "main")["missing"] == ["README.md"]
    with pytest.raises(ReapRefused):
        target.down(state)


def test_uncertain_remote_never_suggests_forcing_down(tmp_path, monkeypatch):
    _, _, target, state, _ = _land(tmp_path, monkeypatch, "squash")
    monkeypatch.setattr(target, "_branch_refs", lambda *args: ([state.branch], False))
    with pytest.raises(ReapRefused, match="could not confirm") as exc:
        target.down(state)
    assert "--force" not in str(exc.value)


@pytest.mark.parametrize(
    "case", ["other-repo", "file", "other-host", "other-group", "other-port", "no-url"]
)
def test_squash_needs_the_actual_origin(tmp_path, monkeypatch, case):
    repo, runner, target, state, pr = _land(tmp_path, monkeypatch, "squash")
    if case == "file":
        monkeypatch.setattr(landing, "_origin_url", lambda *args: "file:///group/product.git")
    elif case == "no-url":
        del pr["url"]
    else:
        pr["url"] = {
            "other-repo": "https://git.example.invalid/group/other/pull/42",
            "other-host": "https://elsewhere.invalid/group/product/pull/42",
            "other-group": "https://git.example.invalid/another/product/pull/42",
            "other-port": "https://git.example.invalid:8443/group/product/pull/42",
        }[case]
    runner.pr_by_branch = {state.branch: json.dumps(pr)}
    assert not target.verify_merge(state, "main")["verified"]
    with pytest.raises(ReapRefused):
        target.down(state)
    assert load_state(repo, state.branch) is not None


@pytest.mark.parametrize("case", ["late-file", "late-commit", "detached", "changed-default", "tag"])
def test_down_rechecks_the_workspace_and_remote(tmp_path, monkeypatch, case):
    repo, runner, target, state, pr = _land(tmp_path, monkeypatch, "squash")
    wt = state.worktree
    if case == "detached":
        _git_out(wt, "switch", "--detach")
        _commit_in_worktree(wt, "draft")
    elif case == "changed-default":
        _git_out(repo, "remote", "set-head", "origin", "main")
        _git_out(repo, "push", "origin", f"{state.base_sha}:refs/heads/trunk")
        remote = Path(_git_out(repo, "remote", "get-url", "origin"))
        _git_out(remote, "symbolic-ref", "HEAD", "refs/heads/trunk")
        assert target.verify_merge(state, "main")["verified"]  # explicit override
    elif case == "tag":
        _git_out(repo, "checkout", "-qb", "other-clone", state.branch)
        _commit_in_worktree(repo, "late")
        _git_out(repo, "push", "origin", f"HEAD:refs/heads/{state.branch}")
        _git_out(repo, "tag", f"origin/{state.branch}", pr["headRefOid"])
        assert not target.verify_merge(state, "main")["verified"]
        assert not target.verify_merge_reaped(state.branch, "main")["verified"]
    else:
        fetch = target._branch_refs

        def during_fetch(*args):
            result = fetch(*args)
            if case == "late-file":
                (wt / "draft").write_text("only copy")
            else:
                _commit_in_worktree(wt, "draft")
            return result

        monkeypatch.setattr(target, "_branch_refs", during_fetch)
    with pytest.raises(ReapRefused):
        target.down(state)
    assert not _worktree_remove_calls(runner)
    assert wt.is_dir() and load_state(repo, state.branch) is not None
    if case in ("late-file", "late-commit", "detached"):
        assert (wt / "draft").exists()


def test_unforced_remove_preserves_an_edit_after_the_final_check(tmp_path, monkeypatch):
    _, runner, target, state, _ = _land(tmp_path, monkeypatch, "squash")
    draft = state.worktree / "draft"
    monkeypatch.setattr(target, "_teardown_container", lambda state: draft.write_text("late"))
    with pytest.raises(IsolationError, match="remove failed"):
        target.down(state)
    assert draft.read_text() == "late"
    assert "--force" not in _worktree_remove_calls(runner)[0]


@pytest.mark.parametrize(
    "origin",
    [
        "https://git.example.invalid:443/group/product.git",
        "ssh://git@git.example.invalid:2222/group/product.git",
        "git@git.example.invalid:group/product.git",
    ],
)
def test_squash_matches_web_service_not_ssh_port(tmp_path, monkeypatch, origin):
    _, _, target, state, _ = _land(tmp_path, monkeypatch, "squash")
    monkeypatch.setattr(landing, "_origin_url", lambda *args: origin)
    assert target.verify_merge(state, "main")["verified"]


def test_down_refuses_tracking_change_during_final_network_read(tmp_path, monkeypatch):
    repo, runner, target, state, _ = _land(tmp_path, monkeypatch, "merge")
    read = local.current_default

    def during_read(*args):
        _git_out(repo, "checkout", "-qb", "other-clone", state.branch)
        _commit_in_worktree(repo, "draft")
        _git_out(repo, "push", "origin", f"HEAD:refs/heads/{state.branch}")
        return read(*args)

    monkeypatch.setattr(local, "current_default", during_read)
    with pytest.raises(ReapRefused):
        target.down(state)
    assert not _worktree_remove_calls(runner)
    assert "draft" in target.verify_merge(state, "main")["missing"]


def test_later_unrelated_deletion_pin_cannot_override_a_discard(tmp_path, monkeypatch):
    repo, runner, target, state, pr = _land(tmp_path, monkeypatch, "discard")
    pr["mergeCommit"] = {"oid": _git_out(repo, "rev-parse", "HEAD^")}
    runner.pr_by_branch = {state.branch: json.dumps(pr)}
    assert target.verify_merge(state, "main")["missing"] == ["README.md"]
    with pytest.raises(ReapRefused):
        target.down(state)


def test_discarded_edit_cannot_borrow_earlier_archive_history(tmp_path, monkeypatch):
    repo, runner, target, state = _upped(tmp_path, monkeypatch)
    src = f"{ARTIFACT_ROOT}/specs/s1.md"
    dst = f"{ARTIFACT_ROOT}/implemented/specs/s1.md"
    (repo / src).parent.mkdir(parents=True, exist_ok=True)
    _commit_in_worktree(repo, src, "original\n")
    _git_out(state.worktree, "merge", "--ff-only", "main")
    _commit_in_worktree(state.worktree, src, "branch\n")
    (repo / dst).parent.mkdir(parents=True, exist_ok=True)
    _commit_in_worktree(repo, dst, "branch\n")
    _commit_in_worktree(repo, dst, "replacement\n")
    _git_out(repo, *_ID, "merge", "--no-ff", "--no-edit", "-s", "ours", state.branch)
    _git_out(repo, "push", "origin", "main")
    runner.pr_by_branch = {state.branch: '{"state":"MERGED"}'}
    assert target.verify_merge(state, "main")["missing"] == [src]
    with pytest.raises(ReapRefused):
        target.down(state)


@pytest.mark.parametrize("name", ['a"b', "a\tb", "a\\b", "a\nb", "a\rb", "a\udcffb"])
def test_nul_delimited_history_preserves_path_identity(tmp_path, monkeypatch, name):
    repo, _, _, state = _upped(tmp_path, monkeypatch)
    _commit_in_worktree(repo, name, "original\n")
    _git_out(state.worktree, "merge", "--ff-only", "main")
    (state.worktree / name).unlink()
    _git_out(state.worktree, *_ID, "commit", "-qam", "delete")
    _git_out(repo, *_ID, "merge", "--no-ff", "--no-edit", state.branch)
    _commit_in_worktree(repo, name, "replacement\n")
    proof = landing.Landing(state.branch, "main", None, None)
    result = landing.branch_changes_present(
        subprocess_runner, repo, state.branch, "main", landing=proof
    )
    assert result.changes_present and result.superseded == [name]


def test_cr_and_non_utf8_names_cannot_take_credit_for_siblings(tmp_path, monkeypatch):
    repo, _, _, state = _upped(tmp_path, monkeypatch)
    names = ["a\rb", "a\udcffb"]
    for name in names:
        _commit_in_worktree(state.worktree, name, "topic\n")
    for sibling in ["a\nb", "a\ufffdb"]:
        _commit_in_worktree(repo, sibling, "topic\n")
    proof = landing.Landing(state.branch, "main", None, None)
    result = landing.branch_changes_present(
        subprocess_runner, repo, state.branch, "main", landing=proof
    )
    assert not result.changes_present and result.missing == names
