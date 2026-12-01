"""`fr isolation up --acts-for <branch>`: a gate stage's workspace writes the artifacts of
the feature it serves (spec 2026-12-01-gate-blockers-shared R13).

The three conditions: placement quiet or stealth, a workspace branch `chore/ops-<slug>` or
`chore/archive-<slug>` (the branches the DevOps stage and the tester walker bring up), and
the feature's OWNER naming the acted-for branch. A marker whose `acts_for` fails them refuses;
it never falls back to the workspace's own feature.

Every repo is a clone of a LOCAL bare origin: nothing touches the network or a forge.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fr.artifacts.paths import FEATURE_OWNER, FEATURES_DIR, ArtifactSpace, space_for
from fr.cli import app
from fr.commands import isolation_cmd
from fr.isolation.marker import valid_workspace
from fr.isolation.types import load_state
from fr.placement import quiet, stealth
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.stealth_repo import make_tracking, stealth_home
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

__all__ = ["stealth_home"]


@pytest.fixture(autouse=True)
def _worktree_target(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr(isolation_cmd, "_gc_spawner", lambda _root: None)


def _wt_dir(name: str) -> Path:
    return Path(os.environ["HOME"]) / ".cache/fr/worktrees/work" / name


def _owner(space_root: Path, fid: str, branch: str, slug: str | None = None) -> None:
    """The feature root *fid*: its OWNER names *branch*, and it holds one run of *branch*
    whose plan slug is *slug* (default: the branch's last segment, `feat/x` -> `x`)."""
    from fr.run.model import RUNS_REL, RunState, StepRecord, dump_run_state

    feature = space_root / FEATURES_DIR / fid
    (feature / RUNS_REL).mkdir(parents=True, exist_ok=True)
    (feature / FEATURE_OWNER).write_text(branch + "\n")
    plan = f"docs/superpowers/plans/{slug or branch.rsplit('/', 1)[-1]}"
    state = RunState(
        run="run-1",
        workflow="fr-goal@1",
        branch=branch,
        started="2026-12-01T00:00:00+00:00",
        cursor="plan",
        steps={"plan": StepRecord(state="done", emitted={"plan": plan})},
    )
    (feature / RUNS_REL / "run-1.yaml").write_text(dump_run_state(state))


def _quiet(tmp_path: Path, owner: str | None = "feat/x") -> tuple[Path, Path]:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    fr_wt = quiet.ensure_worktree(repo)
    if owner is not None:
        _owner(fr_wt, "feat__x", owner)
    return repo, fr_wt


def _up(repo: Path, branch: str, *extra: str) -> object:
    return CliRunner().invoke(
        app, ["isolation", "up", "--repo", str(repo), "--branch", branch, *extra]
    )


def _marker(worktree: Path) -> dict[str, object]:
    return json.loads((worktree / ".fr-isolation").read_text())


@pytest.mark.parametrize("branch", ["chore/ops-x", "chore/archive-x"])
def test_up_records_acts_for_and_the_space_is_the_features(tmp_path: Path, branch: str) -> None:
    repo, fr_wt = _quiet(tmp_path)
    res = _up(repo, branch, "--acts-for", "feat/x")
    assert res.exit_code == 0, res.output
    state = load_state(repo, branch)
    assert state is not None and state.acts_for == "feat/x"
    assert _marker(state.worktree)["acts_for"] == "feat/x"
    assert space_for(state.worktree) == ArtifactSpace("quiet", fr_wt, "feat__x")
    assert valid_workspace(state.worktree, branch).ok


def test_a_resume_without_the_flag_keeps_acting_for(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    assert _up(repo, "chore/ops-x", "--acts-for", "feat/x").exit_code == 0
    res = _up(repo, "chore/ops-x")
    assert res.exit_code == 0, res.output
    state = load_state(repo, "chore/ops-x")
    assert state is not None and state.acts_for == "feat/x"
    assert _marker(state.worktree)["acts_for"] == "feat/x"
    assert space_for(state.worktree).feature == "feat__x"


def test_up_refuses_acts_for_under_repo(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    res = _up(repo, "chore/ops-x", "--acts-for", "feat/x")
    assert res.exit_code == 2
    assert "quiet or stealth" in res.output
    assert not _wt_dir("chore__ops-x").exists()


@pytest.mark.parametrize("branch", ["feat/y", "chore/tester", "chore/ops-", "chore/opsx"])
def test_up_refuses_a_workspace_branch_no_stage_brings_up(tmp_path: Path, branch: str) -> None:
    repo, _ = _quiet(tmp_path)
    res = _up(repo, branch, "--acts-for", "feat/x")
    assert res.exit_code == 2
    assert "chore/ops-<slug>" in res.output
    assert load_state(repo, branch) is None


@pytest.mark.parametrize("owner", ["feat/other", None])
def test_up_refuses_a_feature_whose_owner_is_not_the_branch(
    tmp_path: Path, owner: str | None
) -> None:
    repo, _ = _quiet(tmp_path, owner=owner)
    res = _up(repo, "chore/ops-x", "--acts-for", "feat/x")
    assert res.exit_code == 2
    assert FEATURE_OWNER in res.output
    assert load_state(repo, "chore/ops-x") is None


def test_a_failing_acts_for_in_the_marker_never_falls_back(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    assert _up(repo, "chore/ops-x", "--acts-for", "feat/x").exit_code == 0
    worktree = _wt_dir("chore__ops-x")
    (fr_wt / FEATURES_DIR / "feat__x" / FEATURE_OWNER).write_text("feat/other\n")
    with pytest.raises(SettingsError, match="acts for 'feat/x'"):
        space_for(worktree)
    marker = _marker(worktree)
    marker["acts_for"] = 7
    (worktree / ".fr-isolation").write_text(json.dumps(marker))
    with pytest.raises(SettingsError, match="acts_for"):
        space_for(worktree)


def test_a_marker_acting_for_on_a_feature_branch_refuses(tmp_path: Path) -> None:
    """A marker edited to act for another feature from a feature workspace refuses."""
    repo, _ = _quiet(tmp_path)
    assert _up(repo, "feat/y").exit_code == 0
    worktree = _wt_dir("feat__y")
    marker = _marker(worktree)
    (worktree / ".fr-isolation").write_text(json.dumps({**marker, "acts_for": "feat/x"}))
    with pytest.raises(SettingsError, match="chore/ops-<slug>"):
        space_for(worktree)


def test_stealth_acts_for_reaches_the_tracking_feature(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    track = make_tracking(tmp_path)
    ref = stealth.parse_ref(f"{track}@main")
    wt = stealth.ensure_worktree(repo, ref)
    _owner(wt / "local--origin", "feat__s", "feat/s")
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "owner")
    git(wt, "push", "-q", "origin", "HEAD:main")

    res = _up(repo, "chore/ops-s", "--stealth", ref.text, "--acts-for", "feat/s")
    assert res.exit_code == 0, res.output
    state = load_state(repo, "chore/ops-s")
    assert state is not None and state.acts_for == "feat/s"
    assert space_for(state.worktree) == ArtifactSpace("stealth", wt / "local--origin", "feat__s")

    res = _up(repo, "chore/ops-t", "--stealth", ref.text, "--acts-for", "feat/t")
    assert res.exit_code == 2 and FEATURE_OWNER in res.output


# ------------------------------------------------- the slug names a run's plan (R13, p3-r5)


def test_up_refuses_a_slug_no_run_of_the_feature_plans(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    _owner(fr_wt, "feat__x", "feat/x", slug="2026-12-01-x")
    res = _up(repo, "chore/ops-other", "--acts-for", "feat/x")
    assert res.exit_code == 2
    assert "plan slug" in res.output and "2026-12-01-x" in res.output
    assert load_state(repo, "chore/ops-other") is None
    assert _up(repo, "chore/ops-2026-12-01-x", "--acts-for", "feat/x").exit_code == 0


def test_a_run_of_another_branch_does_not_lend_its_slug(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    _owner(fr_wt, "feat__x", "feat/x", slug="mine")
    from fr.run.model import RUNS_REL, RunState, StepRecord, dump_run_state

    other = RunState(
        run="run-2",
        workflow="fr-goal@1",
        branch="feat/other",
        started="2026-12-01T00:00:00+00:00",
        cursor="plan",
        steps={"plan": StepRecord(state="done", emitted={"plan": "docs/superpowers/plans/theirs"})},
    )
    runs = fr_wt / FEATURES_DIR / "feat__x" / RUNS_REL
    (runs / "run-2.yaml").write_text(dump_run_state(other))
    res = _up(repo, "chore/ops-theirs", "--acts-for", "feat/x")
    assert res.exit_code == 2 and "plan slug" in res.output


def test_a_space_read_rechecks_the_slug(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    assert _up(repo, "chore/ops-x", "--acts-for", "feat/x").exit_code == 0
    _owner(fr_wt, "feat__x", "feat/x", slug="renamed")
    with pytest.raises(SettingsError, match="plan slug"):
        space_for(_wt_dir("chore__ops-x"))


# ------------------------------------- `up` writes the key with the marker (p3-r1, p3-r2)


def test_the_target_writes_acts_for_with_the_marker(tmp_path: Path) -> None:
    from fr.isolation.hostworktree import HostWorktreeTarget

    repo, fr_wt = _quiet(tmp_path)
    state = HostWorktreeTarget(repo).up(profile=None, branch="chore/ops-x", acts_for="feat/x")
    assert state.acts_for == "feat/x"
    assert _marker(state.worktree)["acts_for"] == "feat/x"


def test_the_target_refuses_acts_for_under_repo_before_creating_anything(tmp_path: Path) -> None:
    from fr.isolation.hostworktree import HostWorktreeTarget
    from fr.isolation.types import IsolationError

    repo = make_repo(tmp_path)
    with pytest.raises(IsolationError, match="quiet or stealth"):
        HostWorktreeTarget(repo).up(profile=None, branch="chore/ops-x", acts_for="feat/x")
    assert not _wt_dir("chore__ops-x").exists()
    assert load_state(repo, "chore/ops-x") is None


def test_a_failed_devcontainer_leaves_a_marker_that_already_acts_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The record and the marker are written before the devcontainer starts (gh#578): a
    failure there must not leave a key-less marker a stage would reuse as its own feature."""
    from fr.isolation.local import LocalWorktreeDevcontainerTarget
    from fr.isolation.types import IsolationError

    repo, fr_wt = _quiet(tmp_path)
    dc = repo / ".devcontainer" / "ops"
    dc.mkdir(parents=True)
    (dc / "devcontainer.json").write_text("{}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "profile")
    git(repo, "push", "-q", "origin", "main")

    def boom(self: object, worktree: Path, name: str) -> None:
        raise IsolationError("devcontainer up failed")

    monkeypatch.setattr(LocalWorktreeDevcontainerTarget, "_devcontainer_up", boom)
    monkeypatch.setattr(LocalWorktreeDevcontainerTarget, "_spawn_gc", lambda self: None)
    with pytest.raises(IsolationError, match="devcontainer up failed"):
        LocalWorktreeDevcontainerTarget(repo).up(
            profile="ops", branch="chore/ops-x", acts_for="feat/x"
        )
    state = load_state(repo, "chore/ops-x")
    assert state is not None and state.acts_for == "feat/x"
    assert _marker(state.worktree)["acts_for"] == "feat/x"
    assert space_for(state.worktree).feature == "feat__x"
