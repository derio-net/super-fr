"""A refusal's recovery works where it is printed (spec 2026-12-batch-prerequisite-ancestry R7, R8).

Each kind of start (a workspace, a local branch, a branch only on origin, a new branch, an
external checkout) is refused through the real CLI in a throwaway repository; the test then
runs the commands the refusal prints, as an operator or a worker would, and ends in an
accepted start that holds the landing. The printed rerun always carries every recorded landing,
so a recovery that deletes the branch cannot lose the requirement.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import isolation_cmd
from fr.isolation import requires
from fr.isolation.requires import Landing
from fr.isolation.types import load_state
from typer.testing import CliRunner

from tests.unit.test_isolation import make_repo
from tests.unit.test_isolation_branch_classify import _commit, _git
from tests.unit.test_isolation_external import _write_marker
from tests.unit.test_isolation_requires_up import _snapshot, _world


@pytest.fixture(autouse=True)
def _hermetic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = tmp_path / "gitcfg"
    cfg.mkdir()
    (cfg / "global").write_text("")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg / "global"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg / "xdg"))
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@t")
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr(isolation_cmd, "_gc_spawner", lambda _root: None)


def _up(repo: Path, *args: str) -> Any:
    return CliRunner().invoke(app, ["isolation", "up", "--repo", str(repo), *args])


def _flat(text: str) -> str:
    return " ".join(text.split())


def _commands(text: str) -> list[str]:
    return re.findall(r"`([^`]+)`", _flat(text))


def _run(cmd: str, cwd: Path) -> None:
    done = subprocess.run(["bash", "-c", cmd], cwd=cwd, capture_output=True, text=True)
    assert done.returncode == 0, f"{cmd}\n{done.stdout}\n{done.stderr}"


def _rerun(repo: Path, text: str, base: str | None = None) -> Any:
    """Run the printed `fr isolation up` (the one with `--base` when *base* is given)."""
    ups = [c for c in _commands(text) if c.startswith("fr isolation up --branch")]
    cmd = next(c for c in ups if ("--base" in c) == (base is not None))
    argv = shlex.split(cmd.replace("<commit>", base or ""))
    return _up(repo, *argv[3:])


def _refused(res: Any, *landings: str) -> str:
    assert res.exit_code == 2, res.output
    text = _flat(res.output)
    rerun = next(c for c in _commands(text) if c.startswith("fr isolation up --branch"))
    for sha in landings:
        assert f"--requires {sha}" in rerun, text  # the requirement survives a delete
    assert "stays" in text and "No branch or worktree was made or switched" in text
    return text


def _holds(checkout: Path, sha: str) -> None:
    _git(checkout, "merge-base", "--is-ancestor", sha, "HEAD")


def _wt(repo: Path, branch: str) -> Path:
    state = load_state(repo, branch)
    assert state is not None
    return Path(state.worktree)


# ---------- each kind, followed to an accepted start ----------


def test_a_workspace_is_told_to_merge_there_and_down_before_a_delete(tmp_path: Path) -> None:
    repo, _main, land = _world(tmp_path)
    assert _up(repo, "--branch", "feat/x").exit_code == 0
    wt = _wt(repo, "feat/x")

    text = _refused(_up(repo, "--branch", "feat/x", "--requires", land), land)

    cmds = _commands(text)
    down = cmds.index("fr isolation down --branch feat/x")
    assert cmds[down + 1] == f"git -C {repo} branch -D feat/x"  # down first: git refuses else
    assert "discards" in text
    merge = next(c for c in cmds if c.startswith(f"git -C {wt} merge"))
    _run(merge, repo)
    assert _rerun(repo, text).exit_code == 0
    _holds(wt, land)


def test_a_local_branch_without_a_workspace_gets_commands_that_need_none(tmp_path: Path) -> None:
    repo, main, land = _world(tmp_path)
    _git(repo, "branch", "feat/x", main)
    requires.record(repo, "feat/x", [Landing(land, "batch-1")])

    text = _refused(_up(repo, "--branch", "feat/x"), land)

    assert "in its workspace" not in text and "fr isolation down" not in text
    scratch = next(c for c in _commands(text) if "worktree add" in c)
    _run(scratch, repo)
    assert _git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1  # none left
    assert _rerun(repo, text).exit_code == 0
    _holds(_wt(repo, "feat/x"), land)


def test_a_branch_only_on_origin_is_merged_into_a_new_local_one(tmp_path: Path) -> None:
    repo, main, land = _world(tmp_path)
    _git(repo, "push", "-q", "origin", f"{main}:refs/heads/feat/x")
    remote_before = _git(tmp_path / "origin.git", "rev-parse", "feat/x")

    text = _refused(_up(repo, "--branch", "feat/x", "--requires", land), land)

    assert "branch -D" not in text and "in its workspace" not in text
    assert "push" not in text  # origin is never rewritten
    scratch = next(c for c in _commands(text) if "worktree add" in c)
    _run(scratch, repo)
    assert _rerun(repo, text).exit_code == 0
    _holds(_wt(repo, "feat/x"), land)
    assert _git(tmp_path / "origin.git", "rev-parse", "feat/x") == remote_before


def test_a_new_branch_names_up_with_base(tmp_path: Path) -> None:
    repo, _main, land = _world(tmp_path)

    text = _refused(_up(repo, "--branch", "feat/x", "--requires", land), land)

    assert _rerun(repo, text, base=land).exit_code == 0
    _holds(_wt(repo, "feat/x"), land)


def test_a_stale_origin_branch_is_named_and_a_delete_is_no_way_out(tmp_path: Path) -> None:
    repo, main, land = _world(tmp_path)
    _git(repo, "push", "-q", "origin", f"{main}:refs/heads/feat/x")
    _git(repo, "fetch", "-q", "origin", "+refs/heads/feat/x:refs/remotes/origin/feat/x")
    _git(repo, "branch", "--no-track", "feat/x", main)

    text = _refused(_up(repo, "--branch", "feat/x", "--requires", land), land)

    assert "origin/feat/x" in text and "lacks" in text
    assert f"git -C {repo} branch -D feat/x" not in _commands(text)
    # Deleting anyway and running the printed rerun is refused, never a start without it.
    _git(repo, "branch", "-q", "-D", "feat/x")
    again = _rerun(repo, text)
    assert again.exit_code == 2 and "origin/feat/x" in _flat(again.output)
    assert _git(repo, "branch", "--list", "feat/x") == ""


@pytest.mark.parametrize("setup", ["head-is-branch", "branch-elsewhere", "new-branch"])
def test_external_mode_never_offers_base_and_its_steps_work(
    setup: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")  # the container evidence
    repo = make_repo(tmp_path)
    main = _git(repo, "rev-parse", "main")
    _git(repo, "checkout", "-q", "-b", "land")
    land = _commit(repo, "landed.txt")
    _git(repo, "checkout", "-q", "main")
    if setup == "head-is-branch":
        _git(repo, "switch", "-q", "-c", "feat/x")
    elif setup == "branch-elsewhere":
        _git(repo, "branch", "feat/x", main)
    _write_marker(repo)

    text = _refused(_up(repo, "--branch", "feat/x", "--requires", land), land)

    assert "--base" not in text
    steps = [c for c in _commands(text) if c.startswith(f"git -C {repo} ") and "config" not in c]
    for cmd in steps:
        _run(cmd, repo)
    assert _rerun(repo, text).exit_code == 0
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "feat/x"
    _holds(repo, land)
    assert _git(repo, "rev-parse", "main") == main  # no other branch was moved


# ---------- the record stays, and a wrong landing comes out alone ----------


def test_a_landing_recorded_by_mistake_comes_out_alone(tmp_path: Path) -> None:
    repo, main, _land = _world(tmp_path)
    wrong = "f" * 40
    requires.record(repo, "feat/x", [Landing(main, "batch-1")])
    before = _snapshot(repo)

    text = _refused(_up(repo, "--branch", "feat/x", "--requires", wrong), main, wrong)

    assert _snapshot(repo) == before
    unset = next(c for c in _commands(text) if "--unset-all" in c and wrong in c)
    _run(unset, repo)
    assert requires.required(repo, "feat/x") == (Landing(main, "batch-1"),)
    assert _up(repo, "--branch", "feat/x").exit_code == 0


def test_fr_run_start_never_offers_a_base_it_lacks(tmp_path: Path) -> None:
    from tests.unit.shipped_env import defaults_root
    from tests.unit.test_run_workspace import _shipped

    repo, _main, land = _world(tmp_path)
    requires.record(repo, "feat/x", [Landing(land, "batch-1")])

    res = CliRunner().invoke(
        app,
        ["run", "start", "tiny", "--branch", "feat/x", "--run-id", "r1"],
        env={
            **os.environ,
            "FR_REPO_ROOT": str(repo),
            "FR_SHIPPED_DEFAULTS_DIR": str(defaults_root(_shipped(tmp_path), "workflows")),
        },
    )

    text = _flat(res.output)
    assert res.exit_code == 2, res.output
    assert not [c for c in _commands(text) if c.startswith("fr run start") and "--base" in c]
    assert any(c.startswith("fr isolation up --branch") and "--base" in c for c in _commands(text))
    assert "fr run start" in text
