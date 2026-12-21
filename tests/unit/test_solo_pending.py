"""A pending publication reserves shared fr, not a feature's published ancestors."""

import pytest
from fr.artifacts.commit import commit_paths
from fr.artifacts.layout import layout_for
from fr.artifacts.paths import space_for
from fr.git_policy.boundaries import Receipt, marker
from fr.isolation.hostworktree import HostWorktreeTarget

from tests.unit.settings_repo import feature_path, git
from tests.unit.test_run_cli import _invoke
from tests.unit.test_solo_publication import advance, reject, wait, workspace


def test_quiet_rejection_reserves_tip_against_existing_and_first_writes(tmp_path, monkeypatch):
    owner, run = workspace(tmp_path, "quiet")
    target = HostWorktreeTarget(tmp_path / "work")
    other = target.up(profile=None, branch="feat/other").worktree
    fresh = target.up(profile=None, branch="feat/fresh").worktree
    shipped = tmp_path / "shipped"
    monkeypatch.chdir(other)
    slug = "2026-11-12-other"
    plan = _invoke(
        other, shipped, ["plan", "create", "--slug", slug, "--target-repo", "derio-net/other"]
    )
    assert plan.exit_code == 0, (plan.exception, plan.output)
    shared = space_for(owner).checkout
    git(owner, "commit", "--allow-empty", "-qm", "fix(book): revise")
    bare = tmp_path / "origin.git"
    hook = reject(bare)
    assert advance(run).exit_code == 2
    hook.unlink()
    tip = git(shared, "rev-parse", "HEAD")
    journal = [
        "journal", "add", "--scope", "plan", "--slug", slug, "--kind", "discovery",
        "--title", "another writer", "--body", "other", "--global",
    ]  # fmt: skip
    for checkout, args in (
        (other, journal),
        (other, ["run", "start", "solo", "--branch", "feat/other"]),
        (fresh, ["run", "start", "solo", "--branch", "feat/fresh"]),
    ):
        refused = _invoke(checkout, shipped, args)
        assert refused.exit_code == 2 and "boundary" in refused.output, (
            refused.exception,
            refused.output,
        )
        assert git(shared, "rev-parse", "HEAD") == tip
        assert not git(shared, "status", "--porcelain")
    assert not (shared / feature_path("fresh")).exists()
    resumed = advance(run)
    assert resumed.exit_code == 0, (resumed.exception, resumed.output)
    assert git(bare, "rev-parse", "feat/book") == git(owner, "rev-parse", "HEAD")
    assert git(bare, "rev-parse", "fr") == git(shared, "rev-parse", "HEAD")
    assert _invoke(other, shipped, journal).exit_code == 0


def _receipt(root):
    receipt = Receipt("key", "payload", "foreign", "product", "tree", "destination")
    git(root, "commit", "--allow-empty", "-qm", "chore(fr): result" + receipt.trailers())
    return receipt


@pytest.mark.parametrize("ack_lost", [False, True])
def test_quiet_direct_and_routed_commits_respect_the_exact_destination(tmp_path, ack_lost):
    owner, _ = workspace(tmp_path, "quiet")
    other = HostWorktreeTarget(tmp_path / "work").up(profile=None, branch="feat/other").worktree
    layout_for(other).start()
    shared = space_for(owner).checkout
    receipt = _receipt(shared)
    tip = git(shared, "rev-parse", "HEAD").strip()
    if ack_lost:
        git(shared, "push", "-q", "origin", "fr")
        path = marker(shared)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{receipt.key} {tip}")
    else:
        # A crash before creating the marker. Only origin/fr can confirm the result.
        git(shared, "push", "-q", "origin", "HEAD:refs/heads/backup")
    note = shared / feature_path("other") / "note"
    note.write_text("unrelated")
    for checkout in (other, shared):
        result = commit_paths(checkout, [note], "chore(fr): unrelated")
        assert not result.committed and "pending boundary" in result.reason
        assert git(shared, "rev-parse", "HEAD").strip() == tip
        assert not git(shared, "diff", "--cached", "--name-only")


@pytest.mark.parametrize("existing", [True, False])
def test_published_main_receipt_does_not_hold_a_product_branch(tmp_path, existing):
    wt, run = workspace(tmp_path)
    if existing:
        git(wt, "push", "-q", "origin", "feat/book")
    else:
        git(wt, "remote", "set-head", "origin", "--delete")
    main = tmp_path / "work"
    _receipt(main)
    git(main, "push", "-q", "origin", "main")
    git(wt, "merge", "-q", "--no-ff", "-m", "Merge main", "origin/main")
    assert wait(run)["wake"] != "publication"
    result = advance(run)
    assert result.exit_code == 0, (result.exception, result.output)
    assert git(tmp_path / "origin.git", "rev-parse", "feat/book") == git(wt, "rev-parse", "HEAD")


def test_remote_ancestry_cannot_hide_a_changed_unconfirmed_payload(tmp_path):
    wt, run = workspace(tmp_path)
    reject_hook = reject(tmp_path / "origin.git")
    assert advance(run).exit_code == 2
    reject_hook.unlink()
    (wt / "extra").write_text("not the recorded result")
    git(wt, "add", "extra")
    git(wt, "commit", "--amend", "--no-edit", "-q")
    git(wt, "push", "-q", "origin", "HEAD:refs/heads/backup")
    result = advance(run)
    assert result.exit_code == 2 and "conflicting boundary files" in result.output, result.output
    assert not git(wt, "ls-remote", "--heads", "origin", "feat/book")
