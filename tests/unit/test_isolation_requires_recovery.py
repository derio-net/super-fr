"""A refusal's recovery works where it is printed (spec 2026-12-batch-prerequisite-ancestry R7, R8).

Each kind of start (a workspace, a local branch, a branch only on origin, a new branch, an
external checkout) is refused through the real CLI in a throwaway repository; the test then
runs the steps the refusal prints, one command at a time as an operator or a worker would,
resolving a merge conflict where one stops, and runs the same command again as the last step
says. Each ends in an accepted start that holds the landing. Nothing printed deletes a branch
or a workspace.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import isolation_cmd
from fr.isolation import requires
from fr.isolation.requires import Landing
from fr.isolation.types import load_state
from typer.testing import CliRunner

from tests.unit.test_isolation import make_repo, make_repo_with_origin
from tests.unit.test_isolation_branch_classify import _commit, _git
from tests.unit.test_isolation_external import _write_marker
from tests.unit.test_isolation_requires_up import _snapshot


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


def _invoke(argv: list[str], **env: str) -> Any:
    return CliRunner().invoke(app, argv, env={**os.environ, **env})


def _flat(text: str) -> str:
    return " ".join(text.split())


def _commands(text: str) -> list[str]:
    return re.findall(r"`([^`]+)`", _flat(text))


def _refused(res: Any) -> str:
    assert res.exit_code == 2, res.output
    text = _flat(res.output)
    assert "No branch or worktree was made or switched" in text and "stays" in text
    assert "branch -D" not in text and "isolation down" not in text  # nothing is deleted
    return text


Resolve = Callable[[Path], None]


def _follow(text: str, resolve: Resolve | None = None) -> None:
    """Run every printed git step in order; a merge that stops is resolved by *resolve*
    in its worktree, then the printed commit runs. The mistake line is not a step."""
    stopped = False
    for cmd in _commands(text):
        if not cmd.startswith("git -C ") or "--unset-all" in cmd:
            continue
        argv = shlex.split(cmd)
        if argv[3:4] == ["commit"]:
            if stopped:
                subprocess.run(argv, check=True, capture_output=True)
                stopped = False
            continue
        done = subprocess.run(argv, capture_output=True, text=True)
        if done.returncode != 0 and argv[3:4] == ["merge"] and resolve is not None:
            resolve(Path(argv[2]))
            stopped = True
            continue
        assert done.returncode == 0, f"{cmd}\n{done.stdout}\n{done.stderr}"
    assert not stopped, "a merge stopped and no commit step followed"


def _again(argv: list[str], text: str) -> list[str]:
    """The last step: the same `fr isolation up` with the printed `--requires` added."""
    flags = next(c for c in _commands(text) if c.startswith("--requires "))
    return [*argv, *shlex.split(flags)]


def _holds(checkout: Path, sha: str) -> None:
    _git(checkout, "merge-base", "--is-ancestor", sha, "HEAD")


def _wt(repo: Path, branch: str) -> Path:
    state = load_state(repo, branch)
    assert state is not None
    return Path(state.worktree)


def _origin_world(tmp_path: Path) -> tuple[Path, str]:
    """A clone whose main is pushed; returns (clone, main before the landing)."""
    repo, _origin = make_repo_with_origin(tmp_path)
    return repo, _git(repo, "rev-parse", "main")


def _land(repo: Path, name: str = "landed.txt", text: str = "landed\n") -> str:
    """The prerequisite lands: a commit on origin's main."""
    (repo / name).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", f"land {name}")
    _git(repo, "push", "-q", "origin", "main")
    return _git(repo, "rev-parse", "HEAD")


def _up(repo: Path, *args: str) -> list[str]:
    return ["isolation", "up", "--repo", str(repo), *args]


# ---------- each kind, followed to an accepted start ----------


def test_a_workspace_merges_origins_default_branch_there(tmp_path: Path) -> None:
    repo, _old = _origin_world(tmp_path)
    assert _invoke(_up(repo, "--branch", "feat/x")).exit_code == 0
    land = _land(repo)
    argv = _up(repo, "--branch", "feat/x", "--requires", land)

    text = _refused(_invoke(argv))

    assert f"git -C {_wt(repo, 'feat/x')} merge --no-edit" in text
    _follow(text)
    assert _invoke(_again(argv, text)).exit_code == 0
    _holds(_wt(repo, "feat/x"), land)


def test_a_local_branch_merges_in_a_named_worktree_through_a_conflict(tmp_path: Path) -> None:
    repo, old = _origin_world(tmp_path)
    _git(repo, "branch", "feat/x", old)
    wt = tmp_path / "side"
    _git(repo, "worktree", "add", "-q", str(wt), "feat/x")
    _commit(wt, "README.md")  # the branch's own change to the file the landing changes too
    _git(repo, "worktree", "remove", str(wt))
    land = _land(repo, "README.md", "landed\n")
    argv = _up(repo, "--branch", "feat/x", "--requires", land)

    text = _refused(_invoke(argv))

    def resolve(where: Path) -> None:
        assert where.name.endswith("--merge")  # the path the message names
        (where / "README.md").write_text("both\n")
        _git(where, "add", "README.md")

    _follow(text, resolve)
    assert _git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1  # removed
    assert _invoke(_again(argv, text)).exit_code == 0
    _holds(_wt(repo, "feat/x"), land)
    assert (_wt(repo, "feat/x") / "README.md").read_text() == "both\n"


def test_a_branch_only_on_origin_gets_a_local_branch_with_the_merge(tmp_path: Path) -> None:
    repo, old = _origin_world(tmp_path)
    _git(repo, "push", "-q", "origin", f"{old}:refs/heads/feat/x")
    land = _land(repo)
    origin = tmp_path / "origin.git"
    argv = _up(repo, "--branch", "feat/x", "--requires", land)

    text = _refused(_invoke(argv))

    assert "push" not in text  # origin is never written
    _follow(text)
    assert _invoke(_again(argv, text)).exit_code == 0
    _holds(_wt(repo, "feat/x"), land)
    assert _git(origin, "rev-parse", "feat/x") == old


def test_a_new_branch_waits_for_origin_and_offers_base(tmp_path: Path) -> None:
    repo, old = _origin_world(tmp_path)
    _git(repo, "checkout", "-q", "-b", "side")
    land = _commit(repo, "landed.txt")
    _git(repo, "checkout", "-q", "main")
    argv = _up(repo, "--branch", "feat/x", "--requires", land)

    text = _refused(_invoke(argv))

    assert "wait until origin's default branch holds them" in text and "`--base`" in text
    _git(repo, "push", "-q", "origin", f"{land}:refs/heads/main")  # it lands
    assert _invoke(_again(argv, text)).exit_code == 0
    _holds(_wt(repo, "feat/x"), land)
    assert old != land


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
    argv = _up(repo, "--branch", "feat/x", "--requires", land)

    text = _refused(_invoke(argv))

    assert "--base" not in text
    _follow(text)
    assert _invoke(_again(argv, text)).exit_code == 0
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "feat/x"
    _holds(repo, land)
    assert _git(repo, "rev-parse", "main") == main  # no other branch was moved


# ---------- fr run start ----------


def test_a_stealth_run_start_is_run_again_as_it_was(tmp_path: Path) -> None:
    from tests.unit.stealth_repo import make_tracking

    repo, _old = _origin_world(tmp_path)
    track = make_tracking(tmp_path)
    _git(repo, "checkout", "-q", "-b", "side")
    land = _commit(repo, "landed.txt")
    _git(repo, "checkout", "-q", "main")
    requires.record(repo, "feat/s", [Landing(land, "batch-1")])
    argv = ["run", "start", "fr-goal", "--branch", "feat/s", "--stealth", f"{track}@main"]

    text = _refused(_invoke(argv, FR_REPO_ROOT=str(repo)))

    assert "run the same `fr run start` again" in text
    assert "--requires" not in text.split("To recover:")[1].split("A landing recorded")[0]
    assert "fr run start --base" not in text and "`fr isolation up`" in text
    _git(repo, "push", "-q", "origin", f"{land}:refs/heads/main")  # it lands
    again = _invoke(argv, FR_REPO_ROOT=str(repo))
    assert again.exit_code == 0, again.output
    state = load_state(repo, "feat/s")
    assert state is not None and state.placement == "stealth"
    _holds(Path(state.worktree), land)


def test_run_start_adds_no_recovery_to_an_unreadable_record(tmp_path: Path) -> None:
    repo, _old = _origin_world(tmp_path)
    _git(repo, "config", "--add", "branch.feat/x.fr-requires", "")

    res = _invoke(["run", "start", "fr-goal", "--branch", "feat/x"], FR_REPO_ROOT=str(repo))

    text = _flat(res.output)
    assert res.exit_code == 2, res.output
    assert "not a full commit id" in text
    assert "run the same" not in text and "To recover" not in text


# ---------- the record stays, and a wrong landing comes out alone ----------


def test_a_landing_recorded_by_mistake_comes_out_alone(tmp_path: Path) -> None:
    repo, main = _origin_world(tmp_path)
    wrong = "f" * 40
    requires.record(repo, "feat/x", [Landing(main, "batch-1")])
    before = _snapshot(repo)

    text = _refused(_invoke(_up(repo, "--branch", "feat/x", "--requires", wrong)))

    assert _snapshot(repo) == before
    unset = next(c for c in _commands(text) if "--unset-all" in c and wrong in c)
    subprocess.run(shlex.split(unset), check=True)
    assert requires.required(repo, "feat/x") == (Landing(main, "batch-1"),)
    assert _invoke(_up(repo, "--branch", "feat/x")).exit_code == 0
