"""Quiet's edges, from the phase-3 review (spec 2026-11-04-repo-feature-settings R23):
a workspace older than quiet is sticky `repo` (p3-r5), `run start --no-fetch` (p3-r7), a
local `fr` unrelated to origin's is never adopted (p3-r9), and `apply --to` reads only the
switch (p3-r10).

Origins are LOCAL bare repos; an unreachable origin is a path that does not exist.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fr.artifacts.feature_kind import FeatureFile, parse_feature, render_feature
from fr.artifacts.paths import space_for
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.types import IsolationError, carried_state, load_state, save_state
from fr.placement.quiet import ensure_worktree
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch


@pytest.fixture(autouse=True)
def _sandbox_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Some commands read the cwd, not FR_REPO_ROOT: never let one reach this checkout."""
    monkeypatch.chdir(tmp_path)


def _invoke(cwd: Path, *argv: str) -> tuple[int, str]:
    env = {**os.environ, "FR_REPO_ROOT": str(cwd), "FR_ISOLATION_TARGET": "worktree"}
    back = Path.cwd()
    os.chdir(cwd)
    try:
        result = CliRunner().invoke(app, list(argv), env=env)
    finally:
        os.chdir(back)
    return result.exit_code, " ".join(result.output.split())


# --- p3-r5: a marker or state with no `placement` key is `repo` -------------------------


def test_a_marker_written_before_quiet_refuses_once_the_switch_appears(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/old")
    marker = state.worktree / ".fr-isolation"
    data = json.loads(marker.read_text())
    del data["placement"]  # as an fr that predates plan 3 wrote it
    marker.write_text(json.dumps(data))
    push_quiet_switch(repo, QUIET)
    with pytest.raises(SettingsError, match="placement: repo.*placement: quiet"):
        space_for(state.worktree)


def test_a_state_written_before_quiet_refuses_at_up_naming_both(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/old")
    save_state(state.model_copy(update={"placement": None}))
    assert load_state(repo, "feat/old").placement is None  # type: ignore[union-attr]
    with pytest.raises(IsolationError, match="placement: repo.*placement: quiet"):
        carried_state(repo, "feat/old", state.worktree, "host", "worktree", placement="quiet")


# --- p3-r7: `fr run start --no-fetch` -------------------------------------------------


def test_run_start_no_fetch_reads_the_last_fetched_switch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/s")
    git(repo, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    code, out = _invoke(state.worktree, "run", "start", "fr-goal", "--branch", "feat/s")
    assert code == 2, out
    assert "fr run start --no-fetch" in out and "fr isolation up --no-fetch" not in out
    code, out = _invoke(
        state.worktree, "run", "start", "fr-goal", "--branch", "feat/s", "--no-fetch"
    )
    assert code == 0, out
    assert "--no-fetch" in out


# --- p3-r9: a local `fr` unrelated to origin/fr is never adopted ------------------------


def _unrelated_local_fr(repo: Path) -> None:
    back = git(repo, "symbolic-ref", "--short", "HEAD").strip()
    git(repo, "checkout", "-q", "--orphan", "fr")
    git(repo, "rm", "-rfq", ".")
    (repo / "other.md").write_text("not origin's fr\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "unrelated")
    git(repo, "checkout", "-q", back)


def test_an_unrelated_local_fr_branch_is_refused_not_adopted(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    _unrelated_local_fr(repo)
    with pytest.raises(SettingsError, match="neither an ancestor nor a descendant"):
        ensure_worktree(repo)


def test_a_local_fr_behind_origin_is_still_adopted(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    git(repo, "branch", "-q", "fr", "refs/remotes/origin/fr")
    assert (ensure_worktree(repo) / "settings.yaml").is_file()


def test_init_quiet_refuses_a_preexisting_local_fr_branch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _unrelated_local_fr(repo)
    code, out = _invoke(repo, "settings", "init", "--quiet")
    assert code == 2, out
    assert "local `fr` branch" in out
    assert git(repo, "ls-remote", "origin", "refs/heads/fr").strip() == ""


# --- p3-r10: `apply --to` reads the switch only ---------------------------------------


def test_apply_to_is_refused_by_the_switch_alone_without_a_worktree(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    git(repo, "checkout", "-q", "-b", "feat/q")  # space_for would create the fr worktree
    code, out = _invoke(repo, "apply", "--all", "--to", "vk")
    assert code == 2, out
    assert "not available under placement quiet" in out
    home = Path(os.environ["HOME"])
    assert not (home / ".cache" / "fr" / "worktrees" / "work" / "fr").exists()


# --- p3-r6: a feature root records the branch that owns it -------------------------------


def _feature_file(fr_root: Path) -> FeatureFile:
    return parse_feature(git(fr_root, "show", f"HEAD:{feature_path('q')}/feature.yaml"))


def test_the_first_fr_commit_records_the_owning_branch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    code, out = _invoke(
        state.worktree, "plan", "create", "--slug", "2026-11-12-q", "--target-repo", "derio-net/q"
    )
    assert code == 0, out
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    assert _feature_file(fr_root).branch == "feat/q"


def test_the_first_fr_commit_records_the_base_the_branch_claimed_from(tmp_path: Path) -> None:
    """Review p5-r1: the base, beside the branch in the same file, is the branch's merge base
    with the default ref, so commits already there never count as the feature's."""
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    main = git(repo, "rev-parse", "origin/main").strip()
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    code, out = _invoke(
        state.worktree, "plan", "create", "--slug", "2026-11-12-q", "--target-repo", "derio-net/q"
    )
    assert code == 0, out
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    assert _feature_file(fr_root).base == main
    first = git(fr_root, "log", "--format=%H", "--reverse", "origin/fr~1..fr").split()[0]
    names = git(fr_root, "show", "--name-only", "--format=", first).split()
    assert names == [f"{feature_path('q')}/feature.yaml"]


def test_a_directory_another_branch_has_is_never_taken(tmp_path: Path) -> None:
    """gh#1419 across clones: the other branch need not exist here, its `feature.yaml` does."""
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    fr_root = ensure_worktree(state.worktree)
    theirs = fr_root / feature_path("q") / "feature.yaml"
    theirs.parent.mkdir(parents=True)
    theirs.write_text(render_feature(FeatureFile(fr_schema=1, branch="feat__q")))
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "another clone's feature")
    assert space_for(state.worktree).feature == feature_id_of("q-2")
