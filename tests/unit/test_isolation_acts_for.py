"""`fr isolation up --acts-for <branch>`: a gate stage's workspace writes the artifacts of
the feature it serves (spec 2026-12-01-gate-blockers-shared R13).

The three conditions: placement quiet or stealth, a workspace branch `chore/ops-<slug>` or
`chore/archive-<slug>` (the branches the DevOps stage and the tester walker bring up), and
the feature's `feature.yaml` naming the acted-for branch. A marker whose `acts_for` fails
them refuses; it never falls back to the workspace's own feature.

Every repo is a clone of a LOCAL bare origin: nothing touches the network or a forge.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fr.artifacts.paths import ArtifactSpace, space_for
from fr.cli import app
from fr.commands import isolation_cmd
from fr.isolation.marker import valid_workspace
from fr.isolation.types import load_state
from fr.placement import quiet, stealth
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo, plant
from tests.unit.stealth_repo import make_tracking, stealth_home
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

__all__ = ["stealth_home"]


@pytest.fixture(autouse=True)
def _worktree_target(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr(isolation_cmd, "_gc_spawner", lambda _root: None)


def _wt_dir(name: str) -> Path:
    return Path(os.environ["HOME"]) / ".cache/fr/worktrees/work" / name


def _owner(space_root: Path, name: str, branch: str, slug: str | None = None) -> None:
    """The feature *name*: its `feature.yaml` names *branch*, and it holds one run of *branch*
    whose plan is *slug* (default: the branch's last segment, `feat/x` -> `x`)."""
    plan = slug or branch.rsplit("/", 1)[-1]
    plant(
        space_root, name, branch, {f"runs/{name}/run.yaml": _run(branch, feature_id_of(name), plan)}
    )


def _run(branch: str, run: str, plan: str) -> str:
    from fr.run.model import RunState, StepRecord, dump_run_state

    state = RunState(
        run=run,
        workflow="fr-goal@1",
        branch=branch,
        started="2026-12-01T00:00:00+00:00",
        cursor="plan",
        steps={"plan": StepRecord(state="done", emitted={"plan": f"plans/{plan}"})},
    )
    return dump_run_state(state)


def _quiet(tmp_path: Path, owner: str | None = "feat/x") -> tuple[Path, Path]:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    fr_wt = quiet.ensure_worktree(repo)
    if owner is not None:
        _owner(fr_wt, "x", owner)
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
    assert space_for(state.worktree) == ArtifactSpace("quiet", fr_wt, feature_id_of("x"))
    assert valid_workspace(state.worktree, branch).ok


def test_a_resume_without_the_flag_keeps_acting_for(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    assert _up(repo, "chore/ops-x", "--acts-for", "feat/x").exit_code == 0
    res = _up(repo, "chore/ops-x")
    assert res.exit_code == 0, res.output
    state = load_state(repo, "chore/ops-x")
    assert state is not None and state.acts_for == "feat/x"
    assert _marker(state.worktree)["acts_for"] == "feat/x"
    assert space_for(state.worktree).feature == feature_id_of("x")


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
    assert "feature.yaml" in res.output
    assert load_state(repo, "chore/ops-x") is None


def test_a_failing_acts_for_in_the_marker_never_falls_back(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    assert _up(repo, "chore/ops-x", "--acts-for", "feat/x").exit_code == 0
    worktree = _wt_dir("chore__ops-x")
    plant(fr_wt, "x", "feat/other")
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
    _owner(wt / "local--origin", "s", "feat/s")
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "owner")
    git(wt, "push", "-q", "origin", "HEAD:main")

    res = _up(repo, "chore/ops-s", "--stealth", ref.text, "--acts-for", "feat/s")
    assert res.exit_code == 0, res.output
    state = load_state(repo, "chore/ops-s")
    assert state is not None and state.acts_for == "feat/s"
    assert space_for(state.worktree) == ArtifactSpace(
        "stealth", wt / "local--origin", feature_id_of("s")
    )

    res = _up(repo, "chore/ops-t", "--stealth", ref.text, "--acts-for", "feat/t")
    assert res.exit_code == 2 and "feature.yaml" in res.output


# ------------------------------------------------- the slug names a run's plan (R13, p3-r5)


def test_up_refuses_a_slug_no_run_of_the_feature_plans(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    _owner(fr_wt, "x", "feat/x", slug="2026-12-01-x")
    res = _up(repo, "chore/ops-other", "--acts-for", "feat/x")
    assert res.exit_code == 2
    assert "plan slug" in res.output and "2026-12-01-x" in res.output
    assert load_state(repo, "chore/ops-other") is None
    assert _up(repo, "chore/ops-2026-12-01-x", "--acts-for", "feat/x").exit_code == 0


def test_up_accepts_the_id_of_a_planless_debug_run_alone(tmp_path: Path) -> None:
    """gh#2174: the DevOps stage names a planless run's workspace after the run. A goal run
    that recorded no plan lends no name."""
    repo, fr_wt = _quiet(tmp_path)
    run = feature_id_of("x")
    cursor = fr_wt / feature_path("x") / "runs/x/run.yaml"
    planned = _run("feat/x", run, "x")
    planless = planned.replace("fr-goal@1", "fr-debugging@2").replace("plan: plans/x", "debug: d")
    assert planless.count("debug: d") == 1
    cursor.write_text(planless.replace("fr-debugging@2", "fr-goal@1"))
    assert _up(repo, f"chore/ops-{run}", "--acts-for", "feat/x").exit_code == 2
    cursor.write_text(planless)
    assert _up(repo, "chore/ops-other", "--acts-for", "feat/x").exit_code == 2
    res = _up(repo, f"chore/ops-{run}", "--acts-for", "feat/x")
    assert res.exit_code == 0, res.output
    assert space_for(_wt_dir(f"chore__ops-{run}")).feature == run


def test_a_run_of_another_branch_does_not_lend_its_slug(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    _owner(fr_wt, "x", "feat/x", slug="mine")
    later = f"{feature_id_of('x')}--run-2"
    runs = fr_wt / feature_path("x") / "runs"
    (runs / "x--run-2").mkdir()
    (runs / "x--run-2/run.yaml").write_text(_run("feat/other", later, "theirs"))
    res = _up(repo, "chore/ops-theirs", "--acts-for", "feat/x")
    assert res.exit_code == 2 and "plan slug" in res.output


def test_a_space_read_rechecks_the_slug(tmp_path: Path) -> None:
    repo, fr_wt = _quiet(tmp_path)
    assert _up(repo, "chore/ops-x", "--acts-for", "feat/x").exit_code == 0
    _owner(fr_wt, "x", "feat/x", slug="renamed")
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
