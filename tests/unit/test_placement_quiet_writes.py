"""Under quiet, fr's artifacts and `chore(fr):` commits land in the fr worktree, one
feature path per commit, and never on the product branch (spec 2026-11-04 R23
"append-only", "nothing on the product branches"; plan phase 3, task 3).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from typer.testing import CliRunner

from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch


def _fr(cwd: Path, *argv: str) -> str:
    env = {**os.environ, "FR_REPO_ROOT": str(cwd), "FR_ISOLATION_TARGET": "worktree"}
    result = CliRunner().invoke(app, list(argv), env=env)
    assert result.exit_code == 0, result.output
    return result.output


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    # Some commands read the cwd, not FR_REPO_ROOT: never let one reach this checkout.
    monkeypatch.chdir(state.worktree)
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    return state.worktree, fr_root


def _fr_commits(fr_root: Path) -> list[tuple[str, list[str]]]:
    out = git(fr_root, "log", "--format=%x00%s", "--name-only", "origin/fr..fr")
    commits = []
    for block in out.split("\x00")[1:]:
        lines = [x for x in block.splitlines() if x.strip()]
        commits.append((lines[0], lines[1:]))
    return commits


def _product_is_clean(worktree: Path) -> None:
    files = git(worktree, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
    roots = {KIND_DIRS["superpowers"], KIND_DIRS["acceptance"]}
    assert not [f for f in files if any(f.startswith(r + "/") for r in roots)]
    assert not (worktree / "scripts" / "validate-plans.sh").exists()  # no fr file at all
    assert not git(worktree, "status", "--porcelain", "--untracked-files=all").strip()
    subjects = git(worktree, "log", "--format=%s", "origin/main..HEAD").splitlines()
    assert not [s for s in subjects if s.startswith("chore(fr)")]


def test_plan_and_journal_land_in_the_feature_path(workspace: tuple[Path, Path]) -> None:
    worktree, fr_root = workspace
    _fr(worktree, "plan", "create", "--slug", "2026-11-12-q", "--target-repo", "derio-net/q")
    _fr(
        worktree,
        "journal", "add", "--scope", "plan", "--slug", "2026-11-12-q", "--kind", "discovery",
        "--title", "t", "--body", "b", "--global",
    )  # fmt: skip
    plan = fr_root / feature_path("q") / "plans" / "q"
    assert (plan / "_meta.yaml").is_file()
    assert (plan / "journal.md").is_file()
    commits = _fr_commits(fr_root)
    assert commits, "fr committed nothing on the fr branch"
    for subject, names in commits:
        assert names and all(n.startswith(f"{feature_path('q')}/") for n in names), (subject, names)
    _product_is_clean(worktree)


def test_run_start_writes_its_cursor_in_the_fr_worktree(workspace: tuple[Path, Path]) -> None:
    worktree, fr_root = workspace
    _fr(worktree, "run", "start", "fr-goal", "--branch", "feat/q")
    cursor = fr_root / feature_path("q") / "runs" / "q" / "run.yaml"
    assert cursor.is_file(), "no run cursor under the feature path"
    # every later `fr run` reads the cursor back from there
    assert "brainstorm" in _fr(worktree, "run", "status", feature_id_of("q"))
    for _, names in _fr_commits(fr_root):
        assert all(n.startswith(f"{feature_path('q')}/") for n in names)
    _product_is_clean(worktree)


def test_a_commit_outside_the_feature_path_is_refused(workspace: tuple[Path, Path]) -> None:
    from fr.artifacts.commit import commit_paths

    worktree, fr_root = workspace
    _fr(worktree, "run", "start", "fr-goal", "--branch", "feat/q")
    other = fr_root / feature_path("other") / "x.md"
    other.parent.mkdir(parents=True)
    other.write_text("x\n")
    outcome = commit_paths(worktree, [other], "chore(fr): sneak")
    assert not outcome.committed
    assert f"{feature_path('q')}/" in outcome.reason


def test_code_tree_under_quiet_excludes_nothing(workspace: tuple[Path, Path]) -> None:
    from fr.run.code_tree import code_tree, is_code_path

    worktree, _ = workspace
    assert not is_code_path(f"{KIND_DIRS['plan']}/x/_meta.yaml")  # repo's rule unchanged
    (worktree / KIND_DIRS["superpowers"]).mkdir(parents=True)
    (worktree / KIND_DIRS["superpowers"] / "notes.md").write_text("product doc\n")
    git(worktree, "add", "-A")
    git(worktree, "commit", "-qm", "feat(q): product docs")
    import hashlib

    entries = [
        e for e in git(worktree, "ls-tree", "-r", "-z", "--full-tree", "HEAD").split("\0") if e
    ]
    assert any(e.endswith(f"{KIND_DIRS['superpowers']}/notes.md") for e in entries)
    whole = hashlib.sha256("\0".join(entries).encode()).hexdigest()
    assert code_tree(worktree) == whole


def test_fr_never_commits_an_artifact_path_on_the_product_branch(
    workspace: tuple[Path, Path],
) -> None:
    """A writer not yet on the resolver writes below the product checkout; under quiet the
    commit seam refuses it, a hard error (p3-r1), rather than put an fr file on the feature
    branch (R23)."""
    from fr.artifacts.commit import QuietProductWriteError, commit_paths

    worktree, _ = workspace
    stray = worktree / KIND_DIRS["acceptance-fragment"] / "x.yaml"
    stray.parent.mkdir(parents=True)
    stray.write_text("rows: []\n")
    head = git(worktree, "rev-parse", "HEAD").strip()
    with pytest.raises(QuietProductWriteError, match=KIND_DIRS["acceptance-fragment"]):
        commit_paths(worktree, [stray], "chore(fr): acceptance")
    assert git(worktree, "rev-parse", "HEAD").strip() == head
    stray.unlink()
    code = worktree / "code.txt"
    code.write_text("x\n")
    assert commit_paths(worktree, [code], "feat(q): code").committed  # code still commits


# --- review p3-r1: every writer asks the resolver for its root -------------------------


def _invoke(cwd: Path, *argv: str) -> tuple[int, str]:
    env = {**os.environ, "FR_REPO_ROOT": str(cwd), "FR_ISOLATION_TARGET": "worktree"}
    result = CliRunner().invoke(app, list(argv), env=env)
    return result.exit_code, " ".join(result.output.split())


def test_acceptance_init_add_and_set_status_land_on_the_fr_branch(
    workspace: tuple[Path, Path],
) -> None:
    worktree, fr_root = workspace
    assert "nothing to scaffold" in _fr(worktree, "acceptance", "init")
    _fr(
        worktree,
        "acceptance", "add", "--id", "q-row", "--capability", "c", "--acceptance", "a thing",
        "--feature", "legacy", "--status", "not-implemented", "--notes", "n",
        "--repo", "derio-net/q",
    )  # fmt: skip
    _fr(
        worktree,
        "acceptance", "set-status", "--id", "q-row", "--status", "unwired", "--notes", "m",
    )  # fmt: skip
    fragment = f"{feature_path('q')}/acceptance.yaml"
    assert "status: unwired" in (fr_root / fragment).read_text()
    assert "q-row" in git(fr_root, "show", f"HEAD:{fragment}")
    for _, names in _fr_commits(fr_root):
        assert all(n.startswith(f"{feature_path('q')}/") for n in names), names
    _product_is_clean(worktree)


def test_archive_is_refused_before_it_writes(workspace: tuple[Path, Path]) -> None:
    worktree, _ = workspace
    code, out = _invoke(worktree, "archive", "--all")
    assert code == 2, out
    assert "not available under placement quiet" in out and "Nothing was written" in out
    _product_is_clean(worktree)


def test_init_agents_makes_no_commit_on_the_product_branch(workspace: tuple[Path, Path]) -> None:
    worktree, _ = workspace
    head = git(worktree, "rev-parse", "HEAD").strip()
    code, out = _invoke(worktree, "init", "agents", "--repo", str(worktree))
    assert code == 0, out
    assert git(worktree, "rev-parse", "HEAD").strip() == head
    assert "made no commit" in out


def test_the_quiet_commit_seam_still_commits_an_old_root_file(
    workspace: tuple[Path, Path],
) -> None:
    """Review d-r2 (2026-12-10 suite freshness): the code tree leaves the old artifact root
    out, but the commit seam keeps to the live trees, so a mover committing an old-root file
    under quiet is not refused."""
    from fr.artifacts.commit import commit_paths
    from fr.artifacts.paths import OLD_ARTIFACT_ROOT

    worktree, _ = workspace
    old = worktree / OLD_ARTIFACT_ROOT / "notes.md"
    old.parent.mkdir(parents=True)
    old.write_text("old\n")
    assert commit_paths(worktree, [old], "chore(fr): old root").committed


def test_a_rename_that_moves_nothing_is_planned_under_quiet_and_a_real_one_refused(
    workspace: tuple[Path, Path],
) -> None:
    """gates-and-queue R30 leaves `batch adopt` only quiet and stealth repos: adopting a branch
    that already has the batch's name renames nothing, so it is no rename to refuse."""
    from fr.isolation.rename import IsolationError, rename_branch

    worktree, _ = workspace
    assert rename_branch(worktree, worktree, "feat/q", "feat/q", dry_run=True) == []
    with pytest.raises(IsolationError, match="not available under placement quiet"):
        rename_branch(worktree, worktree, "feat/q", "feat/batch-q", dry_run=True)
