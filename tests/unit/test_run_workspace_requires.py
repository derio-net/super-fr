"""`fr run start` refuses a workspace that lacks a landing recorded for its branch
(spec 2026-12-batch-prerequisite-ancestry R7), in each of `ensure_run_workspace`'s
three cases: inside the workspace, a recorded workspace, and a new one.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.cli import app
from fr.isolation import requires
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.requires import Landing
from fr.run.model import run_path
from fr.run.workspace import RunWorkspaceError, ensure_run_workspace
from typer.testing import CliRunner

from tests.unit.shipped_env import defaults_root
from tests.unit.test_isolation_branch_classify import GitRunner
from tests.unit.test_isolation_requires_up import _snapshot, _world
from tests.unit.test_run_workspace import _flat, _shipped


@pytest.fixture(autouse=True)
def _hermetic_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = tmp_path / "gitcfg"
    cfg.mkdir()
    (cfg / "global").write_text("")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg / "global"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg / "xdg"))


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> None:
    import fr.run.workspace as workspace

    monkeypatch.setattr(workspace, "_select_target", lambda root: HostWorktreeTarget(root))


def _workspace(repo: Path, branch: str = "feat/x") -> Path:
    return HostWorktreeTarget(repo, runner=GitRunner()).up(None, branch=branch).worktree


def _lacking(tmp_path: Path, case: str) -> tuple[Path, Path, str]:
    """(the root `fr run start` runs from, the clone, the missing landing)."""
    repo, _main, land = _world(tmp_path)
    root = repo
    if case != "new":
        wt = _workspace(repo)
        root = wt if case == "inside" else repo
    requires.record(repo, "feat/x", [Landing(land, "batch-1")])
    return root, repo, land


CASES = ["inside", "recorded", "new"]


@pytest.mark.parametrize("case", CASES)
def test_ensure_run_workspace_refuses_a_missing_landing(
    case: str, tmp_path: Path, host: None
) -> None:
    root, repo, land = _lacking(tmp_path, case)
    before = _snapshot(repo)

    with pytest.raises(RunWorkspaceError) as e:
        ensure_run_workspace(root, "feat/x")

    assert land in str(e.value) and "batch-1" in str(e.value)
    assert _snapshot(repo) == before


@pytest.mark.parametrize("case", CASES)
def test_ensure_run_workspace_without_a_record_is_todays(
    case: str, tmp_path: Path, host: None
) -> None:
    repo, _main, _land = _world(tmp_path)
    root = repo
    if case != "new":
        wt = _workspace(repo)
        root = wt if case == "inside" else repo

    got = ensure_run_workspace(root, "feat/x")

    assert got.is_dir() and (case != "inside" or got == root)


@pytest.mark.parametrize("case", CASES)
def test_run_start_exits_2_writes_no_run_and_names_landing_start_and_recovery(
    case: str, tmp_path: Path, host: None
) -> None:
    root, repo, land = _lacking(tmp_path, case)

    res = CliRunner().invoke(
        app,
        ["run", "start", "tiny", "--branch", "feat/x", "--run-id", "r1", "--no-fetch"],
        env={
            **os.environ,
            "FR_REPO_ROOT": str(root),
            "FR_SHIPPED_DEFAULTS_DIR": str(defaults_root(_shipped(tmp_path), "workflows")),
        },
    )

    out = _flat(res.output)
    assert res.exit_code == 2, res.output
    assert land in out and "batch-1" in out
    assert "To recover:" in out
    starts = {"inside": "workspace", "recorded": "workspace", "new": "origin/main"}
    assert starts[case] in out
    assert not run_path(root, "r1").exists()
    assert not list((tmp_path / "home").rglob("r1.yaml"))
